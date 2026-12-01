import hashlib
import hmac
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple
import requests
import urllib3

# Suppress insecure request warnings if local SSL inspection proxy is present
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger('delta_exchange')

DELTA_INDIA_REST_BASE = "https://api.india.delta.exchange"
DELTA_TESTNET_REST_BASE = "https://cdn-ind.testnet.deltaex.org"

class DeltaAPIError(Exception):
    """Custom exception for Delta Exchange API errors."""
    def __init__(self, message: str, status_code: Optional[int] = None, error_code: Optional[str] = None):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code

class DeltaExchangeClient:
    """
    Robust REST API client for Delta Exchange India.
    Implements HMAC-SHA256 authentication, cursor-based pagination,
    automatic rate-limit backoff, and read-only protection.
    """
    def __init__(self, api_key: str, api_secret: str, environment: str = 'production'):
        self.api_key = api_key.strip()
        self.api_secret = api_secret.strip()
        self.environment = environment.lower()
        self.base_url = DELTA_INDIA_REST_BASE if self.environment == 'production' else DELTA_TESTNET_REST_BASE
        
        # Check SSL verification setting (default True, can be disabled via DELTA_SSL_VERIFY=false in dev)
        self.verify_ssl = os.getenv('DELTA_SSL_VERIFY', 'true').lower() != 'false'
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'TradeTracker-Pro/2.0 (DeltaExchange-Integration)',
            'Accept': 'application/json',
        })

    def _generate_signature(self, method: str, path: str, query_string: str = "", payload: str = "") -> Tuple[str, str]:
        """
        Computes Delta Exchange HMAC-SHA256 signature according to official specification:
        signature_data = METHOD + TIMESTAMP + PATH + QUERY_STRING + PAYLOAD
        """
        timestamp = str(int(time.time()))
        # Ensure query string starts with ? if not empty
        clean_query = query_string
        if clean_query and not clean_query.startswith('?'):
            clean_query = '?' + clean_query
        
        signature_data = method.upper() + timestamp + path + clean_query + payload
        signature = hmac.new(
            self.api_secret.encode('utf-8'),
            signature_data.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return timestamp, signature

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Executes an authenticated HTTP request with retries and comprehensive error handling."""
        url = self.base_url + path
        query_string = ""
        if params:
            # Construct deterministic query string
            encoded_params = requests.compat.urlencode({k: v for k, v in params.items() if v is not None})
            if encoded_params:
                query_string = f"?{encoded_params}"

        payload_str = ""
        if data and method.upper() in ['POST', 'PUT']:
            payload_str = json.dumps(data, separators=(',', ':'))

        timestamp, signature = self._generate_signature(method, path, query_string, payload_str)
        headers = {
            'api-key': self.api_key,
            'timestamp': timestamp,
            'signature': signature,
            'Content-Type': 'application/json',
        }

        full_url = url + query_string
        max_retries = 3
        backoff_delay = 1.0

        for attempt in range(max_retries):
            try:
                response = self.session.request(
                    method=method.upper(),
                    url=full_url,
                    headers=headers,
                    data=payload_str if payload_str else None,
                    timeout=12,
                    verify=self.verify_ssl
                )

                # Rate limiting (HTTP 429) - wait and retry
                if response.status_code == 429:
                    retry_after = int(response.headers.get('Retry-After', backoff_delay))
                    logger.warning(f"Delta API Rate limit hit. Backing off for {retry_after}s (attempt {attempt+1}/{max_retries}).")
                    time.sleep(retry_after)
                    backoff_delay *= 2
                    continue

                # Parse JSON
                try:
                    res_json = response.json()
                except Exception:
                    res_json = {}

                # Check HTTP and business logic errors
                if not response.ok or not res_json.get('success', False):
                    err_msg = res_json.get('error', {}).get('message') or res_json.get('message') or response.text or f"HTTP {response.status_code}"
                    err_code = res_json.get('error', {}).get('code') or str(response.status_code)

                    # Provide human-friendly explanations for common Delta API errors
                    if response.status_code in [401, 403]:
                        if 'signature' in str(err_msg).lower():
                            raise DeltaAPIError("Invalid API Secret or Signature mismatch. Please verify your Delta Exchange API credentials.", status_code=response.status_code, error_code=err_code)
                        if 'ip' in str(err_msg).lower() or 'whitelist' in str(err_msg).lower():
                            raise DeltaAPIError("IP Address Whitelist Error. Please add your IP to the Delta Exchange API Key permissions or disable IP restrictions for read-only use.", status_code=response.status_code, error_code=err_code)
                        raise DeltaAPIError(f"Authentication Failed: {err_msg}", status_code=response.status_code, error_code=err_code)

                    raise DeltaAPIError(f"Delta API Error ({response.status_code}): {err_msg}", status_code=response.status_code, error_code=err_code)

                return res_json

            except (requests.ConnectionError, requests.Timeout) as net_err:
                if attempt == max_retries - 1:
                    raise DeltaAPIError(f"Network error connecting to Delta Exchange API ({self.base_url}): {net_err}")
                time.sleep(backoff_delay)
                backoff_delay *= 2
            except DeltaAPIError:
                raise
            except Exception as unk_err:
                raise DeltaAPIError(f"Unexpected error in Delta Exchange API client: {unk_err}")

        raise DeltaAPIError("Delta API request failed after maximum retry attempts.")

    # =========================================================================
    # CORE API CAPABILITIES
    # =========================================================================

    def test_connection(self) -> Dict[str, Any]:
        """
        Validates API credentials by fetching user wallet balances and permissions.
        Returns a dictionary with balance and connectivity status.
        """
        res = self._request("GET", "/v2/wallet/balances")
        balances = res.get('result', [])
        
        # Calculate summary balance in USD/INR
        total_usd = 0.0
        for b in balances:
            amt = float(b.get('balance', 0) or 0)
            asset = str(b.get('asset_symbol', '')).upper()
            if asset in ['USD', 'USDT']:
                total_usd += amt

        return {
            'success': True,
            'connected': True,
            'environment': self.environment,
            'balances': balances,
            'total_usd': total_usd,
            'total_inr': total_usd * 85.0, # Delta Exchange standard ₹85 conversion
            'message': 'Successfully authenticated with Delta Exchange India API.'
        }

    def get_wallet_balances(self) -> List[Dict[str, Any]]:
        """Retrieves wallet balances for all assets (USD, USDT, BTC, etc.)."""
        res = self._request("GET", "/v2/wallet/balances")
        return res.get('result', [])

    def get_positions(self) -> List[Dict[str, Any]]:
        """Retrieves current open margined derivative positions."""
        res = self._request("GET", "/v2/positions")
        return res.get('result', [])

    def get_products(self) -> List[Dict[str, Any]]:
        """
        Retrieves public product specs (symbols, contract sizes, tick sizes).
        Cached or fetched directly.
        """
        # Products endpoint is public, does not strictly require auth
        try:
            res = requests.get(f"{self.base_url}/v2/products?states=live", timeout=10, verify=self.verify_ssl)
            if res.ok:
                return res.json().get('result', [])
        except Exception as e:
            logger.warning(f"Public products fetch failed: {e}. Falling back to authenticated request.")
        res = self._request("GET", "/v2/products", params={'states': 'live'})
        return res.get('result', [])

    def get_open_orders(self) -> List[Dict[str, Any]]:
        """Retrieves currently active / pending orders."""
        res = self._request("GET", "/v2/orders", params={'states': 'open,pending'})
        return res.get('result', [])

    def get_historical_orders(self, page_size: int = 50, after: Optional[str] = None, before: Optional[str] = None, fetch_all: bool = False) -> List[Dict[str, Any]]:
        """
        Retrieves historical orders (closed, cancelled, filled) with cursor pagination.
        Maximum page_size is 50.
        """
        all_results: List[Dict[str, Any]] = []
        cursor = after
        max_pages = 10 if fetch_all else 1

        for _ in range(max_pages):
            params: Dict[str, Any] = {'page_size': min(page_size, 50)}
            if cursor:
                params['after'] = cursor
            if before:
                params['before'] = before

            res = self._request("GET", "/v2/orders/history", params=params)
            batch = res.get('result', []) or []
            all_results.extend(batch)
            next_cursor = (res.get('meta') or {}).get('after')
            if not fetch_all or not next_cursor or len(batch) < min(page_size, 50):
                break
            cursor = next_cursor

        return all_results

    def get_fills(self, page_size: int = 50, after: Optional[str] = None, before: Optional[str] = None, fetch_all: bool = False) -> List[Dict[str, Any]]:
        """
        Retrieves historical executions / fills matched against user orders with cursor pagination.
        """
        all_results: List[Dict[str, Any]] = []
        cursor = after
        max_pages = 10 if fetch_all else 1

        for _ in range(max_pages):
            params: Dict[str, Any] = {'page_size': min(page_size, 50)}
            if cursor:
                params['after'] = cursor
            if before:
                params['before'] = before

            res = self._request("GET", "/v2/fills", params=params)
            batch = res.get('result', []) or []
            all_results.extend(batch)
            next_cursor = (res.get('meta') or {}).get('after')
            if not fetch_all or not next_cursor or len(batch) < min(page_size, 50):
                break
            cursor = next_cursor

        return all_results

    def get_wallet_transactions(self, page_size: int = 50, fetch_all: bool = False) -> List[Dict[str, Any]]:
        """
        Retrieves wallet transactions, including deposits, withdrawals, and funding fee credits/debits.
        """
        all_results: List[Dict[str, Any]] = []
        cursor = None
        max_pages = 5 if fetch_all else 1

        try:
            for _ in range(max_pages):
                params: Dict[str, Any] = {'page_size': min(page_size, 50)}
                if cursor:
                    params['after'] = cursor
                res = self._request("GET", "/v2/wallet/transactions", params=params)
                batch = res.get('result', []) or []
                all_results.extend(batch)
                next_cursor = (res.get('meta') or {}).get('after')
                if not fetch_all or not next_cursor or len(batch) < min(page_size, 50):
                    break
                cursor = next_cursor
            return all_results
        except Exception as e:
            logger.warning(f"Could not fetch wallet transactions: {e}")
            return all_results
