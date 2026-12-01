import React, { useState, useEffect } from 'react';
import {
  X,
  ShieldCheck,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Eye,
  EyeOff,
  Radio,
  Link2,
  Unlink,
  Clock,
  Lock,
  Activity,
  Sparkles
} from 'lucide-react';
import { ExchangeLogo } from './TradeModal';
import { brokerService } from '../services/brokerService';
import { formatCurrency, formatDateTime } from '../utils/formatters';

export function BrokerConnectionModal({
  isOpen,
  onClose,
  currency = 'INR',
  darkMode = true,
  onSyncSuccess,
}) {
  const isDark = Boolean(darkMode);

  const [statusData, setStatusData] = useState(null);
  const [loadingStatus, setLoadingStatus] = useState(false);

  // Connect form states (cleared immediately after submission)
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [showSecret, setShowSecret] = useState(false);
  const [environment, setEnvironment] = useState('production');

  const [submitting, setSubmitting] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const fetchStatus = async () => {
    setLoadingStatus(true);
    const res = await brokerService.getStatus();
    setStatusData(res);
    setLoadingStatus(false);
  };

  useEffect(() => {
    if (isOpen) {
      setErrorMsg('');
      setSuccessMsg('');
      fetchStatus();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const isConnected = Boolean(statusData?.connected);
  const account = statusData?.account || null;
  const wsConnected = Boolean(statusData?.wsConnected);

  const handleConnect = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');

    if (!apiKey.trim() || !apiSecret.trim()) {
      setErrorMsg('Please enter both your Delta Exchange API Key and API Secret.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await brokerService.connectDelta({
        apiKey: apiKey.trim(),
        apiSecret: apiSecret.trim(),
        environment,
        isDemo: false,
      });

      // Immediately clear credentials from frontend memory
      setApiKey('');
      setApiSecret('');
      setShowSecret(false);

      setSuccessMsg(res.message || 'Delta Exchange India connected and synchronized!');
      await fetchStatus();
      if (onSyncSuccess) await onSyncSuccess();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to authenticate with Delta Exchange India.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleManualSync = async () => {
    setErrorMsg('');
    setSuccessMsg('');
    setSyncing(true);
    try {
      const res = await brokerService.syncNow();
      const result = res.result || {};
      setSuccessMsg(
        `Synced ${result.fills_synced || 0} fills, ${result.orders_synced || 0} orders (${result.trades_created || 0} new / ${result.trades_updated || 0} updated trades).`
      );
      await fetchStatus();
      if (onSyncSuccess) await onSyncSuccess();
    } catch (err) {
      setErrorMsg(err.message || 'Synchronization failed.');
    } finally {
      setSyncing(false);
    }
  };

  const handleDisconnect = async () => {
    setErrorMsg('');
    setSuccessMsg('');
    setDisconnecting(true);
    try {
      await brokerService.disconnectDelta();
      setSuccessMsg('Delta Exchange disconnected and encrypted credentials erased.');
      await fetchStatus();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to disconnect account.');
    } finally {
      setDisconnecting(false);
    }
  };

  const handleSeedDemoTrades = async () => {
    setErrorMsg('');
    setSuccessMsg('');
    setSyncing(true);
    try {
      const res = await brokerService.seedMockTrades();
      setSuccessMsg(res.message || 'Delta Exchange sample trades imported!');
      await fetchStatus();
      if (onSyncSuccess) await onSyncSuccess();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to import verification trades.');
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div
      className={`fixed inset-0 z-50 flex items-center justify-center p-4 backdrop-blur-md overflow-y-auto font-sans ${
        isDark ? 'bg-black/80' : 'bg-slate-900/50'
      }`}
    >
      <div
        className={`w-full max-w-2xl rounded-2xl border shadow-2xl overflow-hidden my-8 ${
          isDark
            ? 'bg-[#0B0F17] border-[#1E2638] text-slate-100'
            : 'bg-white border-slate-200 text-slate-900'
        }`}
      >
        {/* Top Modal Header */}
        <div
          className={`px-6 py-5 border-b flex items-center justify-between ${
            isDark ? 'border-[#1E2638] bg-[#0E1320]' : 'border-slate-200 bg-slate-50'
          }`}
        >
          <div className="flex items-center space-x-3.5">
            <div
              className={`w-11 h-11 rounded-xl border flex items-center justify-center p-2 ${
                isDark
                  ? 'bg-[#111726] border-[#1E2638]'
                  : 'bg-white border-slate-200 shadow-xs'
              }`}
            >
              <ExchangeLogo exchange="Delta Exchange" className="w-7 h-7" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base font-extrabold font-jakarta tracking-tight">
                  Delta Exchange India
                </h2>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold font-mono border flex items-center space-x-1 ${
                    isConnected
                      ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                      : isDark
                      ? 'bg-slate-800 text-slate-400 border-slate-700'
                      : 'bg-slate-100 text-slate-500 border-slate-200'
                  }`}
                >
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      isConnected ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'
                    }`}
                  />
                  <span>{isConnected ? 'CONNECTED' : 'DISCONNECTED'}</span>
                </span>
              </div>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
                Automated Read-Only Order, Execution, SL/TP & Funding Synchronization
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className={`p-2 rounded-xl transition cursor-pointer ${
              isDark
                ? 'text-slate-400 hover:text-white hover:bg-[#1E2638]'
                : 'text-slate-500 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 space-y-5 max-h-[75vh] overflow-y-auto custom-scrollbar">
          {/* Status Notifications */}
          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs flex items-start space-x-2.5">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span className="leading-relaxed">{errorMsg}</span>
            </div>
          )}

          {successMsg && (
            <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs flex items-start space-x-2.5">
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
              <span className="leading-relaxed">{successMsg}</span>
            </div>
          )}

          {/* Read-Only Security Banner */}
          <div
            className={`p-4 rounded-xl border flex items-start space-x-3 ${
              isDark
                ? 'bg-sky-500/5 border-sky-500/20 text-slate-300'
                : 'bg-sky-50 border-sky-200 text-slate-700'
            }`}
          >
            <ShieldCheck className="w-5 h-5 text-sky-400 shrink-0 mt-0.5" />
            <div className="text-xs space-y-1">
              <p className="font-bold text-sky-400">Strict Read-Only Journal Security</p>
              <p className="leading-relaxed opacity-90">
                Create a <strong>Read-Only API Key</strong> in Delta Exchange India without trading or withdrawal
                permissions. Your API Secret is encrypted with AES-128 Fernet on the server and is never stored or
                exposed in browser JavaScript.
              </p>
            </div>
          </div>

          {loadingStatus && !statusData ? (
            <div className="py-10 text-center text-xs text-slate-400 flex items-center justify-center space-x-2">
              <RefreshCw className="w-4 h-4 animate-spin text-sky-400" />
              <span>Checking Delta Exchange connection status...</span>
            </div>
          ) : isConnected && account ? (
            /* CONNECTED STATE PANEL */
            <div className="space-y-5">
              {/* Telemetry Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div
                  className={`p-3.5 rounded-xl border ${
                    isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <span className="text-[10px] font-bold uppercase text-slate-400 block">
                    Wallet Balance
                  </span>
                  <span className="text-sm font-extrabold font-mono text-white dark:text-white text-slate-900 mt-1 block">
                    {formatCurrency(account.balanceINR || 0, currency)}
                  </span>
                  <span className="text-[10px] font-mono text-slate-400">
                    ${Number(account.balanceUSD || 0).toFixed(2)} USD
                  </span>
                </div>

                <div
                  className={`p-3.5 rounded-xl border ${
                    isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <span className="text-[10px] font-bold uppercase text-slate-400 block">
                    Stream Status
                  </span>
                  <div className="flex items-center space-x-1.5 mt-1">
                    <Radio
                      className={`w-3.5 h-3.5 ${
                        wsConnected ? 'text-emerald-400 animate-pulse' : 'text-amber-400'
                      }`}
                    />
                    <span className="text-xs font-extrabold font-mono">
                      {wsConnected ? 'WebSocket Live' : 'REST Polling'}
                    </span>
                  </div>
                  <span className="text-[10px] text-slate-400 capitalize block mt-0.5">
                    {account.environment || 'production'}
                  </span>
                </div>

                <div
                  className={`p-3.5 rounded-xl border ${
                    isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <span className="text-[10px] font-bold uppercase text-slate-400 block">
                    Imported Trades
                  </span>
                  <span className="text-sm font-extrabold font-mono text-sky-400 mt-1 block">
                    {account.tradesCount || 0} Trades
                  </span>
                  <span className="text-[10px] text-slate-400">
                    {account.positionsCount || 0} Active Pos
                  </span>
                </div>

                <div
                  className={`p-3.5 rounded-xl border ${
                    isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <span className="text-[10px] font-bold uppercase text-slate-400 block">
                    Last Sync (IST)
                  </span>
                  <span className="text-[11px] font-bold font-mono mt-1 block">
                    {account.lastSyncedAt ? formatDateTime(account.lastSyncedAt) : 'Pending'}
                  </span>
                  <span
                    className={`text-[10px] font-mono ${
                      account.lastSyncStatus === 'SUCCESS' ? 'text-emerald-400' : 'text-amber-400'
                    }`}
                  >
                    {account.lastSyncStatus || 'READY'}
                  </span>
                </div>
              </div>

              {/* Action Controls */}
              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    onClick={handleManualSync}
                    disabled={syncing}
                    className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-sky-600 hover:from-sky-600 hover:to-sky-700 text-white text-xs font-extrabold flex items-center space-x-2 shadow-md shadow-sky-500/20 disabled:opacity-50 cursor-pointer"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
                    <span>{syncing ? 'Synchronizing...' : 'Sync Now'}</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleSeedDemoTrades}
                    disabled={syncing}
                    className={`px-3.5 py-2.5 rounded-xl border text-xs font-bold flex items-center space-x-1.5 cursor-pointer transition ${
                      isDark
                        ? 'bg-[#111726] border-[#1E2638] text-slate-300 hover:text-white hover:border-sky-500/40'
                        : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                    <span>Import Verification Trades</span>
                  </button>
                </div>

                <button
                  type="button"
                  onClick={handleDisconnect}
                  disabled={disconnecting}
                  className="px-3.5 py-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 text-xs font-bold flex items-center space-x-1.5 disabled:opacity-50 cursor-pointer"
                >
                  <Unlink className="w-3.5 h-3.5" />
                  <span>{disconnecting ? 'Disconnecting...' : 'Disconnect Account'}</span>
                </button>
              </div>

              {/* Audit Sync Logs */}
              {Array.isArray(account.syncLogs) && account.syncLogs.length > 0 && (
                <div
                  className={`rounded-xl border p-4 space-y-2.5 ${
                    isDark ? 'bg-[#111726]/60 border-[#1E2638]' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <div className="flex items-center space-x-2 text-xs font-bold">
                    <Activity className="w-3.5 h-3.5 text-sky-400" />
                    <span>Recent Synchronization Audit Trail</span>
                  </div>
                  <div className="space-y-1.5 text-[11px] font-mono">
                    {account.syncLogs.map((log) => (
                      <div
                        key={log.id}
                        className={`flex items-center justify-between py-1.5 px-2.5 rounded-lg ${
                          isDark ? 'bg-[#0B0F19]' : 'bg-white border border-slate-100'
                        }`}
                      >
                        <div className="flex items-center space-x-2">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${
                              log.status === 'SUCCESS'
                                ? 'bg-emerald-500/15 text-emerald-400'
                                : log.status === 'FAILED'
                                ? 'bg-rose-500/15 text-rose-400'
                                : 'bg-sky-500/15 text-sky-400'
                            }`}
                          >
                            {log.status}
                          </span>
                          <span className="text-slate-400">{log.type}</span>
                        </div>
                        <div className="flex items-center space-x-3 text-slate-400">
                          <span>
                            {log.fillsSynced} fills • {log.ordersSynced} orders
                          </span>
                          <span>{log.startedAt ? formatDateTime(log.startedAt) : ''}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            /* DISCONNECTED: CONNECT ACCOUNT FORM */
            <form onSubmit={handleConnect} className="space-y-4">
              {/* Environment Toggle */}
              <div>
                <label className="block text-xs font-bold mb-1.5">Delta Exchange Environment</label>
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => setEnvironment('production')}
                    className={`p-3 rounded-xl border text-left transition cursor-pointer ${
                      environment === 'production'
                        ? 'border-sky-500 bg-sky-500/10 text-sky-400'
                        : isDark
                        ? 'border-[#1E2638] bg-[#111726] text-slate-400'
                        : 'border-slate-200 bg-slate-50 text-slate-600'
                    }`}
                  >
                    <div className="text-xs font-bold">India Production</div>
                    <div className="text-[10px] opacity-75 font-mono">api.india.delta.exchange</div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setEnvironment('testnet')}
                    className={`p-3 rounded-xl border text-left transition cursor-pointer ${
                      environment === 'testnet'
                        ? 'border-sky-500 bg-sky-500/10 text-sky-400'
                        : isDark
                        ? 'border-[#1E2638] bg-[#111726] text-slate-400'
                        : 'border-slate-200 bg-slate-50 text-slate-600'
                    }`}
                  >
                    <div className="text-xs font-bold">India Testnet</div>
                    <div className="text-[10px] opacity-75 font-mono">cdn-ind.testnet.deltaex.org</div>
                  </button>
                </div>
              </div>

              {/* API Key */}
              <div>
                <label className="block text-xs font-bold mb-1.5">API Key</label>
                <input
                  type="text"
                  autoComplete="off"
                  placeholder="Enter your Delta Exchange API Key"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  className={`w-full px-3.5 py-2.5 rounded-xl border text-xs font-mono focus:outline-none focus:border-sky-500 ${
                    isDark
                      ? 'bg-[#111726] border-[#1E2638] text-white placeholder:text-slate-500'
                      : 'bg-white border-slate-200 text-slate-900 placeholder:text-slate-400'
                  }`}
                />
              </div>

              {/* API Secret */}
              <div>
                <label className="block text-xs font-bold mb-1.5 flex items-center justify-between">
                  <span>API Secret</span>
                  <span className="text-[10px] font-normal text-slate-400 flex items-center space-x-1">
                    <Lock className="w-3 h-3 text-emerald-400" />
                    <span>Encrypted server-side</span>
                  </span>
                </label>
                <div className="relative">
                  <input
                    type={showSecret ? 'text' : 'password'}
                    autoComplete="new-password"
                    placeholder="Enter your Delta Exchange API Secret"
                    value={apiSecret}
                    onChange={(e) => setApiSecret(e.target.value)}
                    className={`w-full px-3.5 py-2.5 pr-10 rounded-xl border text-xs font-mono focus:outline-none focus:border-sky-500 ${
                      isDark
                        ? 'bg-[#111726] border-[#1E2638] text-white placeholder:text-slate-500'
                        : 'bg-white border-slate-200 text-slate-900 placeholder:text-slate-400'
                    }`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowSecret(!showSecret)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 cursor-pointer"
                  >
                    {showSecret ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              {/* Connect & Demo Buttons */}
              <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2">
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 py-2.5 px-5 rounded-xl bg-gradient-to-r from-[#FF7A00] to-[#00C853] hover:opacity-95 text-white text-xs font-extrabold flex items-center justify-center space-x-2 shadow-lg disabled:opacity-50 cursor-pointer"
                >
                  <Link2 className="w-4 h-4" />
                  <span>{submitting ? 'Authenticating & Importing...' : 'Connect Account & Auto-Sync'}</span>
                </button>

                <button
                  type="button"
                  onClick={handleSeedDemoTrades}
                  disabled={syncing || submitting}
                  className={`py-2.5 px-4 rounded-xl border text-xs font-bold flex items-center justify-center space-x-1.5 cursor-pointer transition ${
                    isDark
                      ? 'bg-[#111726] border-[#1E2638] text-slate-300 hover:text-white hover:border-sky-500/40'
                      : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                  }`}
                  title="Import verified sample Delta trades (BTC, XAUUSD, ETH) to test TradeZella analytics"
                >
                  <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                  <span>Load Verification Trades</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
