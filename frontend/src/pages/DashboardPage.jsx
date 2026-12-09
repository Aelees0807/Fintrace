import React, { useMemo, useState } from 'react';
import { Wallet, ArrowDownLeft, ArrowUpRight, PiggyBank, Plus } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { buildDashboardData } from '../data/dashboard';
import { formatCurrency, formatMonthLabel } from '../utils/formatters';
import { Badge, Button, Select, StatCard } from '../components/common';
import { IncomeExpenseChart } from '../components/dashboard/IncomeExpenseChart';
import { ExpenseBreakdownCard } from '../components/dashboard/ExpenseBreakdownCard';
import { RecentTransactionsCard } from '../components/dashboard/RecentTransactionsCard';
import { FinancialInsightsCard } from '../components/dashboard/FinancialInsightsCard';

export function DashboardPage() {
  const {
    transactions,
    categories,
    categoryMap,
    user,
    preferences,
    openAddTransactionModal,
  } = useFinance();

  const [periodMonths, setPeriodMonths] = useState(6);
  const [selectedMonth, setSelectedMonth] = useState('2026-12');

  const dashboard = useMemo(
    () =>
      buildDashboardData(transactions, categories, {
        periodMonths,
        activeMonth: selectedMonth,
        currency: preferences.currency,
      }),
    [transactions, categories, periodMonths, selectedMonth, preferences.currency]
  );

  const todayDisplay = new Intl.DateTimeFormat('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date());

  const { kpis } = dashboard;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      {/* Welcome & Overview Header */}
      <section
        className="ft-card"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 'var(--space-4)',
          flexWrap: 'wrap',
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <h1 style={{ fontSize: 'var(--text-xl)', fontWeight: 700, letterSpacing: '-0.02em' }}>
              Welcome back, {user.name.split(' ')[0]}
            </h1>
            <Badge variant="primary">Phase 1 Demo Workspace</Badge>
          </div>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 4 }}>
            {todayDisplay} — Showing financial snapshot for{' '}
            <strong style={{ color: 'var(--text-primary)' }}>{formatMonthLabel(selectedMonth)}</strong>.
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <div style={{ minWidth: 160 }}>
            <Select
              aria-label="Select dashboard month"
              value={selectedMonth}
              onChange={(e) => setSelectedMonth(e.target.value)}
              options={
                dashboard.availableMonths.length > 0
                  ? dashboard.availableMonths.map((m) => ({ value: m, label: formatMonthLabel(m) }))
                  : [{ value: '2026-12', label: 'Dec 2026' }]
              }
            />
          </div>
          <Button variant="primary" onClick={openAddTransactionModal}>
            <Plus size={16} />
            Add Transaction
          </Button>
        </div>
      </section>

      {/* KPI Summary Cards */}
      <section className="grid-kpi" aria-label="Financial Summary">
        <StatCard
          label="Total Balance"
          value={formatCurrency(kpis.totalBalance, preferences.currency)}
          icon={Wallet}
          changePct={kpis.balanceChangePct}
          changeLabel="vs prior month end"
          accentTone="primary"
        />
        <StatCard
          label="Total Income"
          value={formatCurrency(kpis.totalIncome, preferences.currency)}
          icon={ArrowDownLeft}
          changePct={kpis.incomeChangePct}
          changeLabel={`vs ${formatMonthLabel(dashboard.prevMonth)}`}
          accentTone="success"
        />
        <StatCard
          label="Total Expenses"
          value={formatCurrency(kpis.totalExpenses, preferences.currency)}
          icon={ArrowUpRight}
          changePct={kpis.expensesChangePct}
          changeLabel={`vs ${formatMonthLabel(dashboard.prevMonth)}`}
          invertTrendColor
          accentTone="error"
        />
        <StatCard
          label="Total Savings"
          value={formatCurrency(kpis.totalSavings, preferences.currency)}
          icon={PiggyBank}
          changePct={kpis.savingsChangePct}
          changeLabel={`${kpis.savingsRate}% savings rate`}
          accentTone="neutral"
        />
      </section>

      {/* Charts Section */}
      <section className="grid-dashboard-main">
        <IncomeExpenseChart
          data={dashboard.monthlySeries}
          periodMonths={periodMonths}
          onPeriodChange={setPeriodMonths}
          currency={preferences.currency}
        />
        <ExpenseBreakdownCard
          breakdown={dashboard.expenseBreakdown}
          activeMonth={selectedMonth}
          totalExpenses={kpis.totalExpenses}
          currency={preferences.currency}
        />
      </section>

      {/* Recent Transactions & Financial Observations */}
      <section className="grid-dashboard-main">
        <RecentTransactionsCard
          transactions={dashboard.recentTransactions}
          categoryMap={categoryMap}
          currency={preferences.currency}
          dateFormat={preferences.dateFormat}
          onAddTransaction={openAddTransactionModal}
        />
        <FinancialInsightsCard insights={dashboard.insights} />
      </section>
    </div>
  );
}
