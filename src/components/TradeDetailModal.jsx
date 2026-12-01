import React, { useState, useEffect } from 'react';
import {
  X,
  TrendingUp,
  TrendingDown,
  ShieldCheck,
  Clock,
  Layers,
  Tag,
  FileText,
  ExternalLink,
  CheckCircle2,
  Save,
  Lock,
  AlertCircle,
  Zap,
  Image as ImageIcon,
  Award
} from 'lucide-react';
import { CryptoIcon } from '../utils/cryptoIcons';
import { ExchangeLogo } from './TradeModal';
import {
  formatCurrency,
  formatPrice,
  formatDateTime,
  formatPercent,
  calculateTradePnL
} from '../utils/formatters';
import { brokerService } from '../services/brokerService';

const EMOTION_OPTIONS = ['Disciplined', 'Calm', 'Confident', 'FOMO', 'Revenge', 'Anxious', 'Hesitant'];
const MISTAKE_OPTIONS = ['None', 'Early Exit', 'Late Entry', 'Moved SL', 'Oversized', 'Chased Price', 'No Confirmation'];
const SESSION_OPTIONS = ['Asia', 'London', 'New York'];

export function TradeDetailModal({
  isOpen,
  onClose,
  trade,
  currency = 'INR',
  darkMode = true,
  onUpdateTrade,
  onEditManualTrade,
}) {
  const isDark = Boolean(darkMode);

  // Editable journal-specific fields
  const [strategy, setStrategy] = useState('');
  const [session, setSession] = useState('New York');
  const [notes, setNotes] = useState('');
  const [chartUrl, setChartUrl] = useState('');
  const [emotions, setEmotions] = useState('');
  const [mistakes, setMistakes] = useState('None');
  const [tagsText, setTagsText] = useState('');
  const [h1Bias, setH1Bias] = useState(false);
  const [m15Structure, setM15Structure] = useState(false);
  const [m5EntryPoi, setM5EntryPoi] = useState(false);
  const [m1BosChoch, setM1BosChoch] = useState(false);

  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState('');

  useEffect(() => {
    if (trade) {
      setStrategy(trade.strategy || 'SMC Order Block');
      setSession(trade.session || 'New York');
      setNotes(trade.notes || '');
      setChartUrl(trade.chartUrl || '');
      setEmotions(trade.confluences?.emotions || trade.emotions || '');
      setMistakes(trade.confluences?.mistakes || trade.mistakes || 'None');
      setTagsText(
        Array.isArray(trade.confluences?.tags)
          ? trade.confluences.tags.join(', ')
          : trade.tags || ''
      );
      setH1Bias(Boolean(trade.h1Bias ?? trade.confluences?.h1_bias));
      setM15Structure(Boolean(trade.m15Structure ?? trade.confluences?.m15_structure));
      setM5EntryPoi(Boolean(trade.m5EntryPoi ?? trade.confluences?.m5_entry_poi));
      setM1BosChoch(Boolean(trade.m1BosChoch ?? trade.confluences?.m1_bos_choch));
      setSavedNotice('');
    }
  }, [trade, isOpen]);

  if (!isOpen || !trade) return null;

  const isLong = (trade.direction || 'LONG').toUpperCase() === 'LONG';
  const isAutomated = Boolean(trade.isAutomated || trade.source === 'DELTA_EXCHANGE');
  const pnlMetrics = calculateTradePnL(trade);
  const netPnL = pnlMetrics.netPnL || 0;
  const grossPnL = pnlMetrics.grossPnL || 0;
  const tradingFees = pnlMetrics.tradingFees || 0;
  const fundingFees = pnlMetrics.fundingFees || 0;
  const totalFees = tradingFees + fundingFees;
  const executions = Array.isArray(trade.executions) ? trade.executions : [];
  const hasBrokerSLTP = Boolean(trade.slOrderId || trade.tpOrderId);

  const rMultipleVal = (() => {
    if (trade.rMultiple !== undefined && trade.rMultiple !== null) {
      return Number(trade.rMultiple);
    }
    const sl = Number(trade.stopLoss);
    const entry = Number(trade.entryPrice);
    const qty = Number(trade.quantity);
    if (sl > 0 && entry > 0 && sl !== entry && qty > 0 && trade.status === 'CLOSED') {
      const rate = Number(trade.usdtRate) || 85;
      const riskINR = Math.abs(entry - sl) * qty * (entry > 100 && qty < 1000 ? rate : 1);
      if (riskINR > 0) return netPnL / riskINR;
    }
    return null;
  })();

  const handleSaveJournalFields = async () => {
    setSaving(true);
    setSavedNotice('');
    const parsedTags = tagsText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    const updatedTrade = {
      ...trade,
      strategy,
      session,
      notes,
      chartUrl,
      emotions,
      mistakes,
      h1Bias,
      m15Structure,
      m5EntryPoi,
      m1BosChoch,
      confluences: {
        ...(trade.confluences || {}),
        h1_bias: h1Bias,
        m15_structure: m15Structure,
        m5_entry_poi: m5EntryPoi,
        m1_bos_choch: m1BosChoch,
        emotions,
        mistakes,
        tags: parsedTags,
      },
    };

    try {
      if (isAutomated && trade.id) {
        try {
          await brokerService.updateDeltaTrade(trade.id, {
            strategy,
            session,
            notes,
            chartUrl,
            h1Bias,
            m15Structure,
            m5EntryPoi,
            m1BosChoch,
            emotions,
            mistakes,
            tags: parsedTags,
          });
        } catch (backendErr) {
          console.warn('Backend PATCH skipped or offline; saved locally:', backendErr);
        }
      }
      if (onUpdateTrade) {
        onUpdateTrade(updatedTrade);
      }
      setSavedNotice('Journal notes & setup details saved!');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className={`fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 backdrop-blur-md overflow-y-auto font-sans ${
        isDark ? 'bg-black/80' : 'bg-slate-900/50'
      }`}
    >
      <div
        className={`w-full max-w-4xl rounded-2xl border shadow-2xl overflow-hidden my-6 ${
          isDark
            ? 'bg-[#0B0F17] border-[#1E2638] text-slate-100'
            : 'bg-white border-slate-200 text-slate-900'
        }`}
      >
        {/* Header Bar */}
        <div
          className={`px-6 py-4 border-b flex flex-wrap items-center justify-between gap-3 ${
            isDark ? 'border-[#1E2638] bg-[#0E1320]' : 'border-slate-200 bg-slate-50'
          }`}
        >
          <div className="flex items-center space-x-3">
            <CryptoIcon symbol={trade.symbol} className="w-8 h-8" />
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold font-mono tracking-tight">
                  {trade.symbol || 'UNKNOWN'}
                </h2>
                <span
                  className={`px-2 py-0.5 rounded-md text-[10px] font-mono font-extrabold uppercase border ${
                    isLong
                      ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                      : 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                  }`}
                >
                  {isLong ? 'LONG' : 'SHORT'}
                </span>
                {trade.leverage && (
                  <span className="px-2 py-0.5 rounded-md text-[10px] font-mono font-bold bg-sky-500/15 text-sky-400 border border-sky-500/30">
                    {trade.leverage}x
                  </span>
                )}
                {isAutomated && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-400 border border-amber-500/30 inline-flex items-center space-x-1">
                    <Lock className="w-2.5 h-2.5" />
                    <span>Delta Auto-Synced</span>
                  </span>
                )}
                {trade.exitReason && (
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${
                      trade.exitReason === 'TAKE_PROFIT'
                        ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                        : trade.exitReason === 'STOP_LOSS'
                        ? 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                        : 'bg-slate-700/40 text-slate-300 border-slate-600'
                    }`}
                  >
                    Exit: {trade.exitReason.replace('_', ' ')}
                  </span>
                )}
              </div>
              <div className="flex items-center space-x-2 text-[11px] text-slate-400 mt-0.5 font-mono">
                <ExchangeLogo exchange={trade.exchange || 'Delta Exchange'} className="w-3.5 h-3.5" />
                <span>{trade.exchange || 'Delta Exchange'}</span>
                <span>•</span>
                <span>Entry: {formatDateTime(trade.entryDate)} IST</span>
                {trade.exitDate && (
                  <>
                    <span>→</span>
                    <span>Exit: {formatDateTime(trade.exitDate)} IST</span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            {!isAutomated && onEditManualTrade && (
              <button
                onClick={() => {
                  onClose();
                  onEditManualTrade(trade);
                }}
                className="px-3 py-1.5 rounded-xl border border-sky-500/30 bg-sky-500/10 text-sky-400 text-xs font-bold hover:bg-sky-500/20 cursor-pointer"
              >
                Edit Execution
              </button>
            )}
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
        </div>

        {/* Scrollable Content */}
        <div className="p-6 space-y-6 max-h-[80vh] overflow-y-auto custom-scrollbar">
          {/* Top KPI Financial Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div
              className={`p-3.5 rounded-xl border ${
                trade.status === 'OPEN'
                  ? isDark
                    ? 'bg-[#111726] border-sky-500/30'
                    : 'bg-sky-50 border-sky-200'
                  : netPnL >= 0
                  ? 'bg-emerald-500/10 border-emerald-500/30'
                  : 'bg-rose-500/10 border-rose-500/30'
              }`}
            >
              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                Net P&L
              </span>
              <span
                className={`text-base font-extrabold font-mono mt-1 block ${
                  trade.status === 'OPEN'
                    ? 'text-sky-400'
                    : netPnL >= 0
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                }`}
              >
                {trade.status === 'CLOSED'
                  ? `${netPnL >= 0 ? '+' : ''}${formatCurrency(netPnL, currency)}`
                  : 'OPEN'}
              </span>
              <span className="text-[10px] font-mono text-slate-400">
                {trade.status === 'CLOSED' ? formatPercent(pnlMetrics.pnlPercent) : 'Active Position'}
              </span>
            </div>

            <div
              className={`p-3.5 rounded-xl border ${
                isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
              }`}
            >
              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                Gross P&L
              </span>
              <span className="text-sm font-extrabold font-mono mt-1 block">
                {trade.status === 'CLOSED'
                  ? `${grossPnL >= 0 ? '+' : ''}${formatCurrency(grossPnL, currency)}`
                  : '--'}
              </span>
              <span className="text-[10px] text-slate-400">Before Fees</span>
            </div>

            <div
              className={`p-3.5 rounded-xl border ${
                isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
              }`}
            >
              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                Total Fees
              </span>
              <span className="text-sm font-extrabold font-mono text-amber-400 mt-1 block">
                -{formatCurrency(totalFees, currency)}
              </span>
              <span className="text-[10px] font-mono text-slate-400">
                Comm: {formatCurrency(tradingFees, currency)} • Fund: {formatCurrency(fundingFees, currency)}
              </span>
            </div>

            <div
              className={`p-3.5 rounded-xl border ${
                isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
              }`}
            >
              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                Position Size
              </span>
              <span className="text-sm font-extrabold font-mono mt-1 block">
                {trade.quantity}
              </span>
              <span className="text-[10px] font-mono text-sky-400">
                {trade.orderLots || trade.lots || '--'} Lots ({trade.leverage || 1}x)
              </span>
            </div>

            <div
              className={`p-3.5 rounded-xl border ${
                isDark ? 'bg-[#111726] border-[#1E2638]' : 'bg-slate-50 border-slate-200'
              }`}
            >
              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                R-Multiple
              </span>
              <span
                className={`text-sm font-extrabold font-mono mt-1 block ${
                  rMultipleVal !== null
                    ? rMultipleVal >= 0
                      ? 'text-emerald-400'
                      : 'text-rose-400'
                    : 'text-slate-400'
                }`}
              >
                {rMultipleVal !== null ? `${rMultipleVal >= 0 ? '+' : ''}${rMultipleVal.toFixed(2)}R` : '--'}
              </span>
              <span className="text-[10px] text-slate-400">Risk / Reward</span>
            </div>
          </div>

          {/* Execution Prices & Broker Stop Loss / Take Profit Card */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div
              className={`p-4 rounded-xl border space-y-3 ${
                isDark ? 'bg-[#111726]/70 border-[#1E2638]' : 'bg-slate-50 border-slate-200'
              }`}
            >
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-400">
                Execution Pricing & Margin
              </h3>
              <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                <div>
                  <span className="text-slate-400 block text-[10px]">Avg Entry Price</span>
                  <span className="font-bold text-sm">{formatPrice(trade.entryPrice, trade.symbol)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Avg Exit Price</span>
                  <span className="font-bold text-sm">
                    {trade.exitPrice ? formatPrice(trade.exitPrice, trade.symbol) : 'Active'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Margin Used</span>
                  <span className="font-bold">{formatCurrency(trade.marginUsed || 0, currency)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Trading Session</span>
                  <span className="font-bold text-sky-400">{trade.session || 'New York'}</span>
                </div>
              </div>
            </div>

            {/* Broker SL / TP Tracking */}
            <div
              className={`p-4 rounded-xl border space-y-3 ${
                isDark ? 'bg-[#111726]/70 border-[#1E2638]' : 'bg-slate-50 border-slate-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-400">
                  Stop Loss & Take Profit
                </h3>
                <span
                  className={`text-[9px] px-2 py-0.5 rounded-full font-mono font-bold ${
                    hasBrokerSLTP
                      ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                      : 'bg-slate-700/40 text-slate-400'
                  }`}
                >
                  {hasBrokerSLTP ? 'Broker Order Configured' : 'Manual / Unset'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20">
                  <span className="text-[10px] text-rose-400 block font-bold">Stop Loss (SL)</span>
                  <span className="text-sm font-extrabold text-rose-400">
                    {trade.stopLoss ? formatPrice(trade.stopLoss, trade.symbol) : 'Not Set'}
                  </span>
                  {trade.slOrderId && (
                    <span className="text-[9px] text-slate-400 block truncate mt-0.5">
                      Order: {trade.slOrderId}
                    </span>
                  )}
                </div>

                <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20">
                  <span className="text-[10px] text-emerald-400 block font-bold">Take Profit (TP)</span>
                  <span className="text-sm font-extrabold text-emerald-400">
                    {trade.targetPrice || trade.takeProfit
                      ? formatPrice(trade.targetPrice || trade.takeProfit, trade.symbol)
                      : 'Not Set'}
                  </span>
                  {trade.tpOrderId && (
                    <span className="text-[9px] text-slate-400 block truncate mt-0.5">
                      Order: {trade.tpOrderId}
                    </span>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Execution History / Grouped Fills Table */}
          <div
            className={`rounded-xl border p-4 space-y-3 ${
              isDark ? 'bg-[#111726]/50 border-[#1E2638]' : 'bg-slate-50 border-slate-200'
            }`}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-400 flex items-center space-x-2">
                <Layers className="w-3.5 h-3.5 text-sky-400" />
                <span>Grouped Execution History ({executions.length} Fills)</span>
              </h3>
              <span className="text-[10px] font-mono text-slate-400">
                Weighted Avg Entry & Exit
              </span>
            </div>

            {executions.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[11px] font-mono border-collapse">
                  <thead>
                    <tr
                      className={`border-b text-[10px] uppercase ${
                        isDark ? 'border-[#1E2638] text-slate-500' : 'border-slate-200 text-slate-400'
                      }`}
                    >
                      <th className="py-2 px-2">Time (IST)</th>
                      <th className="py-2 px-2">Side</th>
                      <th className="py-2 px-2">Role</th>
                      <th className="py-2 px-2">Price</th>
                      <th className="py-2 px-2">Lots</th>
                      <th className="py-2 px-2">Fee</th>
                      <th className="py-2 px-2">Fill ID</th>
                    </tr>
                  </thead>
                  <tbody className={`divide-y ${isDark ? 'divide-[#1E2638]/50' : 'divide-slate-200'}`}>
                    {executions.map((ex, idx) => (
                      <tr key={ex.fill_id || idx}>
                        <td className="py-2 px-2 text-slate-400">{formatDateTime(ex.time)}</td>
                        <td className="py-2 px-2">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[9px] font-bold uppercase ${
                              ex.side === 'buy'
                                ? 'bg-emerald-500/15 text-emerald-400'
                                : 'bg-rose-500/15 text-rose-400'
                            }`}
                          >
                            {ex.side}
                          </span>
                        </td>
                        <td className="py-2 px-2 uppercase text-slate-400">{ex.role || 'taker'}</td>
                        <td className="py-2 px-2 font-bold">{formatPrice(ex.price, trade.symbol)}</td>
                        <td className="py-2 px-2">{ex.size}</td>
                        <td className="py-2 px-2 text-amber-400">${Number(ex.fee || 0).toFixed(4)}</td>
                        <td className="py-2 px-2 text-slate-500">{ex.fill_id || '--'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-500 py-2">
                Single consolidated execution recorded ({formatPrice(trade.entryPrice, trade.symbol)}).
              </p>
            )}
          </div>

          {/* Editable Journal Review & Annotations */}
          <div
            className={`rounded-xl border p-5 space-y-4 ${
              isDark ? 'bg-[#111726]/80 border-[#1E2638]' : 'bg-white border-slate-200'
            }`}
          >
            <div className="flex items-center justify-between border-b border-[#1E2638]/60 pb-2.5">
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-sky-400 flex items-center space-x-2">
                <FileText className="w-4 h-4" />
                <span>Journal Review, Confluences & Psychology (Editable)</span>
              </h3>
              {savedNotice && (
                <span className="text-xs text-emerald-400 font-bold flex items-center space-x-1">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{savedNotice}</span>
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Strategy / Setup
                </label>
                <input
                  type="text"
                  value={strategy}
                  onChange={(e) => setStrategy(e.target.value)}
                  className={`w-full px-3 py-2 rounded-xl border text-xs font-semibold focus:outline-none focus:border-sky-500 ${
                    isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                  }`}
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Trading Session
                </label>
                <select
                  value={session}
                  onChange={(e) => setSession(e.target.value)}
                  className={`w-full px-3 py-2 rounded-xl border text-xs font-semibold focus:outline-none focus:border-sky-500 ${
                    isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  {SESSION_OPTIONS.map((s) => (
                    <option key={s} value={s}>
                      {s} Session
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Tags (comma separated)
                </label>
                <input
                  type="text"
                  placeholder="A+, Sweep, NY Open"
                  value={tagsText}
                  onChange={(e) => setTagsText(e.target.value)}
                  className={`w-full px-3 py-2 rounded-xl border text-xs font-semibold focus:outline-none focus:border-sky-500 ${
                    isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                  }`}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Trader Emotion
                </label>
                <select
                  value={emotions}
                  onChange={(e) => setEmotions(e.target.value)}
                  className={`w-full px-3 py-2 rounded-xl border text-xs font-semibold focus:outline-none focus:border-sky-500 ${
                    isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <option value="">Select emotion...</option>
                  {EMOTION_OPTIONS.map((em) => (
                    <option key={em} value={em}>
                      {em}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Execution Mistake
                </label>
                <select
                  value={mistakes}
                  onChange={(e) => setMistakes(e.target.value)}
                  className={`w-full px-3 py-2 rounded-xl border text-xs font-semibold focus:outline-none focus:border-sky-500 ${
                    isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  {MISTAKE_OPTIONS.map((mk) => (
                    <option key={mk} value={mk}>
                      {mk}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* SMC Confluences Toggle Row */}
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5">
                Setup Confluences Verified
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {[
                  { label: 'London / NY Sweep', val: h1Bias, set: setH1Bias },
                  { label: 'NY Impulse Shift', val: m15Structure, set: setM15Structure },
                  { label: '50-61.8% Fib / POI', val: m5EntryPoi, set: setM5EntryPoi },
                  { label: 'Rejection Candle', val: m1BosChoch, set: setM1BosChoch },
                ].map((c) => (
                  <button
                    key={c.label}
                    type="button"
                    onClick={() => c.set(!c.val)}
                    className={`px-3 py-2 rounded-xl border text-[11px] font-bold flex items-center space-x-2 transition cursor-pointer ${
                      c.val
                        ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-400'
                        : isDark
                        ? 'bg-[#0B0F19] border-[#1E2638] text-slate-400'
                        : 'bg-slate-50 border-slate-200 text-slate-500'
                    }`}
                  >
                    <CheckCircle2 className={`w-3.5 h-3.5 shrink-0 ${c.val ? 'text-emerald-400' : 'opacity-40'}`} />
                    <span className="truncate">{c.label}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Chart Screenshot & Trade Notes */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Chart Screenshot / TradingView URL
                </label>
                <div className="flex space-x-2">
                  <input
                    type="text"
                    placeholder="https://www.tradingview.com/x/..."
                    value={chartUrl}
                    onChange={(e) => setChartUrl(e.target.value)}
                    className={`flex-1 px-3 py-2 rounded-xl border text-xs focus:outline-none focus:border-sky-500 ${
                      isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                    }`}
                  />
                  {chartUrl && (
                    <a
                      href={chartUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="px-3 py-2 rounded-xl border border-sky-500/30 bg-sky-500/10 text-sky-400 text-xs font-bold flex items-center"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1">
                  Trade Notes & Lessons Learned
                </label>
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Write post-trade execution notes, liquidity observations, or improvements..."
                  className={`w-full px-3 py-2 rounded-xl border text-xs focus:outline-none focus:border-sky-500 ${
                    isDark ? 'bg-[#0B0F19] border-[#1E2638] text-white' : 'bg-slate-50 border-slate-200'
                  }`}
                />
              </div>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={handleSaveJournalFields}
                disabled={saving}
                className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-sky-600 hover:from-sky-600 hover:to-sky-700 text-white text-xs font-extrabold flex items-center space-x-2 shadow-md shadow-sky-500/20 disabled:opacity-50 cursor-pointer"
              >
                <Save className="w-3.5 h-3.5" />
                <span>{saving ? 'Saving Review...' : 'Save Journal Notes & Confluences'}</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
