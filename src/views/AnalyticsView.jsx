import React, { useState, useMemo } from 'react';
import { 
  BarChart3, 
  PieChart as PieIcon, 
  Trophy, 
  Flame, 
  Award,
  Zap,
  CheckCircle2,
  TrendingUp,
  Activity,
  Calendar,
  Layers,
  ArrowUpRight,
  ArrowDownRight,
  ShieldCheck
} from 'lucide-react';
import { 
  ResponsiveContainer, 
  BarChart, 
  Bar, 
  AreaChart,
  Area,
  XAxis, 
  YAxis, 
  Tooltip, 
  PieChart, 
  Pie, 
  Cell, 
  CartesianGrid 
} from 'recharts';
import { formatCurrency, formatDate, getDateKeyIST, calculateTradePnL } from '../utils/formatters';

const PIE_COLORS = ['#10B981', '#EF4444', '#475569'];

export function AnalyticsView({ trades = [], currency = 'INR' }) {
  const [activeTab, setActiveTab] = useState('overview');

  const analytics = useMemo(() => {
    const closed = trades.filter(t => t.status === 'CLOSED');

    let winCount = 0;
    let lossCount = 0;
    let breakevenCount = 0;
    let totalWinAmount = 0;
    let totalLossAmount = 0;

    let bestTrade = null;
    let worstTrade = null;

    const strategyStats = {};
    const monthlyStats = {};
    const pairStats = {};
    const sessionStats = {
      Asia: { name: 'Asia', count: 0, wins: 0, pnl: 0 },
      London: { name: 'London', count: 0, wins: 0, pnl: 0 },
      'New York': { name: 'New York', count: 0, wins: 0, pnl: 0 },
    };
    const directionStats = {
      LONG: { name: 'Long', count: 0, wins: 0, pnl: 0 },
      SHORT: { name: 'Short', count: 0, wins: 0, pnl: 0 },
    };
    const dailyMap = {};

    const confluenceStats = {
      4: { count: 0, wins: 0, pnl: 0 },
      3: { count: 0, wins: 0, pnl: 0 },
      2: { count: 0, wins: 0, pnl: 0 },
      1: { count: 0, wins: 0, pnl: 0 },
      0: { count: 0, wins: 0, pnl: 0 }
    };

    const sortedClosed = [...closed].sort((a, b) => new Date(a.exitDate || a.entryDate || 0) - new Date(b.exitDate || b.entryDate || 0));

    sortedClosed.forEach(t => {
      const { pnlAmount, tradingFees = 0, fundingFees = 0 } = calculateTradePnL(t);
      const totalFees = tradingFees + fundingFees;
      
      if (pnlAmount > 0) {
        if (!bestTrade || pnlAmount > calculateTradePnL(bestTrade).pnlAmount) {
          bestTrade = t;
        }
      } else if (pnlAmount < 0) {
        if (!worstTrade || pnlAmount < calculateTradePnL(worstTrade).pnlAmount) {
          worstTrade = t;
        }
      }

      if (pnlAmount > 0) {
        winCount += 1;
        totalWinAmount += pnlAmount;
      } else if (pnlAmount < 0) {
        lossCount += 1;
        totalLossAmount += Math.abs(pnlAmount);
      } else {
        breakevenCount += 1;
      }

      // Direction stats
      const dir = (t.direction || 'LONG').toUpperCase() === 'SHORT' ? 'SHORT' : 'LONG';
      directionStats[dir].count += 1;
      directionStats[dir].pnl += pnlAmount;
      if (pnlAmount > 0) directionStats[dir].wins += 1;

      // Pair stats
      const sym = t.symbol || 'UNKNOWN';
      if (!pairStats[sym]) pairStats[sym] = { symbol: sym, count: 0, wins: 0, pnl: 0, fees: 0 };
      pairStats[sym].count += 1;
      pairStats[sym].pnl += pnlAmount;
      pairStats[sym].fees += totalFees;
      if (pnlAmount > 0) pairStats[sym].wins += 1;

      // Session stats
      const sess = sessionStats[t.session] ? t.session : 'New York';
      sessionStats[sess].count += 1;
      sessionStats[sess].pnl += pnlAmount;
      if (pnlAmount > 0) sessionStats[sess].wins += 1;

      // Daily Aggregation in IST
      const dKey = getDateKeyIST(t.exitDate || t.entryDate);
      if (dKey) {
        if (!dailyMap[dKey]) dailyMap[dKey] = { date: dKey, pnl: 0, fees: 0, trades: 0 };
        dailyMap[dKey].pnl += pnlAmount;
        dailyMap[dKey].fees += totalFees;
        dailyMap[dKey].trades += 1;
      }

      const confScore = [t.h1Bias, t.m15Structure, t.m5EntryPoi, t.m1BosChoch].filter(Boolean).length;
      if (confluenceStats[confScore]) {
        confluenceStats[confScore].count += 1;
        confluenceStats[confScore].pnl += pnlAmount;
        if (pnlAmount >= 0) confluenceStats[confScore].wins += 1;
      }

      const strat = t.strategy || 'General Model';
      if (!strategyStats[strat]) {
        strategyStats[strat] = { count: 0, wins: 0, losses: 0, pnl: 0, winAmt: 0, lossAmt: 0 };
      }
      strategyStats[strat].count += 1;
      strategyStats[strat].pnl += pnlAmount;
      if (pnlAmount > 0) {
        strategyStats[strat].wins += 1;
        strategyStats[strat].winAmt += pnlAmount;
      } else if (pnlAmount < 0) {
        strategyStats[strat].losses += 1;
        strategyStats[strat].lossAmt += Math.abs(pnlAmount);
      }

      if (t.exitDate && typeof t.exitDate === 'string') {
        const monthKey = t.exitDate.slice(0, 7);
        if (!monthlyStats[monthKey]) {
          monthlyStats[monthKey] = { pnl: 0, trades: 0, wins: 0 };
        }
        monthlyStats[monthKey].pnl += pnlAmount;
        monthlyStats[monthKey].trades += 1;
        if (pnlAmount > 0) monthlyStats[monthKey].wins += 1;
      }
    });

    const totalClosed = closed.length;
    const avgWin = winCount > 0 ? totalWinAmount / winCount : 0;
    const avgLoss = lossCount > 0 ? totalLossAmount / lossCount : 0;
    const payoffRatio = avgLoss > 0 ? (avgWin / avgLoss) : avgWin > 0 ? avgWin : 0;
    const winRate = totalClosed > 0 ? (winCount / totalClosed) * 100 : 0;
    const expectancy = totalClosed > 0 ? (totalWinAmount - totalLossAmount) / totalClosed : 0;
    const profitFactor = totalLossAmount > 0 ? (totalWinAmount / totalLossAmount) : totalWinAmount > 0 ? totalWinAmount : 0;

    const monthlyChartData = Object.keys(monthlyStats).sort().map(mKey => {
      const [year, month] = mKey.split('-');
      const dateObj = new Date(year, parseInt(month) - 1, 1);
      const monthName = dateObj.toLocaleString('en-US', { month: 'short', year: '2-digit' });
      return {
        month: monthName,
        pnl: monthlyStats[mKey].pnl,
        trades: monthlyStats[mKey].trades,
        winRate: (monthlyStats[mKey].wins / monthlyStats[mKey].trades) * 100
      };
    });

    const strategyList = Object.keys(strategyStats).map(name => {
      const s = strategyStats[name];
      const sWinRate = s.count > 0 ? (s.wins / s.count) * 100 : 0;
      const sPF = s.lossAmt > 0 ? s.winAmt / s.lossAmt : s.winAmt > 0 ? s.winAmt : 0;
      const sExp = s.count > 0 ? s.pnl / s.count : 0;
      return {
        name,
        count: s.count,
        wins: s.wins,
        losses: s.losses,
        winRate: sWinRate,
        netPnL: s.pnl,
        pf: sPF,
        expectancy: sExp
      };
    }).sort((a, b) => b.netPnL - a.netPnL);

    // Daily cumulative P&L, Drawdown & Fees series
    let cumPnl = 0;
    let peak = 0;
    let cumFees = 0;
    const dailySeriesData = Object.keys(dailyMap).sort().map(dk => {
      const item = dailyMap[dk];
      cumPnl += item.pnl;
      cumFees += item.fees;
      if (cumPnl > peak) peak = cumPnl;
      const drawdown = -(peak - cumPnl);
      return {
        date: dk.slice(5),
        dailyPnl: item.pnl,
        cumulativePnl: cumPnl,
        drawdown,
        fees: item.fees,
        cumulativeFees: cumFees,
      };
    });

    const directionComparison = [
      {
        ...directionStats.LONG,
        winRate: directionStats.LONG.count > 0 ? (directionStats.LONG.wins / directionStats.LONG.count) * 100 : 0,
      },
      {
        ...directionStats.SHORT,
        winRate: directionStats.SHORT.count > 0 ? (directionStats.SHORT.wins / directionStats.SHORT.count) * 100 : 0,
      }
    ];

    const pairStatsList = Object.values(pairStats).map(p => ({
      ...p,
      winRate: p.count > 0 ? (p.wins / p.count) * 100 : 0,
    })).sort((a, b) => b.pnl - a.pnl);

    const sessionStatsList = Object.values(sessionStats).map(s => ({
      ...s,
      winRate: s.count > 0 ? (s.wins / s.count) * 100 : 0,
    }));

    return {
      totalClosed,
      winCount,
      lossCount,
      breakevenCount,
      winRate,
      avgWin,
      avgLoss,
      payoffRatio,
      expectancy,
      profitFactor,
      bestTrade,
      worstTrade,
      monthlyChartData,
      dailySeriesData,
      directionComparison,
      pairStatsList,
      sessionStatsList,
      confluenceStats,
      strategyList
    };
  }, [trades]);

  const aPlusWinRate = analytics.confluenceStats[4].count > 0 
    ? (analytics.confluenceStats[4].wins / analytics.confluenceStats[4].count) * 100 
    : 0;

  const bWinRate = analytics.confluenceStats[3].count > 0 
    ? (analytics.confluenceStats[3].wins / analytics.confluenceStats[3].count) * 100 
    : 0;

  const lowCount = analytics.confluenceStats[0].count + analytics.confluenceStats[1].count + analytics.confluenceStats[2].count;
  const lowWins = analytics.confluenceStats[0].wins + analytics.confluenceStats[1].wins + analytics.confluenceStats[2].wins;
  const lowPnl = analytics.confluenceStats[0].pnl + analytics.confluenceStats[1].pnl + analytics.confluenceStats[2].pnl;
  const lowWinRate = lowCount > 0 ? (lowWins / lowCount) * 100 : 0;

  return (
    <div className="space-y-6 pb-12 font-sans">
      
      {/* Top Header & Sub-Tab Navigation Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-5 rounded-2xl glass-box">
        <div>
          <h2 className="text-xl font-extrabold text-[#38BDF8] font-jakarta tracking-tight">
            Performance Analytics & Edge Matrix
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Deep quantitative metrics, confluence win rates, and trade expectancy breakdown.
          </p>
        </div>

        {/* Sub-Tabs */}
        <div className="p-1 bg-[#0B0F19] rounded-xl border border-[#1E2638] flex space-x-1">
          <button
            onClick={() => setActiveTab('overview')}
            className={`px-3.5 py-1.5 text-xs font-extrabold rounded-lg transition font-jakarta ${
              activeTab === 'overview'
                ? 'bg-[#38BDF8] text-white shadow-md shadow-sky-500/20'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Overview & Edge
          </button>

          <button
            onClick={() => setActiveTab('monthly')}
            className={`px-3.5 py-1.5 text-xs font-extrabold rounded-lg transition font-jakarta ${
              activeTab === 'monthly'
                ? 'bg-[#38BDF8] text-white shadow-md shadow-sky-500/20'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Monthly Performance
          </button>

          <button
            onClick={() => setActiveTab('breakdown')}
            className={`px-3.5 py-1.5 text-xs font-extrabold rounded-lg transition font-jakarta ${
              activeTab === 'breakdown'
                ? 'bg-[#38BDF8] text-white shadow-md shadow-sky-500/20'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Pairs, Sessions & Drawdown
          </button>

          <button
            onClick={() => setActiveTab('strategies')}
            className={`px-3.5 py-1.5 text-xs font-extrabold rounded-lg transition font-jakarta ${
              activeTab === 'strategies'
                ? 'bg-[#38BDF8] text-white shadow-md shadow-sky-500/20'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Strategies Matrix
          </button>
        </div>
      </div>

      {/* Spotlight Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        
        <div className="p-5 rounded-2xl glass-box space-y-1">
          <span className="text-xs font-bold text-slate-400 block uppercase tracking-wider">
            Overall Win Rate %
          </span>
          <h3 className="text-lg font-bold text-white font-mono">
            {analytics.winRate.toFixed(1)}%
          </h3>
          <span className="text-[11px] text-slate-400 block pt-1">
            {analytics.winCount} Wins / {analytics.lossCount} Losses
          </span>
        </div>

        <div className="p-5 rounded-2xl glass-box space-y-1">
          <span className="text-xs font-bold text-slate-400 block uppercase tracking-wider">
            Avg Win / Avg Loss
          </span>
          <h3 className="text-lg font-bold text-[#38BDF8] font-mono">
            {analytics.payoffRatio.toFixed(2)}:1
          </h3>
          <span className="text-[11px] text-slate-400 block pt-1">
            Avg Win: {formatCurrency(analytics.avgWin, currency)}
          </span>
        </div>

        <div className="p-5 rounded-2xl glass-box space-y-1">
          <span className="text-xs font-bold text-slate-400 block uppercase tracking-wider">
            Trade Expectancy
          </span>
          <h3 className={`text-lg font-bold font-mono ${
            analytics.expectancy >= 0 ? 'text-[#10B981]' : 'text-rose-400'
          }`}>
            {formatCurrency(analytics.expectancy, currency)}
          </h3>
          <span className="text-[11px] text-slate-400 block pt-1">
            Expected profit per trade execution
          </span>
        </div>

        <div className="p-5 rounded-2xl glass-box space-y-1">
          <span className="text-xs font-bold text-slate-400 block uppercase tracking-wider">
            Profit Factor
          </span>
          <h3 className="text-lg font-bold text-white font-mono">
            {analytics.profitFactor.toFixed(2)}
          </h3>
          <span className="text-[11px] text-slate-400 block pt-1">
            Gross Win vs Loss Ratio
          </span>
        </div>

      </div>

      {/* OVERVIEW & EDGE TAB */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          
          {/* ULTRA-PREMIUM SMC EDGE MATRIX */}
          <div className="p-6 rounded-2xl glass-box space-y-5">
            <div className="flex items-center justify-between border-b border-[#1E2638] pb-4">
              <div>
                <h3 className="text-base font-extrabold text-white font-jakarta flex items-center space-x-2">
                  <Zap className="w-4 h-4 text-[#38BDF8] fill-current" />
                  <span>Edge Matrix: Win Rate by Multi-Timeframe Confluences</span>
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Comparative analysis of A+ 4/4 confluences (London/NY Sweep + NY Impulse + 50-61.8% Fib/POI + Rejection Candle) vs lower setups
                </p>
              </div>
              <span className="px-3 py-1 rounded-full bg-[#38BDF8]/10 border border-[#38BDF8]/30 text-[#38BDF8] text-xs font-mono font-bold">
                SMC VERIFIED
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
              
              {/* A+ Setup (4/4) */}
              <div className="p-5 rounded-2xl glass-box-emerald space-y-3 relative overflow-hidden">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#10B981] uppercase tracking-wider font-jakarta">
                    ⭐⭐⭐⭐ A+ SETUP (4/4)
                  </span>
                  <span className="px-2 py-0.5 rounded bg-[#10B981]/20 text-[#10B981] text-[10px] font-bold font-mono">
                    HIGH PROBABILITY
                  </span>
                </div>

                <div className="flex items-baseline justify-between pt-1">
                  <span className="text-xl font-bold font-mono text-[#10B981]">
                    {aPlusWinRate.toFixed(1)}%
                  </span>
                  <span className="text-xs font-mono font-bold text-emerald-300">
                    {formatCurrency(analytics.confluenceStats[4].pnl, currency)}
                  </span>
                </div>

                <div className="w-full h-2 bg-[#0B0F19] rounded-full overflow-hidden">
                  <div style={{ width: `${aPlusWinRate}%` }} className="bg-[#10B981] h-full rounded-full" />
                </div>

                <span className="text-[11px] text-slate-400 block pt-1 border-t border-[#1E2638]">
                  {analytics.confluenceStats[4].wins} Wins out of {analytics.confluenceStats[4].count} trades
                </span>
              </div>

              {/* B Setup (3/4) */}
              <div className="p-5 rounded-2xl glass-box space-y-3 relative overflow-hidden">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#38BDF8] uppercase tracking-wider font-jakarta">
                    ⭐⭐⭐ B SETUP (3/4)
                  </span>
                  <span className="px-2 py-0.5 rounded bg-[#38BDF8]/20 text-[#38BDF8] text-[10px] font-bold font-mono">
                    MODERATE
                  </span>
                </div>

                <div className="flex items-baseline justify-between pt-1">
                  <span className="text-xl font-bold font-mono text-[#38BDF8]">
                    {bWinRate.toFixed(1)}%
                  </span>
                  <span className="text-xs font-mono font-bold text-sky-300">
                    {formatCurrency(analytics.confluenceStats[3].pnl, currency)}
                  </span>
                </div>

                <div className="w-full h-2 bg-[#0B0F19] rounded-full overflow-hidden">
                  <div style={{ width: `${bWinRate}%` }} className="bg-[#38BDF8] h-full rounded-full" />
                </div>

                <span className="text-[11px] text-slate-400 block pt-1 border-t border-[#1E2638]">
                  {analytics.confluenceStats[3].wins} Wins out of {analytics.confluenceStats[3].count} trades
                </span>
              </div>

              {/* Low Confluence (<2/4) */}
              <div className="p-5 rounded-2xl glass-box-rose space-y-3 relative overflow-hidden">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-rose-400 uppercase tracking-wider font-jakarta">
                    STANDARD SETUP (&lt;2/4)
                  </span>
                  <span className="px-2 py-0.5 rounded bg-rose-500/20 text-rose-400 text-[10px] font-bold font-mono">
                    STANDARD RISK
                  </span>
                </div>

                <div className="flex items-baseline justify-between pt-1">
                  <span className="text-xl font-bold font-mono text-rose-400">
                    {lowWinRate.toFixed(1)}%
                  </span>
                  <span className="text-xs font-mono font-bold text-rose-400">
                    {formatCurrency(lowPnl, currency)}
                  </span>
                </div>

                <div className="w-full h-2 bg-[#0B0F19] rounded-full overflow-hidden">
                  <div style={{ width: `${lowWinRate}%` }} className="bg-rose-500 h-full rounded-full" />
                </div>

                <span className="text-[11px] text-slate-400 block pt-1 border-t border-[#1E2638]">
                  {lowWins} Wins out of {lowCount} trades
                </span>
              </div>

            </div>
          </div>

          {/* BEST & WORST EXECUTION SPOTLIGHT CARDS */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            
            {/* Best Trade Spotlight */}
            <div className="p-5 rounded-2xl glass-box-emerald space-y-3">
              <div className="flex items-center justify-between border-b border-[#1E2638] pb-3">
                <div className="flex items-center space-x-2">
                  <Trophy className="w-4 h-4 text-[#10B981]" />
                  <h3 className="text-sm font-bold text-white font-jakarta">Best Execution Record</h3>
                </div>
                <span className="px-2 py-0.5 rounded bg-[#10B981]/10 text-[#10B981] text-[10px] font-bold font-mono">
                  TOP PROFIT
                </span>
              </div>

              {analytics.bestTrade ? (
                <div className="space-y-2 text-xs font-mono">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400 font-sans">Symbol:</span>
                    <span className="font-bold text-white">{analytics.bestTrade.symbol}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400 font-sans">Direction:</span>
                    <span className="text-[#10B981] font-bold">{analytics.bestTrade.direction}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400 font-sans">Realized P&L:</span>
                    <span className="text-lg font-extrabold text-[#10B981]">
                      +{formatCurrency(calculateTradePnL(analytics.bestTrade).pnlAmount, currency)}
                    </span>
                  </div>
                </div>
              ) : (
                <div className="py-4 text-center text-xs text-slate-500">No closed trades recorded yet</div>
              )}
            </div>

            {/* Worst Trade Spotlight */}
            <div className="p-5 rounded-2xl glass-box-rose space-y-3">
              <div className="flex items-center justify-between border-b border-[#1E2638] pb-3">
                <div className="flex items-center space-x-2">
                  <ArrowDownRight className="w-4 h-4 text-rose-400" />
                  <h3 className="text-sm font-bold text-white font-jakarta">Max Loss Record</h3>
                </div>
                <span className="px-2 py-0.5 rounded bg-rose-500/10 text-rose-400 text-[10px] font-bold font-mono">
                  {analytics.worstTrade ? 'MAX DRAWDOWN' : '0 LOSSES'}
                </span>
              </div>

              {analytics.worstTrade ? (
                <div className="space-y-2 text-xs font-mono">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400 font-sans">Symbol:</span>
                    <span className="font-bold text-white">{analytics.worstTrade.symbol}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400 font-sans">Direction:</span>
                    <span className="text-rose-400 font-bold">{analytics.worstTrade.direction}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400 font-sans">Realized P&L:</span>
                    <span className="text-lg font-extrabold text-rose-400">
                      {formatCurrency(calculateTradePnL(analytics.worstTrade).pnlAmount, currency)}
                    </span>
                  </div>
                </div>
              ) : (
                <div className="py-4 text-center text-xs text-slate-400 font-mono">
                  No loss executions recorded (0 Drawdown)
                </div>
              )}
            </div>

          </div>

        </div>
      )}

      {/* MONTHLY PERFORMANCE TAB */}
      {activeTab === 'monthly' && (
        <div className="p-6 rounded-2xl glass-box space-y-4">
          <div className="border-b border-[#1E2638] pb-3">
            <h3 className="text-sm font-bold text-white font-jakarta">
              Monthly P&L Visualizer
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Net realized profit and loss breakdown per calendar month.
            </p>
          </div>

          <div className="h-64 w-full pt-2">
            {analytics.monthlyChartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.monthlyChartData} margin={{ top: 10, right: 30, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#1E2638" opacity={0.6} />
                  <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} padding={{ left: 40, right: 40 }} />
                  <YAxis tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCurrency(v, currency, 'INR', { notation: 'compact' })} />
                  <Tooltip
                    shared={false}
                    isAnimationActive={false}
                    cursor={{ fill: 'transparent' }}
                    wrapperStyle={{ outline: 'none', pointerEvents: 'none', transition: 'transform 75ms ease-out' }}
                    contentStyle={{
                      backgroundColor: '#0B0F19',
                      borderColor: '#1E2638',
                      borderRadius: '12px',
                      color: '#ffffff',
                      fontSize: '11px',
                      boxShadow: '0 10px 25px -5px rgba(0, 0, 0, 0.5)'
                    }}
                    itemStyle={{ color: '#ffffff' }}
                    labelStyle={{ color: '#ffffff', fontWeight: 'bold' }}
                    formatter={(v) => [<span key="pnl" style={{ color: '#ffffff', fontWeight: 'bold' }}>{formatCurrency(v, currency)}</span>, 'Monthly P&L']}
                  />
                  <Bar dataKey="pnl" maxBarSize={36} radius={[6, 6, 0, 0]} isAnimationActive={false}>
                    {analytics.monthlyChartData.map((entry, idx) => (
                      <Cell 
                        key={idx} 
                        fill={entry.pnl >= 0 ? '#10B981' : '#EF4444'} 
                        className="transition-all duration-150 cursor-pointer hover:opacity-85"
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                Monthly performance data will render as trades are closed
              </div>
            )}
          </div>
        </div>
      )}

      {/* PAIRS, SESSIONS, LONG VS SHORT, DRAWNDOWN & FEES BREAKDOWN TAB */}
      {activeTab === 'breakdown' && (
        <div className="space-y-6">
          {/* Cumulative P&L + Drawdown Curves */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-6 rounded-2xl glass-box space-y-4">
              <div className="border-b border-[#1E2638] pb-3">
                <h3 className="text-sm font-bold text-white font-jakarta">Daily Cumulative P&L</h3>
                <p className="text-xs text-slate-400 mt-0.5">Cumulative net profit progression over trading days</p>
              </div>
              <div className="h-56 w-full">
                {analytics.dailySeriesData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={analytics.dailySeriesData} margin={{ top: 10, right: 10, left: -15, bottom: 0 }}>
                      <defs>
                        <linearGradient id="cumPnlGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#10B981" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#10B981" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#1E2638" opacity={0.5} />
                      <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCurrency(v, currency, 'INR', { notation: 'compact' })} />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#0B0F19', borderColor: '#1E2638', borderRadius: '12px', color: '#fff', fontSize: '11px' }}
                        formatter={(v) => [formatCurrency(v, currency), 'Cumulative P&L']}
                      />
                      <Area type="monotone" dataKey="cumulativePnl" stroke="#10B981" strokeWidth={2} fill="url(#cumPnlGrad)" />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-slate-500">No closed trades recorded yet</div>
                )}
              </div>
            </div>

            <div className="p-6 rounded-2xl glass-box space-y-4">
              <div className="border-b border-[#1E2638] pb-3">
                <h3 className="text-sm font-bold text-white font-jakarta">Drawdown Curve & Trading Fees Over Time</h3>
                <p className="text-xs text-slate-400 mt-0.5">Peak-to-trough drawdown across closed days</p>
              </div>
              <div className="h-56 w-full">
                {analytics.dailySeriesData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={analytics.dailySeriesData} margin={{ top: 10, right: 10, left: -15, bottom: 0 }}>
                      <defs>
                        <linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#EF4444" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#EF4444" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#1E2638" opacity={0.5} />
                      <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCurrency(v, currency, 'INR', { notation: 'compact' })} />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#0B0F19', borderColor: '#1E2638', borderRadius: '12px', color: '#fff', fontSize: '11px' }}
                        formatter={(v, name) => [formatCurrency(v, currency), name === 'drawdown' ? 'Drawdown' : 'Daily Fees']}
                      />
                      <Area type="monotone" dataKey="drawdown" stroke="#EF4444" strokeWidth={2} fill="url(#ddGrad)" />
                      <Area type="monotone" dataKey="cumulativeFees" stroke="#F59E0B" strokeWidth={1.5} fillOpacity={0} />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-slate-500">No drawdown history yet</div>
                )}
              </div>
            </div>
          </div>

          {/* Long vs Short + Performance by Trading Session */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-6 rounded-2xl glass-box space-y-4">
              <div className="border-b border-[#1E2638] pb-3">
                <h3 className="text-sm font-bold text-white font-jakarta">Long vs Short Performance</h3>
                <p className="text-xs text-slate-400 mt-0.5">Directional edge comparison across closed positions</p>
              </div>
              <div className="grid grid-cols-2 gap-4">
                {analytics.directionComparison.map((d) => (
                  <div key={d.name} className={`p-4 rounded-xl border ${d.name === 'Long' ? 'bg-emerald-500/5 border-emerald-500/20' : 'bg-rose-500/5 border-rose-500/20'}`}>
                    <span className={`text-xs font-extrabold uppercase ${d.name === 'Long' ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {d.name} Trades
                    </span>
                    <div className={`text-lg font-extrabold font-mono mt-1 ${d.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {d.pnl >= 0 ? '+' : ''}{formatCurrency(d.pnl, currency)}
                    </div>
                    <div className="text-[11px] font-mono text-slate-400 mt-1">
                      {d.count} Trades • {d.winRate.toFixed(1)}% Win Rate
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="p-6 rounded-2xl glass-box space-y-4">
              <div className="border-b border-[#1E2638] pb-3">
                <h3 className="text-sm font-bold text-white font-jakarta">Performance by Trading Session</h3>
                <p className="text-xs text-slate-400 mt-0.5">Asia vs London vs New York session profitability</p>
              </div>
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.sessionStatsList} margin={{ top: 10, right: 10, left: -15, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#1E2638" opacity={0.5} />
                    <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCurrency(v, currency, 'INR', { notation: 'compact' })} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0B0F19', borderColor: '#1E2638', borderRadius: '12px', color: '#fff', fontSize: '11px' }}
                      formatter={(v) => [formatCurrency(v, currency), 'Session P&L']}
                    />
                    <Bar dataKey="pnl" maxBarSize={44} radius={[6, 6, 0, 0]}>
                      {analytics.sessionStatsList.map((entry, idx) => (
                        <Cell key={idx} fill={entry.pnl >= 0 ? '#38BDF8' : '#EF4444'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Performance by Trading Pair Table + Chart */}
          <div className="p-6 rounded-2xl glass-box space-y-4">
            <div className="border-b border-[#1E2638] pb-3">
              <h3 className="text-sm font-bold text-white font-jakarta">Performance by Trading Pair</h3>
              <p className="text-xs text-slate-400 mt-0.5">Net P&L, win rate, and commissions broken down per Delta Exchange contract</p>
            </div>
            {analytics.pairStatsList.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="text-[10px] font-bold text-slate-500 uppercase border-b border-[#1E2638]">
                      <th className="py-2.5 px-3">TRADING PAIR</th>
                      <th className="py-2.5 px-3">TRADES</th>
                      <th className="py-2.5 px-3">WIN RATE</th>
                      <th className="py-2.5 px-3">TOTAL FEES</th>
                      <th className="py-2.5 px-3 text-right">NET P&L</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1E2638]/50">
                    {analytics.pairStatsList.map((p) => (
                      <tr key={p.symbol} className="hover:bg-[#0B0F19]/50 transition">
                        <td className="py-3 px-3 font-bold font-mono text-white">{p.symbol}</td>
                        <td className="py-3 px-3 font-mono text-slate-300">{p.count}</td>
                        <td className="py-3 px-3 font-mono text-sky-400">{p.winRate.toFixed(1)}%</td>
                        <td className="py-3 px-3 font-mono text-amber-400">-{formatCurrency(p.fees, currency)}</td>
                        <td className={`py-3 px-3 text-right font-mono font-bold ${p.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {p.pnl >= 0 ? '+' : ''}{formatCurrency(p.pnl, currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="py-6 text-center text-xs text-slate-500">No pair analytics available yet</div>
            )}
          </div>
        </div>
      )}

      {/* STRATEGIES TAB */}
      {activeTab === 'strategies' && (
        <div className="p-6 rounded-2xl glass-box space-y-4">
          <div className="border-b border-[#1E2638] pb-3">
            <h3 className="text-sm font-bold text-white font-jakarta">
              Strategy Models Matrix
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Performance metrics grouped by SMC, Price Action, and Mechanical strategies.
            </p>
          </div>

          <div className="overflow-x-auto">
            {analytics.strategyList.length > 0 ? (
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="text-[10px] font-bold text-slate-500 uppercase border-b border-[#1E2638]">
                    <th className="py-2.5 px-3">STRATEGY MODEL</th>
                    <th className="py-2.5 px-3">EXECUTIONS</th>
                    <th className="py-2.5 px-3">WIN RATE</th>
                    <th className="py-2.5 px-3">NET P&L</th>
                    <th className="py-2.5 px-3">PROFIT FACTOR</th>
                    <th className="py-2.5 px-3 text-right">EXPECTANCY</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1E2638]/50">
                  {analytics.strategyList.map((s, idx) => (
                    <tr key={idx} className="hover:bg-[#0B0F19]/50 transition">
                      <td className="py-3 px-3 font-bold text-white font-jakarta">{s.name}</td>
                      <td className="py-3 px-3 font-mono text-slate-300">{s.count}</td>
                      <td className="py-3 px-3 font-mono text-slate-300">{s.winRate.toFixed(1)}%</td>
                      <td className={`py-3 px-3 font-mono font-bold ${s.netPnL >= 0 ? 'text-[#10B981]' : 'text-rose-400'}`}>
                        {s.netPnL >= 0 ? '+' : ''}{formatCurrency(s.netPnL, currency)}
                      </td>
                      <td className="py-3 px-3 font-mono text-slate-300">{s.pf.toFixed(2)}</td>
                      <td className={`py-3 px-3 text-right font-mono font-bold ${s.expectancy >= 0 ? 'text-[#10B981]' : 'text-rose-400'}`}>
                        {s.expectancy >= 0 ? '+' : ''}{formatCurrency(s.expectancy, currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="py-6 text-center text-xs text-slate-500">
                No strategy model executions logged yet
              </div>
            )}
          </div>
        </div>
      )}

    </div>
  );
}
