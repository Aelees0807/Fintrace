import React, { useMemo, useState } from 'react';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import { BarChart3, Globe, Store, RotateCcw } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { buildAnalyticsData } from '../data/analytics';
import { formatCurrency } from '../utils/formatters';
import { Button, Card, EmptyState, Input, PageHeader, StatCard } from '../components/common';
import { ChartTooltip } from '../components/charts/ChartTooltip';

export function AnalyticsPage() {
  const { transactions, categories, preferences } = useFinance();

  const [granularity, setGranularity] = useState('monthly');
  const [startDate, setStartDate] = useState('2026-07-01');
  const [endDate, setEndDate] = useState('2026-12-31');

  const analytics = useMemo(
    () =>
      buildAnalyticsData(transactions, categories, {
        startDate,
        endDate,
        granularity,
      }),
    [transactions, categories, startDate, endDate, granularity]
  );

  const { summary, trendSeries, categoryExpenditure, paymentMethodDistribution, channelComparison } =
    analytics;

  const onlineData = channelComparison[0];
  const offlineData = channelComparison[1];
  const totalChannelExpenses = onlineData.expenses + offlineData.expenses;
  const onlineShare =
    totalChannelExpenses > 0 ? ((onlineData.expenses / totalChannelExpenses) * 100).toFixed(1) : '0.0';
  const offlineShare =
    totalChannelExpenses > 0 ? ((offlineData.expenses / totalChannelExpenses) * 100).toFixed(1) : '0.0';

  const applyPreset = (preset) => {
    if (preset === '3m') {
      setStartDate('2026-10-01');
      setEndDate('2026-12-31');
    } else if (preset === '6m') {
      setStartDate('2026-07-01');
      setEndDate('2026-12-31');
    } else {
      setStartDate('');
      setEndDate('');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Analytics"
        description="Explore income & expense trajectories, category concentration, payment instruments, and channel behavior."
        actions={
          <div className="ft-segmented" role="group" aria-label="Time Granularity">
            {[
              { value: 'daily', label: 'Daily' },
              { value: 'weekly', label: 'Weekly' },
              { value: 'monthly', label: 'Monthly' },
              { value: 'yearly', label: 'Yearly' },
            ].map((g) => (
              <button
                key={g.value}
                type="button"
                className={`ft-segmented-btn ${granularity === g.value ? 'active' : ''}`}
                onClick={() => setGranularity(g.value)}
              >
                {g.label}
              </button>
            ))}
          </div>
        }
      />

      {/* Date Range Filter Card */}
      <Card>
        <div
          style={{
            display: 'flex',
            alignItems: 'flex-end',
            justifyContent: 'space-between',
            gap: 'var(--space-4)',
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <div style={{ width: 165 }}>
              <Input
                label="Start Date"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
              />
            </div>
            <div style={{ width: 165 }}>
              <Input
                label="End Date"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
              />
            </div>
          </div>

          <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
            <Button variant="secondary" size="sm" onClick={() => applyPreset('3m')}>
              Last 3 Months
            </Button>
            <Button variant="secondary" size="sm" onClick={() => applyPreset('6m')}>
              Last 6 Months
            </Button>
            <Button variant="ghost" size="sm" onClick={() => applyPreset('all')}>
              <RotateCcw size={14} /> All Dates
            </Button>
          </div>
        </div>
      </Card>

      {/* Summary Strip */}
      <section className="grid-kpi">
        <StatCard
          label="Period Income"
          value={formatCurrency(summary.totalIncome, preferences.currency)}
          accentTone="success"
        />
        <StatCard
          label="Period Expenses"
          value={formatCurrency(summary.totalExpenses, preferences.currency)}
          accentTone="error"
        />
        <StatCard
          label="Net Savings"
          value={formatCurrency(summary.netSavings, preferences.currency)}
          accentTone="primary"
        />
        <StatCard
          label="Savings Rate"
          value={`${summary.savingsRate}%`}
          accentTone="neutral"
        />
      </section>

      {summary.transactionCount === 0 ? (
        <Card>
          <EmptyState
            icon={BarChart3}
            title="No analytics data in this date range"
            description="Adjust the start/end date filter or add new transactions to render analytics."
            action={
              <Button variant="secondary" onClick={() => applyPreset('all')}>
                Show All Dates
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          {/* Income & Expense Trends + Savings Trend */}
          <section className="grid-2-col">
            <Card title="Income & Expense Trends" subtitle="Cash inflow vs outflow over selected granularity">
              <div style={{ width: '100%', height: 290 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={trendSeries} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                    <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                    <YAxis
                      tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                      tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
                      axisLine={false}
                      tickLine={false}
                      width={60}
                    />
                    <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Area
                      type="monotone"
                      dataKey="income"
                      name="Income"
                      stroke="#0F766E"
                      fill="#0F766E"
                      fillOpacity={0.14}
                      strokeWidth={2}
                    />
                    <Area
                      type="monotone"
                      dataKey="expenses"
                      name="Expenses"
                      stroke="#DC2626"
                      fill="#DC2626"
                      fillOpacity={0.12}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Net Savings Trend" subtitle="Net retained cash per period bucket">
              <div style={{ width: '100%', height: 290 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trendSeries} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                    <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                    <YAxis
                      tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                      tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
                      axisLine={false}
                      tickLine={false}
                      width={60}
                    />
                    <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line
                      type="monotone"
                      dataKey="savings"
                      name="Net Savings"
                      stroke="#0284C7"
                      strokeWidth={2.5}
                      dot={{ r: 4 }}
                      activeDot={{ r: 6 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </section>

          {/* Category Expenditure & Payment Method Distribution */}
          <section className="grid-2-col">
            <Card title="Category-Wise Expenditure" subtitle="Total expense distribution across categories">
              {categoryExpenditure.length === 0 ? (
                <EmptyState title="No expenses recorded" description="No expense categories appear in this range." />
              ) : (
                <div style={{ width: '100%', height: 300 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={categoryExpenditure.slice(0, 8)}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 10, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="var(--border-default)" />
                      <XAxis
                        type="number"
                        tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                        tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={105}
                        tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                      <Bar dataKey="amount" name="Spent" radius={[0, 5, 5, 0]} maxBarSize={22}>
                        {categoryExpenditure.slice(0, 8).map((entry) => (
                          <Cell key={entry.categoryId} fill={entry.color} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            <Card title="Payment Method Distribution" subtitle="Spending and transaction count by instrument">
              <div style={{ width: '100%', height: 300 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={paymentMethodDistribution} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                    <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis
                      tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                      tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={60}
                    />
                    <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="expenses" name="Expenses" fill="#0F766E" radius={[5, 5, 0, 0]} maxBarSize={32} />
                    <Bar dataKey="income" name="Income" fill="#64748B" radius={[5, 5, 0, 0]} maxBarSize={32} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </section>

          {/* Online vs Offline Spending */}
          <Card title="Online vs. Offline Spending" subtitle="Independent channel breakdown across all payment methods">
            <div className="grid-2-col" style={{ alignItems: 'center' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                <div
                  style={{
                    padding: 'var(--space-4)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-md)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                    <span
                      style={{
                        width: 38,
                        height: 38,
                        borderRadius: 'var(--radius-md)',
                        backgroundColor: 'var(--color-info-bg)',
                        color: 'var(--color-info)',
                        display: 'inline-flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <Globe size={18} />
                    </span>
                    <div>
                      <div style={{ fontWeight: 600 }}>Online Channel</div>
                      <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                        {onlineData.count} transactions • {onlineShare}% of expenses
                      </div>
                    </div>
                  </div>
                  <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)' }}>
                    {formatCurrency(onlineData.expenses, preferences.currency)}
                  </div>
                </div>

                <div
                  style={{
                    padding: 'var(--space-4)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-md)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                    <span
                      style={{
                        width: 38,
                        height: 38,
                        borderRadius: 'var(--radius-md)',
                        backgroundColor: 'var(--color-warning-bg)',
                        color: 'var(--color-warning)',
                        display: 'inline-flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <Store size={18} />
                    </span>
                    <div>
                      <div style={{ fontWeight: 600 }}>Offline Channel</div>
                      <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                        {offlineData.count} transactions • {offlineShare}% of expenses
                      </div>
                    </div>
                  </div>
                  <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)' }}>
                    {formatCurrency(offlineData.expenses, preferences.currency)}
                  </div>
                </div>
              </div>

              <div style={{ width: '100%', height: 210 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={channelComparison} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                    <XAxis dataKey="channel" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                    <YAxis
                      tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                      tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={60}
                    />
                    <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                    <Bar dataKey="expenses" name="Expenses" fill="#0F766E" radius={[6, 6, 0, 0]} maxBarSize={56} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
