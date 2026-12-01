import asyncio
import datetime
from decimal import Decimal
import hmac
import hashlib
import json
from unittest.mock import patch, MagicMock

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    CustomUser,
    BrokerAccount,
    BrokerCredentials,
    BrokerSyncLog,
    TradingOrder,
    TradeExecution,
    TradingPosition,
    JournalTrade,
    FundingTransaction,
    UserTradingData,
)
from api.crypto_utils import encrypt_secret, decrypt_secret
from api.delta_client import DeltaExchangeClient, DeltaAPIError
from api.delta_sync import DeltaSyncEngine
from api.delta_ws import DeltaWebSocketListener


class DeltaExchangeIntegrationTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            email='delta_test@example.com',
            username='delta_test_user',
            full_name='Delta Tester',
            password='securepassword123',
            is_verified=True,
        )
        self.account = BrokerAccount.objects.create(
            user=self.user,
            broker_name='Delta Exchange India',
            broker_type='DELTA_EXCHANGE',
            environment='production',
            status='CONNECTED',
            is_active=True,
        )
        self.creds = BrokerCredentials.objects.create(
            broker_account=self.account,
            api_key='test_api_key_public_only',
        )
        self.creds.set_api_secret('super_secret_key_xyz_987')
        self.creds.save()

    def test_01_secret_encryption_roundtrip(self):
        """Verify API secrets are encrypted in DB and decryptable only via server cipher."""
        self.assertNotEqual(self.creds.api_secret_encrypted, 'super_secret_key_xyz_987')
        self.assertEqual(self.creds.get_api_secret(), 'super_secret_key_xyz_987')

        token = encrypt_secret('another_secret')
        self.assertNotIn('another_secret', token)
        self.assertEqual(decrypt_secret(token), 'another_secret')

    def test_02_hmac_signature_generation(self):
        """Verify Delta Exchange REST HMAC-SHA256 signature construction."""
        client = DeltaExchangeClient('my_key', 'my_secret', environment='production')
        self.assertEqual(client.base_url, 'https://api.india.delta.exchange')
        ts, sig = client._generate_signature('GET', '/v2/fills', '?page_size=50', '')
        expected_msg = f"GET{ts}/v2/fills?page_size=50"
        expected_sig = hmac.new(b'my_secret', expected_msg.encode('utf-8'), hashlib.sha256).hexdigest()
        self.assertEqual(sig, expected_sig)

    def test_03_api_error_handling_signature_and_ip(self):
        """Verify clear error handling for signature mismatch and IP whitelist rejections."""
        client = DeltaExchangeClient('bad_key', 'bad_secret')

        mock_sig_resp = MagicMock()
        mock_sig_resp.ok = False
        mock_sig_resp.status_code = 401
        mock_sig_resp.json.return_value = {'success': False, 'error': {'code': 'SignatureMismatch', 'message': 'Signature mismatch'}}
        mock_sig_resp.text = 'Signature mismatch'

        with patch.object(client.session, 'request', return_value=mock_sig_resp):
            with self.assertRaises(DeltaAPIError) as ctx:
                client.test_connection()
            self.assertIn('Signature mismatch', str(ctx.exception))

        mock_ip_resp = MagicMock()
        mock_ip_resp.ok = False
        mock_ip_resp.status_code = 403
        mock_ip_resp.json.return_value = {'success': False, 'error': {'code': 'IPBlocked', 'message': 'IP not whitelisted'}}
        mock_ip_resp.text = 'IP not whitelisted'

        with patch.object(client.session, 'request', return_value=mock_ip_resp):
            with self.assertRaises(DeltaAPIError) as ctx2:
                client.test_connection()
            self.assertIn('IP Address Whitelist Error', str(ctx2.exception))

    def test_04_historical_sync_partial_fills_sl_tp_funding_and_dedup(self):
        """
        Tests:
        - Partial entries (3 fills -> 1 grouped position with weighted avg 90,100)
        - Partial exits (50% then 50%)
        - Actual trading commissions + funding fees -> Net P&L
        - Broker Stop-Loss & Take-Profit detection & modification
        - Duplicate prevention when running sync twice
        """
        t0 = datetime.datetime(2026, 11, 20, 8, 0, 0, tzinfo=datetime.timezone.utc)
        t1 = datetime.datetime(2026, 11, 20, 8, 5, 0, tzinfo=datetime.timezone.utc)
        t2 = datetime.datetime(2026, 11, 20, 8, 10, 0, tzinfo=datetime.timezone.utc)
        t3 = datetime.datetime(2026, 11, 20, 10, 0, 0, tzinfo=datetime.timezone.utc)
        t4 = datetime.datetime(2026, 11, 20, 11, 0, 0, tzinfo=datetime.timezone.utc)

        mock_balances = [{'asset_symbol': 'USD', 'balance': '1500.00'}]
        mock_positions = [{
            'product_id': 27,
            'size': 0,
            'entry_price': '0',
            'margin': '0',
            'leverage': '25',
            'realized_pnl': '4.80',
            'unrealized_pnl': '0'
        }]
        mock_products = [{
            'id': 27,
            'symbol': 'BTCUSD',
            'contract_value': '0.001',
            'tick_size': '0.5',
            'quoting_asset': {'symbol': 'USD'},
            'settling_asset': {'symbol': 'USD'},
        }]
        mock_orders = [
            {
                'id': 'ord_tp_1',
                'product_id': 27,
                'symbol': 'BTCUSD',
                'side': 'sell',
                'order_type': 'limit_order',
                'stop_order_type': 'take_profit',
                'size': '2',
                'unfilled_size': '0',
                'limit_price': '91500',
                'state': 'closed',
                'bracket_order_id': 'brk_1',
                'created_at': t4.isoformat(),
            },
            {
                'id': 'ord_sl_1',
                'product_id': 27,
                'symbol': 'BTCUSD',
                'side': 'sell',
                'order_type': 'stop_market_order',
                'stop_order_type': 'stop_loss',
                'size': '4',
                'unfilled_size': '0',
                'stop_price': '89800',
                'state': 'cancelled',
                'created_at': t0.isoformat(),
            }
        ]
        # 3 partial entry fills + 2 partial exit fills
        mock_fills = [
            {'id': 'fill_1', 'order_id': 'ord_entry_1', 'product_id': 27, 'symbol': 'BTCUSD', 'side': 'buy', 'role': 'maker', 'price': '90000', 'size': '1', 'fee': '0.02', 'realized_pnl': '0', 'created_at': t0.isoformat()},
            {'id': 'fill_2', 'order_id': 'ord_entry_1', 'product_id': 27, 'symbol': 'BTCUSD', 'side': 'buy', 'role': 'maker', 'price': '90100', 'size': '2', 'fee': '0.04', 'realized_pnl': '0', 'created_at': t1.isoformat()},
            {'id': 'fill_3', 'order_id': 'ord_entry_1', 'product_id': 27, 'symbol': 'BTCUSD', 'side': 'buy', 'role': 'taker', 'price': '90200', 'size': '1', 'fee': '0.05', 'realized_pnl': '0', 'created_at': t2.isoformat()},
            {'id': 'fill_4', 'order_id': 'ord_tp_0', 'product_id': 27, 'symbol': 'BTCUSD', 'side': 'sell', 'role': 'maker', 'price': '91100', 'size': '2', 'fee': '0.04', 'realized_pnl': '2.00', 'created_at': t3.isoformat()},
            {'id': 'fill_5', 'order_id': 'ord_tp_1', 'product_id': 27, 'symbol': 'BTCUSD', 'side': 'sell', 'role': 'maker', 'price': '91500', 'size': '2', 'fee': '0.05', 'realized_pnl': '2.80', 'created_at': t4.isoformat()},
        ]
        # Funding fee paid (-0.15 USD) during open trade
        mock_funding = [
            {'id': 'fund_1', 'symbol': 'BTCUSD', 'transaction_type': 'funding', 'description': 'Funding fee BTCUSD', 'amount': '-0.15', 'created_at': t3.isoformat()}
        ]

        engine = DeltaSyncEngine(self.account)
        with patch.object(engine.client, 'get_wallet_balances', return_value=mock_balances), \
             patch.object(engine.client, 'get_positions', return_value=mock_positions), \
             patch.object(engine.client, 'get_products', return_value=mock_products), \
             patch.object(engine.client, 'get_open_orders', return_value=[]), \
             patch.object(engine.client, 'get_historical_orders', return_value=mock_orders), \
             patch.object(engine.client, 'get_fills', return_value=mock_fills), \
             patch.object(engine.client, 'get_wallet_transactions', return_value=mock_funding):
            res1 = engine.sync_all(sync_type='REST_INITIAL')

        self.assertTrue(res1['success'])
        self.assertEqual(JournalTrade.objects.filter(user=self.user).count(), 1)
        jt = JournalTrade.objects.get(user=self.user)

        # Weighted avg entry: (1*90000 + 2*90100 + 1*90200) / 4 = 90100.0000
        self.assertEqual(jt.entry_price, Decimal('90100.0000'))
        # Weighted avg exit: (2*91100 + 2*91500) / 4 = 91300.0000
        self.assertEqual(jt.exit_price, Decimal('91300.0000'))
        self.assertEqual(jt.lots, Decimal('4.0000'))
        self.assertEqual(jt.quantity, Decimal('0.004000'))
        self.assertEqual(jt.status, 'CLOSED')
        self.assertEqual(jt.exit_reason, 'TAKE_PROFIT')
        self.assertEqual(jt.tp_order_id, 'ord_tp_1')
        # Gross PnL = (91300 - 90100) * 0.004 = 4.8000
        self.assertEqual(jt.gross_pnl, Decimal('4.8000'))
        # Fees = 0.02 + 0.04 + 0.05 + 0.04 + 0.05 = 0.2000; Funding = 0.1500
        self.assertEqual(jt.trading_fees, Decimal('0.2000'))
        self.assertEqual(jt.funding_fees, Decimal('0.1500'))
        # Net PnL = 4.80 - 0.20 - 0.15 = 4.4500 USD => 4.45 * 85 = 378.25 INR
        self.assertEqual(jt.net_pnl, Decimal('4.4500'))
        self.assertEqual(jt.net_pnl_inr, Decimal('378.25'))
        self.assertEqual(len(jt.executions_data), 5)

        # Re-run sync (Deduplication check: must still have exactly 1 trade and 5 fills)
        with patch.object(engine.client, 'get_wallet_balances', return_value=mock_balances), \
             patch.object(engine.client, 'get_positions', return_value=mock_positions), \
             patch.object(engine.client, 'get_products', return_value=mock_products), \
             patch.object(engine.client, 'get_open_orders', return_value=[]), \
             patch.object(engine.client, 'get_historical_orders', return_value=mock_orders), \
             patch.object(engine.client, 'get_fills', return_value=mock_fills), \
             patch.object(engine.client, 'get_wallet_transactions', return_value=mock_funding):
            engine.sync_all(sync_type='MANUAL')

        self.assertEqual(JournalTrade.objects.filter(user=self.user).count(), 1)
        self.assertEqual(TradeExecution.objects.filter(broker_account=self.account).count(), 5)

    def test_05_position_reversal_splits_correctly(self):
        """Verify Long 2 -> Sell 5 closes the Long 2 and opens Short 3 cleanly."""
        t0 = datetime.datetime(2026, 11, 21, 9, 0, 0, tzinfo=datetime.timezone.utc)
        t1 = datetime.datetime(2026, 11, 21, 9, 30, 0, tzinfo=datetime.timezone.utc)

        TradeExecution.objects.create(
            broker_account=self.account,
            exchange_fill_id='rev_f1',
            exchange_order_id='rev_o1',
            product_id=27,
            symbol='ETHUSD',
            side='buy',
            price=Decimal('3000'),
            size=Decimal('2'),
            fee=Decimal('0.05'),
            executed_at=t0,
        )
        TradeExecution.objects.create(
            broker_account=self.account,
            exchange_fill_id='rev_f2',
            exchange_order_id='rev_o2',
            product_id=27,
            symbol='ETHUSD',
            side='sell',
            price=Decimal('3100'),
            size=Decimal('5'),
            fee=Decimal('0.10'),
            executed_at=t1,
        )

        engine = DeltaSyncEngine(self.account)
        with patch.object(engine.client, 'get_products', return_value=[]):
            created, _ = engine._reconcile_journal_trades()

        trades = list(JournalTrade.objects.filter(user=self.user, symbol='ETHUSD').order_by('entry_date'))
        self.assertEqual(len(trades), 2)
        self.assertEqual(trades[0].direction, 'LONG')
        self.assertEqual(trades[0].status, 'CLOSED')
        self.assertEqual(trades[0].lots, Decimal('2.0000'))
        self.assertEqual(trades[1].direction, 'SHORT')
        self.assertEqual(trades[1].status, 'OPEN')
        self.assertEqual(trades[1].lots, Decimal('3.0000'))

    def test_06_websocket_fill_order_and_sl_modification(self):
        """Verify live WebSocket fill + SL order modification tracking."""
        listener = DeltaWebSocketListener(str(self.account.id))

        with patch('api.delta_sync.DeltaExchangeClient.get_products', return_value=[]):
            listener._save_ws_fill_sync({
                'id': 'ws_fill_100',
                'order_id': 'ws_ord_100',
                'symbol': 'XAUUSD',
                'side': 'buy',
                'role': 'taker',
                'price': '2750.00',
                'size': '10',
                'fee': '0.12',
                'realized_pnl': '0'
            })
            # Initial SL order placed at 2730
            listener._save_ws_order_sync({
                'id': 'ws_sl_101',
                'symbol': 'XAUUSD',
                'side': 'sell',
                'order_type': 'stop_market_order',
                'size': '10',
                'stop_price': '2730.00',
                'state': 'pending'
            })
            # Modify SL to 2740
            listener._save_ws_order_sync({
                'id': 'ws_sl_101',
                'symbol': 'XAUUSD',
                'side': 'sell',
                'order_type': 'stop_market_order',
                'size': '10',
                'stop_price': '2740.00',
                'state': 'pending'
            })

            # Reconcile SL order updates onto open XAUUSD trade
            engine = DeltaSyncEngine(self.account)
            engine._reconcile_journal_trades()

        jt = JournalTrade.objects.get(user=self.user, symbol='XAUUSD')
        self.assertEqual(jt.status, 'OPEN')
        self.assertEqual(jt.stop_loss, Decimal('2740.0000'))
        self.assertEqual(jt.sl_order_id, 'ws_sl_101')

    def test_07_api_endpoints_status_and_mock_seed(self):
        """Verify REST API endpoints for status, mock seed, trades retrieval, and metadata update."""
        api_client = APIClient()
        seed_res = api_client.post('/api/broker/delta/mock-seed/')
        self.assertEqual(seed_res.status_code, 200)
        self.assertTrue(seed_res.json()['success'])

        status_res = api_client.get('/api/broker/delta/status/')
        self.assertEqual(status_res.status_code, 200)
        self.assertTrue(status_res.json()['connected'])

        trades_res = api_client.get('/api/broker/delta/trades/')
        self.assertEqual(trades_res.status_code, 200)
        trades = trades_res.json()['trades']
        self.assertGreaterEqual(len(trades), 3)

        # Edit journal notes/strategy on first automated trade
        tid = trades[0]['id']
        patch_res = api_client.patch(
            f'/api/broker/delta/trades/{tid}/',
            data={'notes': 'Updated post-trade review note', 'session': 'London'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()['trade']['notes'], 'Updated post-trade review note')
        self.assertEqual(patch_res.json()['trade']['session'], 'London')
