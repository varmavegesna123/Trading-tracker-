import asyncio
import datetime
from decimal import Decimal
import json
import logging
import os
import ssl
import threading
import time
from typing import Any, Dict, Optional
import websockets

from django.utils import timezone

logger = logging.getLogger('delta_ws')

DELTA_INDIA_WS_URL = "wss://socket.india.delta.exchange"
DELTA_TESTNET_WS_URL = "wss://socket-ind.testnet.deltaex.org"

# Active thread registry: {broker_account_id: {'thread': Thread, 'stop_event': Event}}
_ACTIVE_WS_LISTENERS: Dict[str, Dict[str, Any]] = {}

class DeltaWebSocketListener:
    """
    Private WebSocket listener for Delta Exchange India.
    Handles real-time streaming for orders, user trades (fills), positions,
    and wallet margins with automatic reconnection and heartbeat.
    """
    def __init__(self, broker_account_id: str):
        self.account_id = broker_account_id
        self.running = False
        self.ws = None
        self._ping_task = None

    async def run(self, stop_event: threading.Event):
        """Asynchronous execution loop with exponential backoff on disconnect."""
        from .models import BrokerAccount
        from .delta_client import DeltaExchangeClient
        from .delta_sync import DeltaSyncEngine

        self.running = True
        backoff = 1.0
        max_backoff = 30.0

        while not stop_event.is_set():
            try:
                # Refresh account and credentials from DB
                account = await asyncio.to_thread(BrokerAccount.objects.select_related('credentials').get, id=self.account_id)
                if not account.is_active or account.status == 'DISCONNECTED':
                    logger.info(f"Listener for account {self.account_id} exiting (account disconnected/inactive).")
                    break

                ws_url = DELTA_INDIA_WS_URL if account.environment == 'production' else DELTA_TESTNET_WS_URL
                
                # Setup SSL context (bypass if local inspection proxy is active)
                ssl_context = ssl.create_default_context()
                verify_ssl = os.getenv('DELTA_SSL_VERIFY', 'true').lower() != 'false'
                if not verify_ssl:
                    ssl_context.check_hostname = False
                    ssl_context.verify_mode = ssl.CERT_NONE

                headers = [
                    ('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'),
                    ('Origin', 'https://india.delta.exchange')
                ]

                logger.info(f"Connecting to Delta Exchange WebSocket: {ws_url} for account {self.account_id}")

                async with websockets.connect(ws_url, ssl=ssl_context, additional_headers=headers) as ws:
                    self.ws = ws
                    backoff = 1.0 # Reset backoff upon successful connection

                    # 1. Authenticate over WebSocket
                    api_key = account.credentials.api_key
                    api_secret = await asyncio.to_thread(account.credentials.get_api_secret)

                    timestamp = str(int(time.time()))
                    # Signature formula: GET + TIMESTAMP + /live
                    import hmac, hashlib
                    sig_data = "GET" + timestamp + "/live"
                    signature = hmac.new(api_secret.encode('utf-8'), sig_data.encode('utf-8'), hashlib.sha256).hexdigest()

                    auth_payload = {
                        "type": "key-auth",
                        "payload": {
                            "api-key": api_key,
                            "signature": signature,
                            "timestamp": timestamp
                        }
                    }
                    await ws.send(json.dumps(auth_payload))

                    # 2. Wait for auth response
                    auth_resp = await asyncio.wait_for(ws.recv(), timeout=10)
                    auth_data = json.loads(auth_resp)
                    
                    if auth_data.get('type') == 'key-auth' and not auth_data.get('success', False):
                        logger.error(f"Delta WebSocket authentication failed: {auth_data}")
                        break

                    logger.info(f"Delta WebSocket authenticated successfully for account {self.account_id}. Subscribing to private channels...")

                    # 3. Subscribe to private user feeds
                    subscribe_payload = {
                        "type": "subscribe",
                        "payload": {
                            "channels": [
                                {"name": "user_trades", "symbols": ["all"]},
                                {"name": "orders", "symbols": ["all"]},
                                {"name": "positions", "symbols": ["all"]},
                                {"name": "margins"}
                            ]
                        }
                    }
                    await ws.send(json.dumps(subscribe_payload))

                    # 4. Start heartbeat ping loop
                    ping_loop = asyncio.create_task(self._heartbeat(ws, stop_event))

                    # 5. Process incoming message stream
                    while not stop_event.is_set():
                        msg = await ws.recv()
                        data = json.loads(msg)
                        await self._handle_message(data)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Delta WebSocket error for account {self.account_id}: {e}. Retrying in {backoff:.1f}s...")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, max_backoff)

        self.running = False
        logger.info(f"WebSocket listener stopped for account {self.account_id}.")

    async def _heartbeat(self, ws, stop_event: threading.Event):
        """Sends a ping every 25 seconds to keep the connection alive."""
        try:
            while not stop_event.is_set():
                await asyncio.sleep(25)
                if ws and not ws.closed:
                    await ws.send(json.dumps({"type": "ping"}))
        except Exception:
            pass

    async def _handle_message(self, data: Dict[str, Any]):
        """Dispatches incoming WebSocket events to database models."""
        msg_type = data.get('type')
        channel = data.get('channel') or data.get('name')

        if msg_type == 'pong':
            return

        # Fills / Executions
        if msg_type in ['user_trades', 'v2/user_trades'] or channel in ['user_trades', 'v2/user_trades']:
            await self._process_ws_fill(data)

        # Orders updates
        elif msg_type in ['orders', 'v2/orders'] or channel in ['orders', 'v2/orders']:
            await self._process_ws_order(data)

        # Position updates
        elif msg_type in ['positions', 'v2/positions'] or channel in ['positions', 'v2/positions']:
            await self._process_ws_position(data)

    def _save_ws_fill_sync(self, payload: Dict[str, Any]):
        """Synchronous helper to save a WebSocket fill and reconcile grouped trades."""
        from .models import BrokerAccount, TradeExecution
        from .delta_sync import DeltaSyncEngine

        fill_id = str(payload.get('id') or payload.get('fill_id') or '')
        if not fill_id:
            return

        account = BrokerAccount.objects.get(id=self.account_id)
        price = Decimal(str(payload.get('price', 0) or 0))
        size = Decimal(str(payload.get('size', 0) or 0))
        fee = Decimal(str(payload.get('fee', 0) or 0))
        realized = Decimal(str(payload.get('realized_pnl', 0) or 0))
        side = str(payload.get('side', 'buy')).lower()
        role = str(payload.get('role', 'taker')).lower()
        sym = str(payload.get('symbol', 'BTCUSD'))
        oid = str(payload.get('order_id', ''))

        TradeExecution.objects.update_or_create(
            exchange_fill_id=fill_id,
            defaults={
                'broker_account': account,
                'exchange_order_id': oid,
                'symbol': sym,
                'side': side,
                'role': role,
                'price': price,
                'size': size,
                'fee': fee,
                'realized_pnl': realized,
                'executed_at': timezone.now(),
                'raw_data': payload
            }
        )

        engine = DeltaSyncEngine(account)
        engine._reconcile_journal_trades()
        engine._sync_to_user_trading_data()
        logger.info(f"Live Delta execution captured via WebSocket: fill {fill_id}")

    async def _process_ws_fill(self, data: Dict[str, Any]):
        """Processes real-time fill event and triggers trade grouping."""
        payload = data.get('payload') or data
        if not (payload.get('id') or payload.get('fill_id')):
            return
        await asyncio.to_thread(self._save_ws_fill_sync, payload)

    def _save_ws_order_sync(self, payload: Dict[str, Any]):
        """Synchronous helper to save a WebSocket order update."""
        from .models import BrokerAccount, TradingOrder

        oid = str(payload.get('id') or payload.get('order_id') or '')
        if not oid:
            return

        account = BrokerAccount.objects.get(id=self.account_id)
        order_type = str(payload.get('order_type', 'market')).lower()
        side = str(payload.get('side', 'buy')).lower()
        size = Decimal(str(payload.get('size', 0) or 0))
        limit_px = Decimal(str(payload.get('limit_price'))) if payload.get('limit_price') else None
        stop_px = Decimal(str(payload.get('stop_price'))) if payload.get('stop_price') else None
        state = str(payload.get('state', 'open')).lower()
        sym = str(payload.get('symbol', 'BTCUSD'))

        is_sl = bool('stop' in order_type or stop_px or payload.get('stop_order_type') == 'stop_loss')
        is_tp = bool(payload.get('stop_order_type') == 'take_profit' or (limit_px and payload.get('bracket_order_id')))

        TradingOrder.objects.update_or_create(
            exchange_order_id=oid,
            defaults={
                'broker_account': account,
                'symbol': sym,
                'side': side,
                'order_type': order_type,
                'size': size,
                'limit_price': limit_px,
                'stop_price': stop_px,
                'state': state,
                'is_stop_loss': is_sl,
                'is_take_profit': is_tp,
                'order_updated_at': timezone.now(),
                'raw_data': payload
            }
        )

    async def _process_ws_order(self, data: Dict[str, Any]):
        """Processes real-time order status update."""
        payload = data.get('payload') or data
        if not (payload.get('id') or payload.get('order_id')):
            return
        await asyncio.to_thread(self._save_ws_order_sync, payload)

    def _save_ws_position_sync(self, payload: Dict[str, Any]):
        """Synchronous helper to save a WebSocket position update."""
        from .models import BrokerAccount, TradingPosition

        pid = payload.get('product_id')
        if not pid:
            return

        account = BrokerAccount.objects.get(id=self.account_id)
        size = Decimal(str(payload.get('size', 0) or 0))
        entry_px = Decimal(str(payload.get('entry_price', 0) or 0))
        margin = Decimal(str(payload.get('margin', 0) or 0))
        realized = Decimal(str(payload.get('realized_pnl', 0) or 0))
        unrealized = Decimal(str(payload.get('unrealized_pnl', 0) or 0))
        sym = payload.get('symbol') or f"PROD_{pid}"

        TradingPosition.objects.update_or_create(
            broker_account=account,
            product_id=pid,
            defaults={
                'symbol': sym,
                'size': size,
                'entry_price': entry_px,
                'margin': margin,
                'realized_pnl': realized,
                'unrealized_pnl': unrealized,
            }
        )

    async def _process_ws_position(self, data: Dict[str, Any]):
        """Processes real-time position updates."""
        payload = data.get('payload') or data
        if not payload.get('product_id'):
            return
        await asyncio.to_thread(self._save_ws_position_sync, payload)


def start_delta_ws_for_account(broker_account_id: str):
    """Launches a background daemon thread running the Delta WebSocket listener."""
    global _ACTIVE_WS_LISTENERS
    account_key = str(broker_account_id)

    # Check if already running
    if account_key in _ACTIVE_WS_LISTENERS:
        listener_info = _ACTIVE_WS_LISTENERS[account_key]
        if listener_info['thread'].is_alive():
            logger.info(f"WebSocket listener already active for account {account_key}")
            return

    stop_event = threading.Event()

    def thread_target():
        listener = DeltaWebSocketListener(account_key)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(listener.run(stop_event))
        finally:
            loop.close()

    t = threading.Thread(target=thread_target, name=f"DeltaWS-{account_key[:8]}", daemon=True)
    t.start()

    _ACTIVE_WS_LISTENERS[account_key] = {
        'thread': t,
        'stop_event': stop_event
    }
    logger.info(f"Started Delta WebSocket background thread for account {account_key}")

def stop_delta_ws_for_account(broker_account_id: str):
    """Signals and stops the background WebSocket listener for an account."""
    global _ACTIVE_WS_LISTENERS
    account_key = str(broker_account_id)

    if account_key in _ACTIVE_WS_LISTENERS:
        listener_info = _ACTIVE_WS_LISTENERS.pop(account_key)
        listener_info['stop_event'].set()
        logger.info(f"Signaled stop to Delta WebSocket listener for account {account_key}")
