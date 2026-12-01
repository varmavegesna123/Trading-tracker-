import datetime
from decimal import Decimal, ROUND_HALF_UP
import logging
from typing import Any, Dict, List, Optional, Tuple
from django.utils import timezone
from django.db import transaction

from .models import (
    BrokerAccount,
    BrokerCredentials,
    BrokerSyncLog,
    TradingOrder,
    TradeExecution,
    TradingPosition,
    JournalTrade,
    FundingTransaction,
    UserTradingData,
    CustomUser
)
from .delta_client import DeltaExchangeClient, DeltaAPIError

logger = logging.getLogger('delta_sync')

# Global cache for product details (symbol -> contract_value, tick_size, etc.)
_PRODUCTS_CACHE: Dict[int, Dict[str, Any]] = {}
_PRODUCTS_BY_SYMBOL: Dict[str, Dict[str, Any]] = {}

def get_product_spec(product_id: Optional[int], symbol: Optional[str] = None, client: Optional[DeltaExchangeClient] = None) -> Dict[str, Any]:
    """Retrieves product specifications including contract value and tick size."""
    global _PRODUCTS_CACHE, _PRODUCTS_BY_SYMBOL
    
    if product_id and product_id in _PRODUCTS_CACHE:
        return _PRODUCTS_CACHE[product_id]
    if symbol and symbol in _PRODUCTS_BY_SYMBOL:
        return _PRODUCTS_BY_SYMBOL[symbol]

    # Fetch from client or fallback to standard Delta specs
    if client:
        try:
            prods = client.get_products()
            for p in prods:
                pid = p.get('id')
                sym = p.get('symbol')
                spec = {
                    'id': pid,
                    'symbol': sym,
                    'contract_value': Decimal(str(p.get('contract_value', '0.001'))),
                    'tick_size': Decimal(str(p.get('tick_size', '0.5'))),
                    'quoting_asset': p.get('quoting_asset', {}).get('symbol', 'USD'),
                    'settling_asset': p.get('settling_asset', {}).get('symbol', 'USD'),
                }
                if pid:
                    _PRODUCTS_CACHE[pid] = spec
                if sym:
                    _PRODUCTS_BY_SYMBOL[sym] = spec
                    
            if product_id and product_id in _PRODUCTS_CACHE:
                return _PRODUCTS_CACHE[product_id]
            if symbol and symbol in _PRODUCTS_BY_SYMBOL:
                return _PRODUCTS_BY_SYMBOL[symbol]
        except Exception as e:
            logger.warning(f"Failed to refresh product specs from Delta: {e}")

    # Sensible defaults for Delta Exchange India
    clean_sym = str(symbol or '').upper()
    c_val = Decimal('0.001')
    if 'ETH' in clean_sym:
        c_val = Decimal('0.01')
    elif 'SOL' in clean_sym:
        c_val = Decimal('0.1')
    elif 'XAU' in clean_sym or 'GOLD' in clean_sym:
        c_val = Decimal('0.001')

    default_spec = {
        'id': product_id,
        'symbol': symbol or 'BTCUSD',
        'contract_value': c_val,
        'tick_size': Decimal('0.5'),
        'quoting_asset': 'USD',
        'settling_asset': 'USD'
    }
    return default_spec


class DeltaSyncEngine:
    """
    Core Synchronization & Intelligent Trade Grouping Engine for Delta Exchange India.
    Performs deterministic chronological fill matching, weighted-average pricing,
    fee attribution, and SL/TP trigger detection.
    """
    def __init__(self, broker_account: BrokerAccount):
        self.account = broker_account
        self.user = broker_account.user
        
        # Load API credentials
        try:
            creds = self.account.credentials
            api_key = creds.api_key
            api_secret = creds.get_api_secret()
            self.client = DeltaExchangeClient(api_key, api_secret, environment=self.account.environment)
        except Exception as e:
            raise ValueError(f"Could not load credentials for {broker_account}: {e}")

    def sync_all(self, sync_type: str = 'MANUAL') -> Dict[str, Any]:
        """Runs a complete sync: balances, positions, orders, fills, and trade grouping."""
        sync_log = BrokerSyncLog.objects.create(
            broker_account=self.account,
            sync_type=sync_type,
            status='STARTED'
        )
        
        self.account.status = 'SYNCING'
        self.account.save(update_fields=['status'])

        try:
            # 1. Balances & Account health
            wallet_info = self._sync_balances()
            
            # 2. Live Margined Positions
            positions_count = self._sync_positions()
            
            # 3. Orders (Open & Historical)
            fetch_all = sync_type in ('REST_INITIAL', 'MANUAL')
            orders_count = self._sync_orders(fetch_all=fetch_all)
            
            # 4. Fills (Executions)
            fills_count = self._sync_fills(fetch_all=fetch_all)
            
            # 5. Funding Transactions
            funding_count = self._sync_funding(fetch_all=fetch_all)
            
            # 6. Intelligent Trade Grouping & Journal Update
            trades_created, trades_updated = self._reconcile_journal_trades()

            # Mark Success
            now = timezone.now()
            self.account.status = 'CONNECTED'
            self.account.last_synced_at = now
            self.account.last_sync_status = 'SUCCESS'
            self.account.error_message = None
            self.account.save()

            sync_log.status = 'SUCCESS'
            sync_log.orders_synced = orders_count
            sync_log.fills_synced = fills_count
            sync_log.trades_created = trades_created
            sync_log.trades_updated = trades_updated
            sync_log.positions_synced = positions_count
            sync_log.completed_at = now
            sync_log.details = {
                'wallet': wallet_info,
                'funding_synced': funding_count
            }
            sync_log.save()

            # Synchronize to UserTradingData for immediate frontend dashboard visibility
            self._sync_to_user_trading_data()

            return {
                'success': True,
                'status': 'SUCCESS',
                'orders_synced': orders_count,
                'fills_synced': fills_count,
                'trades_created': trades_created,
                'trades_updated': trades_updated,
                'positions_synced': positions_count,
                'wallet': wallet_info
            }

        except Exception as e:
            logger.error(f"Sync failed for account {self.account.id}: {e}", exc_info=True)
            self.account.status = 'ERROR'
            self.account.last_sync_status = 'FAILED'
            self.account.error_message = str(e)
            self.account.save()

            sync_log.status = 'FAILED'
            sync_log.error_message = str(e)
            sync_log.completed_at = timezone.now()
            sync_log.save()
            raise

    # =========================================================================
    # INTERNAL SYNC STEPS
    # =========================================================================

    def _sync_balances(self) -> Dict[str, Any]:
        """Fetches and updates account wallet balance."""
        balances = self.client.get_wallet_balances()
        total_usd = Decimal('0')
        
        for b in balances:
            amt = Decimal(str(b.get('balance', 0) or 0))
            asset = str(b.get('asset_symbol', '')).upper()
            if asset in ['USD', 'USDT']:
                total_usd += amt
                
        self.account.balance_usd = total_usd
        self.account.balance_inr = total_usd * Decimal('85.0')
        self.account.save(update_fields=['balance_usd', 'balance_inr'])
        return {'total_usd': float(total_usd), 'total_inr': float(total_usd * 85)}

    def _sync_positions(self) -> int:
        """Fetches and records current positions from Delta."""
        raw_positions = self.client.get_positions()
        count = 0
        
        for p in raw_positions:
            pid = p.get('product_id')
            size = Decimal(str(p.get('size', 0) or 0))
            entry_px = Decimal(str(p.get('entry_price', 0) or 0))
            margin = Decimal(str(p.get('margin', 0) or 0))
            realized = Decimal(str(p.get('realized_pnl', 0) or 0))
            unrealized = Decimal(str(p.get('unrealized_pnl', 0) or 0))
            liq_price = Decimal(str(p.get('liquidation_price'))) if p.get('liquidation_price') else None
            
            spec = get_product_spec(pid, client=self.client)
            sym = spec.get('symbol', f"PROD_{pid}")

            TradingPosition.objects.update_or_create(
                broker_account=self.account,
                product_id=pid,
                defaults={
                    'symbol': sym,
                    'size': size,
                    'entry_price': entry_px,
                    'liquidation_price': liq_price,
                    'margin': margin,
                    'realized_pnl': realized,
                    'unrealized_pnl': unrealized,
                }
            )
            count += 1
        return count

    def _sync_orders(self, fetch_all: bool = False) -> int:
        """Fetches open and historical orders and saves them with deduplication."""
        all_orders = []
        try:
            open_orders = self.client.get_open_orders()
            all_orders.extend(open_orders)
        except Exception as e:
            logger.warning(f"Error fetching open orders: {e}")

        try:
            hist_orders = self.client.get_historical_orders(page_size=50, fetch_all=fetch_all)
            all_orders.extend(hist_orders)
        except Exception as e:
            logger.warning(f"Error fetching historical orders: {e}")

        saved_count = 0
        for o in all_orders:
            oid = str(o.get('id') or o.get('order_id'))
            if not oid:
                continue

            pid = o.get('product_id')
            spec = get_product_spec(pid, client=self.client)
            sym = spec.get('symbol', o.get('symbol') or f"PROD_{pid}")
            
            order_type = str(o.get('order_type', 'market')).lower()
            side = str(o.get('side', 'buy')).lower()
            size = Decimal(str(o.get('size', 0) or 0))
            unfilled = Decimal(str(o.get('unfilled_size', 0) or 0))
            limit_px = Decimal(str(o.get('limit_price'))) if o.get('limit_price') else None
            stop_px = Decimal(str(o.get('stop_price'))) if o.get('stop_price') else None
            state = str(o.get('state', 'closed')).lower()
            
            # Detect Stop Loss / Take Profit characteristics
            is_sl = bool('stop' in order_type or stop_px or o.get('stop_order_type') == 'stop_loss')
            is_tp = bool(o.get('stop_order_type') == 'take_profit' or (limit_px and o.get('bracket_order_id')))
            
            created_at = None
            if o.get('created_at'):
                try:
                    # Delta timestamps are in microseconds or ISO strings
                    if isinstance(o['created_at'], (int, float)):
                        created_at = datetime.datetime.fromtimestamp(o['created_at'] / 1e6, tz=datetime.timezone.utc)
                    else:
                        created_at = datetime.datetime.fromisoformat(str(o['created_at']).replace('Z', '+00:00'))
                except Exception:
                    created_at = timezone.now()

            TradingOrder.objects.update_or_create(
                exchange_order_id=oid,
                defaults={
                    'broker_account': self.account,
                    'product_id': pid,
                    'symbol': sym,
                    'side': side,
                    'order_type': order_type,
                    'size': size,
                    'unfilled_size': unfilled,
                    'limit_price': limit_px,
                    'stop_price': stop_px,
                    'state': state,
                    'is_stop_loss': is_sl,
                    'is_take_profit': is_tp,
                    'bracket_order_id': o.get('bracket_order_id'),
                    'order_created_at': created_at,
                    'raw_data': o
                }
            )
            saved_count += 1
        return saved_count

    def _sync_fills(self, fetch_all: bool = False) -> int:
        """Fetches all executions / fills with pagination and saves with deduplication."""
        fills = self.client.get_fills(page_size=50, fetch_all=fetch_all)
        saved_count = 0
        
        for f in fills:
            fid = str(f.get('id') or f.get('fill_id'))
            if not fid:
                continue

            oid = str(f.get('order_id', ''))
            pid = f.get('product_id')
            spec = get_product_spec(pid, client=self.client)
            sym = spec.get('symbol', f.get('symbol') or f"PROD_{pid}")
            
            side = str(f.get('side', 'buy')).lower()
            role = str(f.get('role', 'taker')).lower()
            price = Decimal(str(f.get('price', 0) or 0))
            size = Decimal(str(f.get('size', 0) or 0))
            fee = Decimal(str(f.get('fee', 0) or 0))
            realized_pnl = Decimal(str(f.get('realized_pnl', 0) or 0))
            
            exec_time = None
            if f.get('created_at'):
                try:
                    if isinstance(f['created_at'], (int, float)):
                        exec_time = datetime.datetime.fromtimestamp(f['created_at'] / 1e6, tz=datetime.timezone.utc)
                    else:
                        exec_time = datetime.datetime.fromisoformat(str(f['created_at']).replace('Z', '+00:00'))
                except Exception:
                    exec_time = timezone.now()
            else:
                exec_time = timezone.now()

            TradeExecution.objects.update_or_create(
                exchange_fill_id=fid,
                defaults={
                    'broker_account': self.account,
                    'exchange_order_id': oid,
                    'product_id': pid,
                    'symbol': sym,
                    'side': side,
                    'role': role,
                    'price': price,
                    'size': size,
                    'fee': fee,
                    'realized_pnl': realized_pnl,
                    'executed_at': exec_time,
                    'raw_data': f
                }
            )
            saved_count += 1
        return saved_count

    def _sync_funding(self, fetch_all: bool = False) -> int:
        """Fetches wallet funding fee credits and debits."""
        txns = self.client.get_wallet_transactions(page_size=50, fetch_all=fetch_all)
        saved_count = 0
        
        for t in txns:
            # Check if transaction is funding payment
            desc = str(t.get('description', '')).lower()
            t_type = str(t.get('transaction_type', '')).lower()
            if 'funding' not in desc and 'funding' not in t_type:
                continue

            tid = str(t.get('id') or t.get('transaction_id'))
            if not tid:
                continue

            amount = Decimal(str(t.get('amount', 0) or 0))
            sym = t.get('symbol') or 'BTCUSD'
            
            txn_time = timezone.now()
            if t.get('created_at'):
                try:
                    if isinstance(t['created_at'], (int, float)):
                        txn_time = datetime.datetime.fromtimestamp(t['created_at'] / 1e6, tz=datetime.timezone.utc)
                    else:
                        txn_time = datetime.datetime.fromisoformat(str(t['created_at']).replace('Z', '+00:00'))
                except Exception:
                    pass

            FundingTransaction.objects.update_or_create(
                exchange_txn_id=tid,
                defaults={
                    'broker_account': self.account,
                    'symbol': sym,
                    'amount': amount,
                    'transaction_time': txn_time,
                    'raw_data': t
                }
            )
            saved_count += 1
        return saved_count

    # =========================================================================
    # INTELLIGENT TRADE GROUPING ALGORITHM
    # =========================================================================

    @staticmethod
    def _infer_session(dt: datetime.datetime) -> str:
        """Infer trading session (Asia / London / New York) from UTC hour."""
        if not dt:
            return 'New York'
        utc_dt = dt.astimezone(datetime.timezone.utc) if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
        h = utc_dt.hour
        if 0 <= h < 7:
            return 'Asia'
        if 7 <= h < 12:
            return 'London'
        return 'New York'

    def _apply_sl_tp_and_funding(self, trade: JournalTrade, is_closed: bool):
        """
        Associates broker-configured Stop Loss & Take Profit orders, funding fees,
        position leverage/margin, and R-multiple with the JournalTrade.
        Never invents missing SL/TP values.
        """
        end_time = trade.exit_date or timezone.now()

        # 1. Funding fee attribution during position window
        funding_qs = FundingTransaction.objects.filter(
            broker_account=self.account,
            symbol=trade.symbol,
            transaction_time__gte=trade.entry_date,
            transaction_time__lte=end_time,
        )
        net_funding_cost = Decimal('0')
        for f_txn in funding_qs:
            # Delta: negative amount = fee paid, positive = rebate received
            net_funding_cost -= f_txn.amount
            if f_txn.journal_trade_id != trade.id:
                f_txn.journal_trade = trade
                f_txn.save(update_fields=['journal_trade'])

        trade.funding_fees = net_funding_cost.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)

        # 2. Live or historical SL / TP order detection
        opposite_side = 'sell' if trade.direction == 'LONG' else 'buy'
        if not is_closed:
            open_sl = TradingOrder.objects.filter(
                broker_account=self.account,
                symbol=trade.symbol,
                side=opposite_side,
                state__in=['open', 'pending'],
                is_stop_loss=True,
            ).order_by('-order_updated_at', '-order_created_at').first()
            if open_sl:
                trade.stop_loss = open_sl.stop_price or open_sl.limit_price
                trade.sl_order_id = open_sl.exchange_order_id

            open_tp = TradingOrder.objects.filter(
                broker_account=self.account,
                symbol=trade.symbol,
                side=opposite_side,
                state__in=['open', 'pending'],
                is_take_profit=True,
            ).order_by('-order_updated_at', '-order_created_at').first()
            if open_tp:
                trade.take_profit = open_tp.limit_price or open_tp.stop_price
                trade.tp_order_id = open_tp.exchange_order_id

        # 3. Link active position leverage/margin if available
        pos = TradingPosition.objects.filter(broker_account=self.account, symbol=trade.symbol).first()
        if pos and pos.leverage and pos.leverage > 1:
            trade.leverage = pos.leverage
        if pos and not is_closed and pos.margin:
            trade.margin_used = abs(pos.margin)
        elif trade.margin_used == 0 and trade.entry_price and trade.quantity:
            lev = trade.leverage if trade.leverage and trade.leverage > 0 else Decimal('1')
            trade.margin_used = ((trade.entry_price * trade.quantity) / lev).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)

        # 4. Recalculate Net P&L and R-Multiple
        if is_closed or trade.gross_pnl != 0:
            trade.net_pnl = (trade.gross_pnl - trade.trading_fees - trade.funding_fees).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
            trade.net_pnl_inr = (trade.net_pnl * Decimal('85.0')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if trade.stop_loss and trade.entry_price and trade.entry_price != trade.stop_loss and trade.quantity > 0:
            risk_usd = abs(trade.entry_price - trade.stop_loss) * trade.quantity
            if risk_usd > 0 and is_closed:
                trade.r_multiple = (trade.net_pnl / risk_usd).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def _reconcile_journal_trades(self) -> Tuple[int, int]:
        """
        Idempotently groups individual fills into complete trading positions (JournalTrade).
        Handles:
        - Multiple partial fills on entry (weighted average entry)
        - Partial scaling out on exit (weighted average exit)
        - Position additions & reductions
        - Reversed positions (splits crossing fill cleanly)
        - Stop Loss & Take Profit association
        - Accurate Gross & Net P&L attribution
        """
        created_count = 0
        updated_count = 0

        symbols = TradeExecution.objects.filter(broker_account=self.account).values_list('symbol', flat=True).distinct()

        for sym in symbols:
            fills = list(TradeExecution.objects.filter(broker_account=self.account, symbol=sym).order_by('executed_at', 'exchange_fill_id'))
            if not fills:
                continue

            spec = get_product_spec(None, symbol=sym, client=self.client)
            contract_value = spec.get('contract_value', Decimal('0.001'))

            current_pos_size = Decimal('0')
            active_trade: Optional[JournalTrade] = None
            entry_fills: List[Dict[str, Any]] = []
            exit_fills: List[Dict[str, Any]] = []
            accumulated_entry_val = Decimal('0')
            accumulated_entry_size = Decimal('0')
            accumulated_exit_val = Decimal('0')
            accumulated_exit_size = Decimal('0')
            accumulated_fees = Decimal('0')

            # Flatten fills into atomic legs so reversed positions split cleanly
            def open_new_trade(fill_obj, leg_size, leg_fee):
                nonlocal created_count, updated_count, active_trade, entry_fills, exit_fills
                nonlocal accumulated_entry_val, accumulated_entry_size, accumulated_exit_val, accumulated_exit_size, accumulated_fees

                direction = 'LONG' if fill_obj.side.lower() == 'buy' else 'SHORT'
                fill_price = fill_obj.price
                fill_time = fill_obj.executed_at

                # Idempotent lookup: reuse existing trade opened at exact same timestamp & symbol if present
                existing = JournalTrade.objects.filter(
                    user=self.user,
                    broker_account=self.account,
                    symbol=sym,
                    entry_date=fill_time,
                ).first()

                if existing:
                    active_trade = existing
                    active_trade.direction = direction
                    active_trade.status = 'OPEN'
                    active_trade.exit_date = None
                    active_trade.exit_price = None
                    active_trade.entry_price = fill_price
                    active_trade.quantity = leg_size * contract_value
                    active_trade.lots = leg_size
                    active_trade.contract_size = contract_value
                    active_trade.trading_fees = leg_fee
                    active_trade.gross_pnl = Decimal('0')
                    active_trade.net_pnl = Decimal('0')
                    active_trade.net_pnl_inr = Decimal('0')
                    updated_count += 1
                else:
                    active_trade = JournalTrade.objects.create(
                        user=self.user,
                        broker_account=self.account,
                        symbol=sym,
                        direction=direction,
                        status='OPEN',
                        entry_date=fill_time,
                        entry_price=fill_price,
                        quantity=leg_size * contract_value,
                        lots=leg_size,
                        contract_size=contract_value,
                        trading_fees=leg_fee,
                        session=self._infer_session(fill_time),
                        source='DELTA_EXCHANGE'
                    )
                    created_count += 1

                entry_fills = [{
                    'fill_id': fill_obj.exchange_fill_id,
                    'order_id': fill_obj.exchange_order_id,
                    'price': float(fill_price),
                    'size': float(leg_size),
                    'side': fill_obj.side.lower(),
                    'role': fill_obj.role,
                    'fee': float(leg_fee),
                    'time': fill_time.isoformat()
                }]
                exit_fills = []
                accumulated_entry_val = fill_price * leg_size
                accumulated_entry_size = leg_size
                accumulated_exit_val = Decimal('0')
                accumulated_exit_size = Decimal('0')
                accumulated_fees = leg_fee

                active_trade.executions_data = entry_fills
                self._apply_sl_tp_and_funding(active_trade, is_closed=False)
                active_trade.save()

                if fill_obj.journal_trade_id != active_trade.id:
                    fill_obj.journal_trade = active_trade
                    fill_obj.save(update_fields=['journal_trade'])

            for fill in fills:
                fill_size = fill.size
                fill_price = fill.price
                fill_fee = fill.fee
                fill_side = fill.side.lower()
                fill_time = fill.executed_at

                if fill_size <= 0:
                    continue

                fill_delta = fill_size if fill_side == 'buy' else -fill_size
                prev_pos = current_pos_size

                # Case A: Flat -> Open new position
                if prev_pos == 0:
                    current_pos_size = fill_delta
                    open_new_trade(fill, fill_size, fill_fee)

                # Case B: Same direction -> Scale into position
                elif (prev_pos > 0 and fill_side == 'buy') or (prev_pos < 0 and fill_side == 'sell'):
                    current_pos_size += fill_delta
                    if active_trade:
                        accumulated_entry_val += fill_price * fill_size
                        accumulated_entry_size += fill_size
                        accumulated_fees += fill_fee

                        weighted_entry = (accumulated_entry_val / accumulated_entry_size).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
                        active_trade.entry_price = weighted_entry
                        active_trade.lots = accumulated_entry_size
                        active_trade.quantity = accumulated_entry_size * contract_value
                        active_trade.trading_fees = accumulated_fees

                        entry_fills.append({
                            'fill_id': fill.exchange_fill_id,
                            'order_id': fill.exchange_order_id,
                            'price': float(fill_price),
                            'size': float(fill_size),
                            'side': fill_side,
                            'role': fill.role,
                            'fee': float(fill_fee),
                            'time': fill_time.isoformat()
                        })
                        active_trade.executions_data = entry_fills + exit_fills
                        self._apply_sl_tp_and_funding(active_trade, is_closed=False)
                        active_trade.save()
                        updated_count += 1

                        if fill.journal_trade_id != active_trade.id:
                            fill.journal_trade = active_trade
                            fill.save(update_fields=['journal_trade'])

                # Case C: Opposite direction -> Partial exit, Full close, or Reversal
                else:
                    abs_prev = abs(prev_pos)
                    closing_size = min(abs_prev, fill_size)
                    excess_size = fill_size - closing_size

                    closing_fee = fill_fee * (closing_size / fill_size) if fill_size > 0 else Decimal('0')
                    excess_fee = fill_fee - closing_fee

                    current_pos_size += fill_delta

                    if active_trade:
                        accumulated_exit_val += fill_price * closing_size
                        accumulated_exit_size += closing_size
                        accumulated_fees += closing_fee

                        weighted_exit = (accumulated_exit_val / accumulated_exit_size).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)

                        exit_fills.append({
                            'fill_id': fill.exchange_fill_id,
                            'order_id': fill.exchange_order_id,
                            'price': float(fill_price),
                            'size': float(closing_size),
                            'side': fill_side,
                            'role': fill.role,
                            'fee': float(closing_fee),
                            'realized_pnl': float(fill.realized_pnl),
                            'time': fill_time.isoformat()
                        })

                        active_trade.exit_price = weighted_exit
                        active_trade.trading_fees = accumulated_fees

                        if active_trade.direction == 'LONG':
                            gross = (weighted_exit - active_trade.entry_price) * accumulated_exit_size * contract_value
                        else:
                            gross = (active_trade.entry_price - weighted_exit) * accumulated_exit_size * contract_value

                        active_trade.gross_pnl = gross.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)

                        is_closed = (abs_prev == closing_size)
                        if is_closed:
                            active_trade.status = 'CLOSED'
                            active_trade.exit_date = fill_time
                            self._detect_exit_reason(active_trade, fill)

                        active_trade.executions_data = entry_fills + exit_fills
                        self._apply_sl_tp_and_funding(active_trade, is_closed=is_closed)
                        active_trade.save()
                        updated_count += 1

                        if fill.journal_trade_id != active_trade.id:
                            fill.journal_trade = active_trade
                            fill.save(update_fields=['journal_trade'])

                        if is_closed:
                            active_trade = None
                            entry_fills = []
                            exit_fills = []

                    # Reversal: remaining size opens a brand new position in opposite direction
                    if excess_size > 0:
                        open_new_trade(fill, excess_size, excess_fee)

        return created_count, updated_count

    def _detect_exit_reason(self, trade: JournalTrade, closing_fill: TradeExecution):
        """
        Inspects active or recent orders to detect if position was closed by a
        broker-configured Stop Loss or Take Profit order.
        """
        oid = closing_fill.exchange_order_id
        if not oid:
            return

        matching_order = TradingOrder.objects.filter(exchange_order_id=oid).first()
        if matching_order:
            if matching_order.is_stop_loss or 'stop' in matching_order.order_type:
                trade.exit_reason = 'STOP_LOSS'
                trade.sl_order_id = oid
                trade.stop_loss = matching_order.stop_price or trade.exit_price
            elif matching_order.is_take_profit:
                trade.exit_reason = 'TAKE_PROFIT'
                trade.tp_order_id = oid
                trade.take_profit = matching_order.limit_price or trade.exit_price
            else:
                trade.exit_reason = 'MANUAL'
        else:
            trade.exit_reason = 'MANUAL'

    def _sync_to_user_trading_data(self):
        """
        Serializes all JournalTrades into the primary UserTradingData JSON store
        so the existing React frontend displays all automatically imported trades immediately.
        """
        journal_trades = JournalTrade.objects.filter(user=self.user).order_by('-entry_date')
        formatted_list = [jt.to_dict() for jt in journal_trades]

        trading_data, _ = UserTradingData.objects.get_or_create(user=self.user)
        existing_trades = trading_data.trades or []
        
        # Merge without duplicating existing manual trades:
        # Automated trades from Delta are updated by ID; manual trades without Delta match are preserved
        merged_dict = {}
        for t in existing_trades:
            tid = str(t.get('id', ''))
            if tid:
                merged_dict[tid] = t

        for jt_dict in formatted_list:
            merged_dict[jt_dict['id']] = jt_dict

        # Sort descending by date
        sorted_trades = sorted(
            list(merged_dict.values()),
            key=lambda x: str(x.get('entryDate') or x.get('date') or ''),
            reverse=True
        )

        trading_data.trades = sorted_trades
        trading_data.save(update_fields=['trades'])
