import { authService } from './auth';
import {
  DJANGO_BROKER_DELTA_CONNECT_URL,
  DJANGO_BROKER_DELTA_STATUS_URL,
  DJANGO_BROKER_DELTA_SYNC_URL,
  DJANGO_BROKER_DELTA_DISCONNECT_URL,
  DJANGO_BROKER_DELTA_TRADES_URL,
  DJANGO_BROKER_DELTA_MOCK_SEED_URL,
} from './apiConfig';

const getAuthHeaders = () => {
  const token = authService.getToken();
  const headers = { 'Content-Type': 'application/json' };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
};

export const brokerService = {
  /**
   * Fetches the current connection status of Delta Exchange India.
   */
  getStatus: async () => {
    try {
      const res = await fetch(DJANGO_BROKER_DELTA_STATUS_URL, {
        method: 'GET',
        headers: getAuthHeaders(),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (err) {
      console.warn('Delta status fetch error:', err);
      return { connected: false, status: 'DISCONNECTED', error: err.message };
    }
  },

  /**
   * Connects a Delta Exchange India account with API key & secret.
   * Credentials are sent over HTTPS and encrypted on the backend.
   */
  connectDelta: async ({ apiKey, apiSecret, environment = 'production', isDemo = false }) => {
    try {
      const res = await fetch(DJANGO_BROKER_DELTA_CONNECT_URL, {
        method: 'POST',
        headers: getAuthHeaders(),
        body: JSON.stringify({ apiKey, apiSecret, environment, isDemo }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.error || 'Failed to connect Delta Exchange account.');
      }
      return data;
    } catch (err) {
      throw err;
    }
  },

  /**
   * Triggers an immediate manual synchronization of historical orders, fills, and positions.
   */
  syncNow: async () => {
    try {
      const res = await fetch(DJANGO_BROKER_DELTA_SYNC_URL, {
        method: 'POST',
        headers: getAuthHeaders(),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.error || 'Delta sync failed.');
      }
      return data;
    } catch (err) {
      throw err;
    }
  },

  /**
   * Disconnects the Delta Exchange account and safely erases credentials.
   */
  disconnectDelta: async () => {
    try {
      const res = await fetch(DJANGO_BROKER_DELTA_DISCONNECT_URL, {
        method: 'POST',
        headers: getAuthHeaders(),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Failed to disconnect.');
      return data;
    } catch (err) {
      throw err;
    }
  },

  /**
   * Fetches all reconciled Delta Exchange JournalTrades with executions and orders.
   */
  getDeltaTrades: async () => {
    try {
      const res = await fetch(DJANGO_BROKER_DELTA_TRADES_URL, {
        method: 'GET',
        headers: getAuthHeaders(),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      return data.trades || [];
    } catch (err) {
      console.warn('Failed to fetch Delta trades:', err);
      return [];
    }
  },

  /**
   * Updates editable journal metadata (strategy, notes, emotions, mistakes, session, confluences)
   * on an automated Delta Exchange JournalTrade.
   */
  updateDeltaTrade: async (tradeId, updates) => {
    try {
      const url = `${DJANGO_BROKER_DELTA_TRADES_URL}${tradeId}/`;
      const res = await fetch(url, {
        method: 'PATCH',
        headers: getAuthHeaders(),
        body: JSON.stringify(updates),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.error || 'Failed to update trade journal metadata.');
      }
      return data.trade;
    } catch (err) {
      throw err;
    }
  },

  /**
   * Seeds verified realistic Delta Exchange trades (for demo / testing verification).
   */
  seedMockTrades: async () => {
    try {
      const res = await fetch(DJANGO_BROKER_DELTA_MOCK_SEED_URL, {
        method: 'POST',
        headers: getAuthHeaders(),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.error || 'Failed to seed sample trades.');
      }
      return data;
    } catch (err) {
      throw err;
    }
  },
};
