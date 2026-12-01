import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser

class CustomUser(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=50, unique=True)
    full_name = models.CharField(max_length=150, blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    verification_token = models.CharField(max_length=6, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'full_name']

    def __str__(self):
        return f"{self.email} ({self.username})"


class Trade(models.Model):
    DIRECTION_CHOICES = [('LONG', 'Long'), ('SHORT', 'Short')]
    STATUS_CHOICES = [('OPEN', 'Open'), ('CLOSED', 'Closed')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='trades')
    symbol = models.CharField(max_length=20)
    direction = models.CharField(max_length=5, choices=DIRECTION_CHOICES, default='LONG')
    trade_type = models.CharField(max_length=20, default='Intraday')
    market = models.CharField(max_length=20, default='Equity')
    exchange = models.CharField(max_length=20, default='NSE')

    entry_date = models.DateTimeField()
    entry_price = models.DecimalField(max_digits=14, decimal_places=2)
    quantity = models.DecimalField(max_digits=14, decimal_places=2)

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='CLOSED')
    exit_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    exit_date = models.DateTimeField(null=True, blank=True)
    stop_loss = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    target_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    strategy = models.CharField(max_length=100, default='SMC Order Block')
    notes = models.TextField(blank=True, null=True)
    chart_url = models.TextField(blank=True, null=True)

    # Confluences
    h1_bias = models.BooleanField(default=False)
    m15_structure = models.BooleanField(default=False)
    m5_entry_poi = models.BooleanField(default=False)
    m1_bos_choch = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)


class CapitalLog(models.Model):
    TYPE_CHOICES = [('DEPOSIT', 'Deposit'), ('WITHDRAWAL', 'Withdrawal')]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='capital_logs')
    type = models.CharField(max_length=15, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateTimeField(auto_now_add=True)


class JournalEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='journal_entries')
    title = models.CharField(max_length=200)
    content = models.TextField()
    date = models.DateField(auto_now_add=True)


class UserTradingData(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='trading_data')
    trades = models.JSONField(default=list, blank=True)
    capital_logs = models.JSONField(default=list, blank=True)
    settings = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        trade_count = len(self.trades) if isinstance(self.trades, list) else 0
        return f"TradingData for {self.user.email} ({trade_count} trades)"


# ==============================================================================
# DELTA EXCHANGE INDIA AUTOMATED BROKER INTEGRATION MODELS
# ==============================================================================

class BrokerAccount(models.Model):
    STATUS_CHOICES = [
        ('CONNECTED', 'Connected'),
        ('DISCONNECTED', 'Disconnected'),
        ('SYNCING', 'Syncing'),
        ('ERROR', 'Error'),
    ]
    ENV_CHOICES = [
        ('production', 'Production (India)'),
        ('testnet', 'Testnet (India)'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='broker_accounts')
    broker_name = models.CharField(max_length=50, default='Delta Exchange India')
    broker_type = models.CharField(max_length=30, default='DELTA_EXCHANGE')
    environment = models.CharField(max_length=20, choices=ENV_CHOICES, default='production')
    account_id = models.CharField(max_length=100, blank=True, null=True)
    account_name = models.CharField(max_length=100, default='Primary Delta Account')
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DISCONNECTED')
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_sync_status = models.CharField(max_length=20, default='NEVER')
    error_message = models.TextField(blank=True, null=True)
    
    # Account Balance Snapshot (from Delta Wallet)
    balance_usd = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    balance_inr = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    margin_available = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    margin_blocked = models.DecimalField(max_digits=18, decimal_places=4, default=0)

    is_active = models.BooleanField(default=True)
    auto_sync = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.broker_name} ({self.user.email}) - {self.status}"


class BrokerCredentials(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker_account = models.OneToOneField(BrokerAccount, on_delete=models.CASCADE, related_name='credentials')
    api_key = models.CharField(max_length=255)
    api_secret_encrypted = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def set_api_secret(self, secret: str):
        from .crypto_utils import encrypt_secret
        self.api_secret_encrypted = encrypt_secret(secret)

    def get_api_secret(self) -> str:
        from .crypto_utils import decrypt_secret
        return decrypt_secret(self.api_secret_encrypted)

    def __str__(self):
        return f"Credentials for {self.broker_account}"


class BrokerSyncLog(models.Model):
    SYNC_TYPE_CHOICES = [
        ('REST_INITIAL', 'Historical REST Sync'),
        ('REST_INCREMENTAL', 'Incremental REST Sync'),
        ('WEBSOCKET', 'Live WebSocket Event'),
        ('MANUAL', 'Manual User Sync'),
    ]
    STATUS_CHOICES = [
        ('STARTED', 'Started'),
        ('SUCCESS', 'Success'),
        ('FAILED', 'Failed'),
        ('PARTIAL', 'Partial'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker_account = models.ForeignKey(BrokerAccount, on_delete=models.CASCADE, related_name='sync_logs')
    sync_type = models.CharField(max_length=30, choices=SYNC_TYPE_CHOICES, default='REST_INCREMENTAL')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='STARTED')
    
    orders_synced = models.IntegerField(default=0)
    fills_synced = models.IntegerField(default=0)
    trades_created = models.IntegerField(default=0)
    trades_updated = models.IntegerField(default=0)
    positions_synced = models.IntegerField(default=0)
    
    error_message = models.TextField(blank=True, null=True)
    details = models.JSONField(default=dict, blank=True)
    
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"SyncLog [{self.sync_type}] {self.status} at {self.started_at}"


class TradingOrder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker_account = models.ForeignKey(BrokerAccount, on_delete=models.CASCADE, related_name='orders')
    exchange_order_id = models.CharField(max_length=100, unique=True, db_index=True)
    product_id = models.IntegerField(null=True, blank=True, db_index=True)
    symbol = models.CharField(max_length=50, db_index=True)
    side = models.CharField(max_length=10) # buy, sell
    order_type = models.CharField(max_length=30) # market, limit, stop_market, stop_limit
    
    size = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    unfilled_size = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    limit_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    stop_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    
    state = models.CharField(max_length=30, db_index=True) # open, pending, closed, cancelled, rejected
    is_stop_loss = models.BooleanField(default=False)
    is_take_profit = models.BooleanField(default=False)
    bracket_order_id = models.CharField(max_length=100, blank=True, null=True)
    
    order_created_at = models.DateTimeField(null=True, blank=True)
    order_updated_at = models.DateTimeField(null=True, blank=True)
    raw_data = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"Order {self.exchange_order_id} ({self.symbol} {self.side} {self.size})"


class JournalTrade(models.Model):
    DIRECTION_CHOICES = [('LONG', 'Long'), ('SHORT', 'Short')]
    STATUS_CHOICES = [('OPEN', 'Open'), ('CLOSED', 'Closed')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='journal_trades')
    broker_account = models.ForeignKey(BrokerAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name='journal_trades')
    
    symbol = models.CharField(max_length=50, db_index=True)
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES, default='LONG')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='OPEN', db_index=True)
    trade_type = models.CharField(max_length=30, default='Futures')
    exchange = models.CharField(max_length=30, default='Delta Exchange')

    entry_date = models.DateTimeField(db_index=True)
    exit_date = models.DateTimeField(null=True, blank=True)
    
    # Financial metrics with Decimal precision
    entry_price = models.DecimalField(max_digits=18, decimal_places=4)
    exit_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6) # e.g. 0.015 BTC
    lots = models.DecimalField(max_digits=18, decimal_places=4, default=0) # e.g. 15 Lots
    contract_size = models.DecimalField(max_digits=18, decimal_places=6, default=0.001)
    
    leverage = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    margin_used = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    
    gross_pnl = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    trading_fees = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    funding_fees = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    net_pnl = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    
    currency = models.CharField(max_length=10, default='USD')
    net_pnl_inr = models.DecimalField(max_digits=18, decimal_places=2, default=0) # Delta ₹85 conversion
    
    # Risk management & Broker SL/TP tracking
    stop_loss = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    take_profit = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    sl_order_id = models.CharField(max_length=100, blank=True, null=True)
    tp_order_id = models.CharField(max_length=100, blank=True, null=True)
    exit_reason = models.CharField(max_length=30, blank=True, null=True) # TAKE_PROFIT, STOP_LOSS, MANUAL, LIQUIDATION
    r_multiple = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    
    # Journal-specific editable metadata
    strategy = models.CharField(max_length=100, default='Delta Orderflow / SMC')
    notes = models.TextField(blank=True, null=True)
    chart_url = models.TextField(blank=True, null=True)
    session = models.CharField(max_length=50, blank=True, default='New York')
    setup_rating = models.IntegerField(default=0) # 0-4
    confluences = models.JSONField(default=dict, blank=True)
    
    # Execution breakdown (fills and orders)
    executions_data = models.JSONField(default=list, blank=True)
    orders_data = models.JSONField(default=list, blank=True)
    source = models.CharField(max_length=30, default='DELTA_EXCHANGE')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.direction} {self.symbol} - Net: {self.net_pnl} {self.currency} ({self.status})"

    def to_dict(self):
        """Format as a dictionary compatible with the frontend TradeTracker models (base currency INR, 1 USD = 85 INR)."""
        rate = 85.0
        gross_usd = float(self.gross_pnl or 0)
        t_fees_usd = float(self.trading_fees or 0)
        f_fees_usd = float(self.funding_fees or 0)
        net_usd = float(self.net_pnl or 0)
        margin_usd = float(self.margin_used or 0)
        
        gross_inr = round(gross_usd * rate, 2)
        t_fees_inr = round(t_fees_usd * rate, 2)
        f_fees_inr = round(f_fees_usd * rate, 2)
        net_inr = float(self.net_pnl_inr) if self.net_pnl_inr else round(net_usd * rate, 2)
        margin_inr = round(margin_usd * rate, 2)
        conf = self.confluences or {}
        sym_upper = str(self.symbol or '').upper()
        market_type = 'Commodities' if ('XAU' in sym_upper or 'GOLD' in sym_upper) else 'Crypto'

        return {
            'id': str(self.id),
            'symbol': self.symbol,
            'direction': self.direction,
            'status': self.status,
            'tradeType': self.trade_type,
            'market': market_type,
            'exchange': self.exchange,
            'entryDate': self.entry_date.isoformat() if self.entry_date else '',
            'exitDate': self.exit_date.isoformat() if self.exit_date else '',
            'entryPrice': float(self.entry_price or 0),
            'exitPrice': float(self.exit_price) if self.exit_price is not None else None,
            'quantity': float(self.quantity or 0),
            'lots': float(self.lots or 0),
            'orderLots': float(self.lots or 0),
            'contractSize': float(self.contract_size or 0.001),
            'leverage': float(self.leverage or 1),
            'marginUsed': margin_inr,
            'margin': margin_inr,
            'marginUsedUSD': margin_usd,
            'grossPnL': gross_inr,
            'grossPnlUSD': gross_usd,
            'tradingFees': t_fees_inr,
            'tradingFeesUSD': t_fees_usd,
            'fundingFees': f_fees_inr,
            'fundingFeesUSD': f_fees_usd,
            'netPnL': net_inr,
            'netPnlUSD': net_usd,
            'pnlAmount': net_inr,
            'actualRealizedPnL': net_inr if self.status == 'CLOSED' else None,
            'pnlPercent': round((net_inr / margin_inr) * 100, 2) if margin_inr > 0 and self.status == 'CLOSED' else 0,
            'usdtRate': rate,
            'currency': self.currency,
            'stopLoss': float(self.stop_loss) if self.stop_loss is not None else None,
            'targetPrice': float(self.take_profit) if self.take_profit is not None else None,
            'takeProfit': float(self.take_profit) if self.take_profit is not None else None,
            'slOrderId': self.sl_order_id,
            'tpOrderId': self.tp_order_id,
            'exitReason': self.exit_reason,
            'rMultiple': float(self.r_multiple) if self.r_multiple is not None else None,
            'strategy': self.strategy,
            'notes': self.notes or '',
            'chartUrl': self.chart_url or '',
            'session': self.session,
            'h1Bias': bool(conf.get('h1_bias') or conf.get('h1Bias', False)),
            'm15Structure': bool(conf.get('m15_structure') or conf.get('m15Structure', False)),
            'm5EntryPoi': bool(conf.get('m5_entry_poi') or conf.get('m5EntryPoi', False)),
            'm1BosChoch': bool(conf.get('m1_bos_choch') or conf.get('m1BosChoch', False)),
            'confluences': conf,
            'executions': self.executions_data or [],
            'orders': self.orders_data or [],
            'source': self.source,
            'isAutomated': self.source == 'DELTA_EXCHANGE'
        }


class TradeExecution(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker_account = models.ForeignKey(BrokerAccount, on_delete=models.CASCADE, related_name='executions')
    journal_trade = models.ForeignKey(JournalTrade, on_delete=models.SET_NULL, null=True, blank=True, related_name='executions')
    
    exchange_fill_id = models.CharField(max_length=100, unique=True, db_index=True)
    exchange_order_id = models.CharField(max_length=100, db_index=True)
    product_id = models.IntegerField(null=True, blank=True)
    symbol = models.CharField(max_length=50, db_index=True)
    side = models.CharField(max_length=10) # buy, sell
    role = models.CharField(max_length=20, default='taker') # maker, taker
    
    price = models.DecimalField(max_digits=18, decimal_places=4)
    size = models.DecimalField(max_digits=18, decimal_places=6)
    fee = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    fee_currency = models.CharField(max_length=20, default='USD')
    realized_pnl = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    
    executed_at = models.DateTimeField(db_index=True)
    raw_data = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"Fill {self.exchange_fill_id} ({self.side} {self.size} @ {self.price})"


class TradingPosition(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker_account = models.ForeignKey(BrokerAccount, on_delete=models.CASCADE, related_name='positions')
    product_id = models.IntegerField(db_index=True)
    symbol = models.CharField(max_length=50)
    
    size = models.DecimalField(max_digits=18, decimal_places=6, default=0) # >0 Long, <0 Short, 0 Closed
    entry_price = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    liquidation_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    margin = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    leverage = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    
    realized_pnl = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    unrealized_pnl = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Position {self.symbol}: {self.size} @ {self.entry_price}"


class FundingTransaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker_account = models.ForeignKey(BrokerAccount, on_delete=models.CASCADE, related_name='funding_transactions')
    journal_trade = models.ForeignKey(JournalTrade, on_delete=models.SET_NULL, null=True, blank=True, related_name='funding_records')
    
    symbol = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=18, decimal_places=6) # negative = paid, positive = received
    currency = models.CharField(max_length=20, default='USD')
    exchange_txn_id = models.CharField(max_length=100, unique=True, db_index=True)
    transaction_time = models.DateTimeField(db_index=True)
    raw_data = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"Funding {self.exchange_txn_id} ({self.symbol}: {self.amount} {self.currency})"
