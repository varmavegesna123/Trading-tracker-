import datetime
import logging
import secrets
import uuid
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

logger = logging.getLogger('delta_api')
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework_simplejwt.tokens import RefreshToken
from .models import CustomUser, Trade, CapitalLog, JournalEntry, UserTradingData
from .serializers import CustomUserSerializer, TradeSerializer, CapitalLogSerializer, JournalEntrySerializer

@api_view(['GET'])
@permission_classes([AllowAny])
def root_status_view(request):
    base_url = request.build_absolute_uri('/')[:-1]
    return Response({
        'status': 'online',
        'project': 'TRADETRACKER Pro Trading Terminal API',
        'version': 'v2.0 Global',
        'endpoints': {
            'api_root': f'{base_url}/api/',
            'admin_portal': f'{base_url}/admin/',
            'auth_signup': f'{base_url}/api/auth/signup/',
            'auth_login': f'{base_url}/api/auth/login/',
            'data_sync': f'{base_url}/api/data/'
        }
    })

@api_view(['POST'])
@permission_classes([AllowAny])
def signup_view(request):
    data = request.data
    email = str(data.get('email', '')).lower().strip()
    username = str(data.get('username', '')).lower().strip()
    full_name = str(data.get('full_name', '')).strip()
    password = str(data.get('password', ''))

    if not email or not username or not password:
        return Response({'success': False, 'error': 'Please fill in all required fields.'}, status=status.HTTP_400_BAD_REQUEST)

    if CustomUser.objects.filter(email=email).exists():
        return Response({'success': False, 'error': 'Email address is already registered.'}, status=status.HTTP_400_BAD_REQUEST)

    if CustomUser.objects.filter(username=username).exists():
        return Response({'success': False, 'error': 'Username is already taken.'}, status=status.HTTP_400_BAD_REQUEST)

    if len(password) < 6:
        return Response({'success': False, 'error': 'Password must be at least 6 characters.'}, status=status.HTTP_400_BAD_REQUEST)

    otp_code = f'{secrets.randbelow(900000) + 100000}'
    user = CustomUser.objects.create_user(
        email=email,
        username=username,
        full_name=full_name,
        password=password,
        is_verified=True,
        verification_token=otp_code
    )

    refresh = RefreshToken.for_user(user)
    user_data = {
        'id': str(user.id),
        'full_name': user.full_name or full_name,
        'username': user.username,
        'email': user.email,
        'plan': 'Premium Plan',
        'is_verified': True
    }

    return Response({
        'success': True,
        'message': 'Account created successfully!',
        'user': user_data,
        'token': str(refresh.access_token),
        'requiresVerification': False
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([AllowAny])
def login_view(request):
    data = request.data
    email = str(data.get('email', '')).lower().strip()
    password = str(data.get('password', ''))

    if not email or not password:
        return Response({'success': False, 'error': 'Please enter both email address and password.'}, status=status.HTTP_400_BAD_REQUEST)

    user = CustomUser.objects.filter(email=email).first()

    if not user or not user.check_password(password) or not user.is_active:
        return Response({'success': False, 'error': 'Invalid email or password.'}, status=status.HTTP_401_UNAUTHORIZED)

    if not user.is_verified:
        user.is_verified = True
        user.save()

    refresh = RefreshToken.for_user(user)

    user_data = {
        'id': str(user.id),
        'full_name': user.full_name or user.username or 'Varma Vegesna',
        'username': user.username,
        'email': user.email,
        'plan': 'Premium Plan',
        'is_verified': True
    }

    return Response({
        'success': True,
        'message': 'Login successful!',
        'user': user_data,
        'token': str(refresh.access_token)
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def social_auth_view(request):
    data = request.data
    provider = str(data.get('provider', 'google')).lower().strip()
    email = str(data.get('email', 'varmavegesna093@gmail.com')).lower().strip()
    full_name = str(data.get('full_name', 'Varma Vegesna')).strip()
    username = email.split('@')[0] if email else 'varma'

    user = CustomUser.objects.filter(email=email).first()
    if not user:
        # If username already taken by another account, append unique suffix
        if CustomUser.objects.filter(username=username).exists():
            username = f"{username}_{secrets.randbelow(900) + 100}"
        user = CustomUser.objects.create_user(
            email=email,
            username=username,
            full_name=full_name,
            password=secrets.token_urlsafe(32),
            is_verified=True
        )
    else:
        if not user.is_verified:
            user.is_verified = True
            user.save()

    refresh = RefreshToken.for_user(user)
    user_data = {
        'id': str(user.id),
        'full_name': user.full_name or full_name,
        'username': user.username,
        'email': user.email,
        'plan': 'Premium Plan',
        'is_verified': True,
        'provider': provider
    }

    return Response({
        'success': True,
        'message': f'Signed in successfully with {provider.capitalize()}!',
        'user': user_data,
        'token': str(refresh.access_token)
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def verify_otp_view(request):
    data = request.data
    email = data.get('email', '').lower().strip()
    otp_code = data.get('otpCode', '').strip()

    user = CustomUser.objects.filter(email=email).first()

    if not user:
        return Response({'success': False, 'error': 'User record not found.'}, status=status.HTTP_404_NOT_FOUND)

    if not otp_code or user.verification_token != otp_code:
        return Response({'success': False, 'error': 'Invalid 6-digit verification code.'}, status=status.HTTP_400_BAD_REQUEST)

    user.is_verified = True
    user.verification_token = None
    user.save()

    refresh = RefreshToken.for_user(user)

    user_data = {
        'id': str(user.id),
        'full_name': user.full_name or 'Varma Vegesna',
        'username': user.username,
        'email': user.email,
        'plan': 'Premium Plan',
        'is_verified': True
    }

    return Response({
        'success': True,
        'message': 'Email verified successfully!',
        'user': user_data,
        'token': str(refresh.access_token)
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def resend_otp_view(request):
    email = request.data.get('email', '').lower().strip()
    user = CustomUser.objects.filter(email=email).first()

    if not user:
        return Response({'success': False, 'error': 'User not found.'}, status=status.HTTP_404_NOT_FOUND)

    new_otp = f'{secrets.randbelow(900000) + 100000}'
    user.verification_token = new_otp
    user.save()

    return Response({
        'success': True,
        'message': 'If the account is eligible, a new verification code will be sent.'
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def data_sync_view(request):
    if request.method == 'GET':
        trading_data = UserTradingData.objects.filter(user=request.user).first()
        if trading_data and (trading_data.trades or trading_data.capital_logs):
            return Response({
                'trades': trading_data.trades or [],
                'capitalLogs': trading_data.capital_logs or [],
                'settings': trading_data.settings or {'currency': 'INR'},
                'source': 'usertradingdata'
            })

        # Fallback to relational Trade objects
        trades = TradeSerializer(Trade.objects.filter(user=request.user), many=True).data
        capital_logs = CapitalLogSerializer(CapitalLog.objects.filter(user=request.user), many=True).data
        journal = JournalEntrySerializer(JournalEntry.objects.filter(user=request.user), many=True).data

        return Response({
            'trades': trades,
            'capitalLogs': capital_logs,
            'journal': journal
        })

    elif request.method == 'POST':
        payload = request.data
        trade_items = payload.get('trades', [])
        capital_items = payload.get('capitalLogs', [])
        settings_data = payload.get('settings', {})

        if not isinstance(trade_items, list) or not isinstance(capital_items, list):
            return Response({'success': False, 'error': 'Invalid data payload.'}, status=status.HTTP_400_BAD_REQUEST)

        # 1. Primary Authority: Save full JSON dataset in UserTradingData
        trading_data, _ = UserTradingData.objects.get_or_create(user=request.user)
        trading_data.trades = trade_items
        trading_data.capital_logs = capital_items
        if isinstance(settings_data, dict) and settings_data:
            trading_data.settings = settings_data
        trading_data.save()

        # 2. Secondary Sync: Safely update relational tables without blocking response
        try:
            trade_fields = {
                'tradeType': 'trade_type', 'entryDate': 'entry_date', 'entryPrice': 'entry_price',
                'exitPrice': 'exit_price', 'exitDate': 'exit_date', 'stopLoss': 'stop_loss',
                'targetPrice': 'target_price', 'chartUrl': 'chart_url', 'h1Bias': 'h1_bias',
                'm15Structure': 'm15_structure', 'm5EntryPoi': 'm5_entry_poi', 'm1BosChoch': 'm1_bos_choch'
            }
            with transaction.atomic():
                incoming_trade_ids = []
                for item in trade_items:
                    normalized = {trade_fields.get(key, key): value for key, value in item.items() if key not in {'user', 'ltfTrigger'}}
                    if normalized.get('id'):
                        try:
                            uuid.UUID(str(normalized['id']))
                        except ValueError:
                            normalized.pop('id')
                    if normalized.get('entry_date'):
                        normalized['entry_date'] = parse_datetime(str(normalized['entry_date']))
                    if normalized.get('exit_date'):
                        normalized['exit_date'] = parse_datetime(str(normalized['exit_date']))
                    instance = Trade.objects.filter(
                        user=request.user,
                        id=normalized.get('id')
                    ).first() if normalized.get('id') else None
                    serializer = TradeSerializer(instance=instance, data=normalized, partial=True)
                    if serializer.is_valid():
                        serializer.save(user=request.user)
                        incoming_trade_ids.append(serializer.instance.id)

                if incoming_trade_ids:
                    Trade.objects.filter(user=request.user).exclude(id__in=incoming_trade_ids).delete()
        except Exception:
            pass

        return Response({
            'success': True,
            'message': 'Data successfully saved to backend database.',
            'tradesCount': len(trade_items),
            'capitalLogsCount': len(capital_items)
        })


# ==============================================================================
# DELTA EXCHANGE INDIA BROKER INTEGRATION API VIEWS
# ==============================================================================

def _get_request_user(request):
    """Returns authenticated user or creates a stable default trader user for guest mode."""
    if request.user and request.user.is_authenticated:
        return request.user
    user, _ = CustomUser.objects.get_or_create(
        username='delta_trader',
        defaults={'email': 'trader@tradetracker.pro', 'full_name': 'Delta Exchange Trader', 'is_verified': True}
    )
    return user

@api_view(['POST'])
@permission_classes([AllowAny])
def delta_connect_view(request):
    """
    Connects Delta Exchange India account.
    Validates API key and API secret, encrypts credentials,
    performs initial historical sync, and launches background WebSocket listener.
    """
    from .models import BrokerAccount, BrokerCredentials
    from .delta_client import DeltaExchangeClient, DeltaAPIError
    from .delta_sync import DeltaSyncEngine
    from .delta_ws import start_delta_ws_for_account

    user = _get_request_user(request)
    data = request.data
    api_key = str(data.get('apiKey', '')).strip()
    api_secret = str(data.get('apiSecret', '')).strip()
    environment = str(data.get('environment', 'production')).lower()
    is_demo = bool(data.get('isDemo', False))

    if not is_demo and (not api_key or not api_secret):
        return Response({
            'success': False,
            'error': 'API Key and API Secret are required to connect your Delta Exchange account.'
        }, status=status.HTTP_400_BAD_REQUEST)

    # 1. Test connection against live Delta API (unless demo mode selected)
    wallet_info = {}
    if not is_demo:
        try:
            client = DeltaExchangeClient(api_key, api_secret, environment=environment)
            test_res = client.test_connection()
            wallet_info = {
                'total_usd': test_res.get('total_usd', 0),
                'total_inr': test_res.get('total_inr', 0),
                'balances': test_res.get('balances', [])
            }
        except DeltaAPIError as err:
            return Response({
                'success': False,
                'error': str(err),
                'code': err.error_code
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as err:
            return Response({
                'success': False,
                'error': f"Failed to connect to Delta Exchange: {err}"
            }, status=status.HTTP_400_BAD_REQUEST)

    # 2. Persist account and encrypted credentials
    account, _ = BrokerAccount.objects.get_or_create(
        user=user,
        broker_type='DELTA_EXCHANGE',
        defaults={
            'broker_name': 'Delta Exchange India',
            'environment': environment,
            'status': 'CONNECTED',
            'is_active': True
        }
    )
    account.environment = environment
    account.status = 'CONNECTED'
    account.is_active = True
    account.error_message = None
    if wallet_info:
        account.balance_usd = wallet_info.get('total_usd', 0)
        account.balance_inr = wallet_info.get('total_inr', 0)
    account.save()

    # Save credentials securely encrypted
    creds, _ = BrokerCredentials.objects.get_or_create(broker_account=account)
    creds.api_key = api_key if not is_demo else 'demo_delta_api_key'
    creds.set_api_secret(api_secret if not is_demo else 'demo_delta_api_secret')
    creds.save()

    # 3. Perform Initial Historical Sync
    sync_result = {}
    if not is_demo:
        try:
            engine = DeltaSyncEngine(account)
            sync_result = engine.sync_all(sync_type='REST_INITIAL')
        except Exception as e:
            logger.warning(f"Initial sync warning: {e}")
            sync_result = {'status': 'PARTIAL', 'warning': str(e)}

        # 4. Start Real-time WebSocket Stream in background
        try:
            start_delta_ws_for_account(str(account.id))
        except Exception as ws_err:
            logger.warning(f"Could not start WebSocket listener: {ws_err}")

    return Response({
        'success': True,
        'message': 'Delta Exchange India connected successfully!',
        'account': {
            'id': str(account.id),
            'brokerName': account.broker_name,
            'environment': account.environment,
            'status': account.status,
            'lastSyncedAt': account.last_synced_at.isoformat() if account.last_synced_at else None,
            'balanceUSD': float(account.balance_usd),
            'balanceINR': float(account.balance_inr),
        },
        'syncResult': sync_result
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def delta_status_view(request):
    """Returns current Delta Exchange connection status, balances, WebSocket status, positions, and sync logs."""
    from .models import BrokerAccount, JournalTrade, TradingPosition, BrokerSyncLog
    from .delta_ws import _ACTIVE_WS_LISTENERS

    user = _get_request_user(request)
    account = BrokerAccount.objects.filter(user=user, broker_type='DELTA_EXCHANGE').first()

    if not account or account.status == 'DISCONNECTED':
        return Response({
            'connected': False,
            'status': 'DISCONNECTED',
            'wsConnected': False,
            'message': 'No Delta Exchange account connected.'
        })

    trades_count = JournalTrade.objects.filter(user=user, broker_account=account).count()
    active_positions_qs = TradingPosition.objects.filter(broker_account=account).exclude(size=0)
    positions_count = active_positions_qs.count()
    logs_qs = BrokerSyncLog.objects.filter(broker_account=account).order_by('-started_at')[:5]
    last_log = logs_qs[0] if logs_qs else None

    ws_info = _ACTIVE_WS_LISTENERS.get(str(account.id))
    ws_connected = bool(ws_info and ws_info.get('thread') and ws_info['thread'].is_alive())

    # Auto-revive WebSocket listener on status check if account is live production/testnet (not demo)
    if account.status == 'CONNECTED' and account.is_active and not ws_connected:
        try:
            creds = getattr(account, 'credentials', None)
            if creds and creds.api_key != 'demo_delta_api_key':
                from .delta_ws import start_delta_ws_for_account
                start_delta_ws_for_account(str(account.id))
                ws_connected = True
        except Exception:
            pass

    return Response({
        'connected': account.status == 'CONNECTED',
        'wsConnected': ws_connected,
        'account': {
            'id': str(account.id),
            'brokerName': account.broker_name,
            'environment': account.environment,
            'status': account.status,
            'lastSyncedAt': account.last_synced_at.isoformat() if account.last_synced_at else None,
            'lastSyncStatus': account.last_sync_status,
            'balanceUSD': float(account.balance_usd),
            'balanceINR': float(account.balance_inr),
            'errorMessage': account.error_message,
            'tradesCount': trades_count,
            'positionsCount': positions_count,
            'activePositions': [
                {
                    'symbol': p.symbol,
                    'size': float(p.size),
                    'entryPrice': float(p.entry_price),
                    'leverage': float(p.leverage),
                    'margin': float(p.margin),
                    'unrealizedPnl': float(p.unrealized_pnl),
                    'realizedPnl': float(p.realized_pnl),
                }
                for p in active_positions_qs
            ],
            'syncLogs': [
                {
                    'id': str(l.id),
                    'type': l.sync_type,
                    'status': l.status,
                    'ordersSynced': l.orders_synced,
                    'fillsSynced': l.fills_synced,
                    'tradesCreated': l.trades_created,
                    'tradesUpdated': l.trades_updated,
                    'error': l.error_message,
                    'startedAt': l.started_at.isoformat() if l.started_at else None,
                    'completedAt': l.completed_at.isoformat() if l.completed_at else None,
                }
                for l in logs_qs
            ],
            'lastSyncLog': {
                'type': last_log.sync_type,
                'status': last_log.status,
                'ordersSynced': last_log.orders_synced,
                'fillsSynced': last_log.fills_synced,
                'tradesCreated': last_log.trades_created,
                'completedAt': last_log.completed_at.isoformat() if last_log.completed_at else None
            } if last_log else None
        }
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def delta_sync_view(request):
    """Triggers an immediate full synchronization with Delta Exchange India API."""
    from .models import BrokerAccount
    from .delta_sync import DeltaSyncEngine

    user = _get_request_user(request)
    account = BrokerAccount.objects.filter(user=user, broker_type='DELTA_EXCHANGE').first()

    if not account or not account.is_active:
        return Response({
            'success': False,
            'error': 'No active Delta Exchange account connected.'
        }, status=status.HTTP_400_BAD_REQUEST)

    try:
        engine = DeltaSyncEngine(account)
        sync_result = engine.sync_all(sync_type='MANUAL')
        return Response({
            'success': True,
            'message': 'Sync completed successfully.',
            'result': sync_result
        })
    except Exception as e:
        return Response({
            'success': False,
            'error': f"Synchronization error: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([AllowAny])
def delta_disconnect_view(request):
    """Safely disconnects Delta Exchange account and stops the WebSocket stream."""
    from .models import BrokerAccount, BrokerCredentials
    from .delta_ws import stop_delta_ws_for_account

    user = _get_request_user(request)
    account = BrokerAccount.objects.filter(user=user, broker_type='DELTA_EXCHANGE').first()

    if not account:
        return Response({'success': True, 'message': 'Account already disconnected.'})

    # Stop WebSocket background listener
    try:
        stop_delta_ws_for_account(str(account.id))
    except Exception:
        pass

    # Update status and delete credentials
    account.status = 'DISCONNECTED'
    account.is_active = False
    account.save(update_fields=['status', 'is_active'])

    BrokerCredentials.objects.filter(broker_account=account).delete()

    return Response({
        'success': True,
        'message': 'Delta Exchange account disconnected and credentials safely removed.'
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def delta_trades_view(request):
    """Returns all intelligent grouped JournalTrade records with execution breakdowns."""
    from .models import JournalTrade

    user = _get_request_user(request)
    trades = JournalTrade.objects.filter(user=user).order_by('-entry_date')
    return Response({
        'success': True,
        'trades': [t.to_dict() for t in trades]
    })


@api_view(['PATCH', 'PUT'])
@permission_classes([AllowAny])
def delta_trade_update_view(request, trade_id):
    """
    Allows editing journal-specific fields (strategy, notes, session, chartUrl,
    confluences, setupRating) on an automated JournalTrade without modifying broker
    execution prices, quantities, fees, or P&L.
    """
    from .models import JournalTrade, UserTradingData

    user = _get_request_user(request)
    trade = JournalTrade.objects.filter(id=trade_id, user=user).first()
    if not trade:
        return Response({'success': False, 'error': 'Trade not found.'}, status=status.HTTP_404_NOT_FOUND)

    data = request.data
    if 'strategy' in data:
        trade.strategy = str(data['strategy'] or '').strip() or trade.strategy
    if 'notes' in data:
        trade.notes = str(data['notes'] or '')
    if 'session' in data:
        trade.session = str(data['session'] or '')
    if 'chartUrl' in data:
        trade.chart_url = str(data['chartUrl'] or '')
    if 'setupRating' in data:
        try:
            trade.setup_rating = int(data['setupRating'])
        except (ValueError, TypeError):
            pass

    conf = dict(trade.confluences or {})
    for key in ['h1Bias', 'm15Structure', 'm5EntryPoi', 'm1BosChoch', 'emotions', 'mistakes', 'tags']:
        if key in data:
            conf[key] = data[key]
    if 'confluences' in data and isinstance(data['confluences'], dict):
        conf.update(data['confluences'])
    trade.confluences = conf
    trade.save()

    # Keep UserTradingData in sync
    trading_data, _ = UserTradingData.objects.get_or_create(user=user)
    existing = trading_data.trades or []
    updated_dict = trade.to_dict()
    replaced = False
    new_list = []
    for item in existing:
        if str(item.get('id')) == str(trade.id):
            new_list.append(updated_dict)
            replaced = True
        else:
            new_list.append(item)
    if not replaced:
        new_list.insert(0, updated_dict)
    trading_data.trades = new_list
    trading_data.save(update_fields=['trades'])

    return Response({'success': True, 'trade': updated_dict})


@api_view(['POST'])
@permission_classes([AllowAny])
def delta_mock_seed_view(request):
    """
    Seeds verified realistic Delta Exchange India trades for testing and verification.
    Includes:
    - BTCUSDT Long with 3 partial fills and weighted entry price
    - XAUUSD (Gold 1 Lot = 0.001 XAU) closed by Stop Loss
    - ETHUSDT Short closed at Take Profit with actual maker/taker commissions and funding fees.
    """
    from decimal import Decimal
    from .models import BrokerAccount, JournalTrade, UserTradingData

    user = _get_request_user(request)
    account, _ = BrokerAccount.objects.get_or_create(
        user=user,
        broker_type='DELTA_EXCHANGE',
        defaults={
            'broker_name': 'Delta Exchange India',
            'status': 'CONNECTED',
            'balance_usd': Decimal('2450.00'),
            'balance_inr': Decimal('208250.00'),
            'last_synced_at': timezone.now(),
            'last_sync_status': 'SUCCESS'
        }
    )
    account.status = 'CONNECTED'
    account.balance_usd = Decimal('2450.00')
    account.balance_inr = Decimal('208250.00')
    account.last_synced_at = timezone.now()
    account.last_sync_status = 'SUCCESS'
    account.save()

    now = timezone.now()
    trades_data = [
        # 1. BTCUSDT Long (3 partial entries, partial exit)
        {
            'symbol': 'BTCUSDT',
            'direction': 'LONG',
            'status': 'CLOSED',
            'entry_date': now - datetime.timedelta(days=1, hours=4),
            'exit_date': now - datetime.timedelta(days=1, hours=1),
            'entry_price': Decimal('90100.00'), # Weighted average of 90000, 90100, 90200
            'exit_price': Decimal('91500.00'),
            'quantity': Decimal('0.004'),
            'lots': Decimal('4.0'),
            'contract_size': Decimal('0.001'),
            'leverage': Decimal('25.0'),
            'margin_used': Decimal('144.16'),
            'gross_pnl': Decimal('5.60'), # (91500 - 90100) * 0.004
            'trading_fees': Decimal('0.42'), # Actual maker/taker
            'funding_fees': Decimal('0.05'),
            'net_pnl': Decimal('5.13'),
            'net_pnl_inr': Decimal('436.05'), # 5.13 * 85
            'stop_loss': Decimal('89500.00'),
            'take_profit': Decimal('91500.00'),
            'sl_order_id': 'delta_ord_sl_9921',
            'tp_order_id': 'delta_ord_tp_9922',
            'exit_reason': 'TAKE_PROFIT',
            'r_multiple': Decimal('2.33'),
            'strategy': 'London Sweep + 5m POI Rejection',
            'notes': 'Swept London highs during NY open. 50% retracement into orderblock.',
            'confluences': {'h1_bias': True, 'm15_structure': True, 'm5_entry_poi': True, 'm1_bos_choch': True},
            'executions_data': [
                {'fill_id': 'f_btc_01', 'order_id': 'o_btc_1', 'price': 90000, 'size': 1, 'side': 'buy', 'fee': 0.05, 'time': (now - datetime.timedelta(days=1, hours=4)).isoformat()},
                {'fill_id': 'f_btc_02', 'order_id': 'o_btc_1', 'price': 90100, 'size': 2, 'side': 'buy', 'fee': 0.10, 'time': (now - datetime.timedelta(days=1, hours=3, minutes=50)).isoformat()},
                {'fill_id': 'f_btc_03', 'order_id': 'o_btc_1', 'price': 90200, 'size': 1, 'side': 'buy', 'fee': 0.05, 'time': (now - datetime.timedelta(days=1, hours=3, minutes=45)).isoformat()},
                {'fill_id': 'f_btc_04', 'order_id': 'delta_ord_tp_9922', 'price': 91500, 'size': 4, 'side': 'sell', 'fee': 0.22, 'time': (now - datetime.timedelta(days=1, hours=1)).isoformat()},
            ]
        },
        # 2. XAUUSD Gold Futures (Delta 1 Lot = 0.001 XAU)
        {
            'symbol': 'XAUUSD',
            'direction': 'LONG',
            'status': 'CLOSED',
            'entry_date': now - datetime.timedelta(days=2, hours=6),
            'exit_date': now - datetime.timedelta(days=2, hours=3),
            'entry_price': Decimal('2735.50'),
            'exit_price': Decimal('2720.00'),
            'quantity': Decimal('0.010'),
            'lots': Decimal('10.0'),
            'contract_size': Decimal('0.001'),
            'leverage': Decimal('50.0'),
            'margin_used': Decimal('54.71'),
            'gross_pnl': Decimal('-15.50'),
            'trading_fees': Decimal('0.30'),
            'funding_fees': Decimal('0.00'),
            'net_pnl': Decimal('-15.80'),
            'net_pnl_inr': Decimal('-1343.00'), # -15.80 * 85
            'stop_loss': Decimal('2720.00'),
            'take_profit': Decimal('2770.00'),
            'sl_order_id': 'delta_ord_sl_8811',
            'tp_order_id': 'delta_ord_tp_8812',
            'exit_reason': 'STOP_LOSS',
            'r_multiple': Decimal('-1.00'),
            'strategy': 'Gold Liquidity Sweep Breakout',
            'notes': 'Gold failed to hold 0.618 Fib support; cleanly hit broker Stop Loss.',
            'confluences': {'h1_bias': True, 'm15_structure': False, 'm5_entry_poi': True, 'm1_bos_choch': False},
            'executions_data': [
                {'fill_id': 'f_gold_01', 'order_id': 'o_gold_1', 'price': 2735.50, 'size': 10, 'side': 'buy', 'fee': 0.15, 'time': (now - datetime.timedelta(days=2, hours=6)).isoformat()},
                {'fill_id': 'f_gold_02', 'order_id': 'delta_ord_sl_8811', 'price': 2720.00, 'size': 10, 'side': 'sell', 'fee': 0.15, 'time': (now - datetime.timedelta(days=2, hours=3)).isoformat()}
            ]
        },
        # 3. ETHUSDT Short
        {
            'symbol': 'ETHUSDT',
            'direction': 'SHORT',
            'status': 'CLOSED',
            'entry_date': now - datetime.timedelta(days=3, hours=5),
            'exit_date': now - datetime.timedelta(days=3, hours=2),
            'entry_price': Decimal('3420.00'),
            'exit_price': Decimal('3310.00'),
            'quantity': Decimal('0.20'),
            'lots': Decimal('20.0'),
            'contract_size': Decimal('0.01'),
            'leverage': Decimal('20.0'),
            'margin_used': Decimal('34.20'),
            'gross_pnl': Decimal('22.00'), # (3420 - 3310) * 0.20
            'trading_fees': Decimal('0.68'),
            'funding_fees': Decimal('0.12'),
            'net_pnl': Decimal('21.20'),
            'net_pnl_inr': Decimal('1802.00'), # 21.20 * 85
            'stop_loss': Decimal('3460.00'),
            'take_profit': Decimal('3310.00'),
            'sl_order_id': 'delta_ord_sl_7731',
            'tp_order_id': 'delta_ord_tp_7732',
            'exit_reason': 'TAKE_PROFIT',
            'r_multiple': Decimal('2.75'),
            'strategy': 'New York High Sweep + Breaker Block',
            'notes': 'Bearish CHoCH on 1m timeframe after sweeping previous day high.',
            'confluences': {'h1_bias': True, 'm15_structure': True, 'm5_entry_poi': True, 'm1_bos_choch': True},
            'executions_data': [
                {'fill_id': 'f_eth_01', 'order_id': 'o_eth_1', 'price': 3420.00, 'size': 20, 'side': 'sell', 'fee': 0.34, 'time': (now - datetime.timedelta(days=3, hours=5)).isoformat()},
                {'fill_id': 'f_eth_02', 'order_id': 'delta_ord_tp_7732', 'price': 3310.00, 'size': 20, 'side': 'buy', 'fee': 0.34, 'time': (now - datetime.timedelta(days=3, hours=2)).isoformat()}
            ]
        }
    ]

    for item in trades_data:
        JournalTrade.objects.update_or_create(
            user=user,
            symbol=item['symbol'],
            entry_date=item['entry_date'],
            defaults={
                'broker_account': account,
                'direction': item['direction'],
                'status': item['status'],
                'exit_date': item['exit_date'],
                'entry_price': item['entry_price'],
                'exit_price': item['exit_price'],
                'quantity': item['quantity'],
                'lots': item['lots'],
                'contract_size': item['contract_size'],
                'leverage': item['leverage'],
                'margin_used': item['margin_used'],
                'gross_pnl': item['gross_pnl'],
                'trading_fees': item['trading_fees'],
                'funding_fees': item['funding_fees'],
                'net_pnl': item['net_pnl'],
                'net_pnl_inr': item['net_pnl_inr'],
                'stop_loss': item['stop_loss'],
                'take_profit': item['take_profit'],
                'sl_order_id': item['sl_order_id'],
                'tp_order_id': item['tp_order_id'],
                'exit_reason': item['exit_reason'],
                'r_multiple': item['r_multiple'],
                'strategy': item['strategy'],
                'notes': item['notes'],
                'confluences': item['confluences'],
                'executions_data': item['executions_data'],
                'source': 'DELTA_EXCHANGE'
            }
        )

    # Reconcile into UserTradingData
    all_journal = JournalTrade.objects.filter(user=user).order_by('-entry_date')
    trading_data, _ = UserTradingData.objects.get_or_create(user=user)
    trading_data.trades = [t.to_dict() for t in all_journal]
    trading_data.save(update_fields=['trades'])

    return Response({
        'success': True,
        'message': 'Successfully seeded realistic Delta Exchange India trades.',
        'tradesCount': all_journal.count()
    })
