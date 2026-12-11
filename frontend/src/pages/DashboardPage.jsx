import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Plus,
  BarChart3,
  ArrowLeftRight,
  AlertCircle,
  RefreshCw,
} from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useAnalyticsData } from '../hooks/useAnalyticsData';
import { Badge, Button, Card, EmptyState } from '../components/common';
import { DateRangeFilter } from '../components/dashboard/DateRangeFilter';
import { SummaryKpiStrip } from '../components/dashboard/SummaryKpiStrip';
import { IncomeExpenseChart } from '../components/dashboard/IncomeExpenseChart';
import { SavingsTrendCard } from '../components/dashboard/SavingsTrendCard';
import { ExpenseBreakdownCard } from '../components/dashboard/ExpenseBreakdownCard';
import { RecentTransactionsCard } from '../components/dashboard/RecentTransactionsCard';
import { FinancialInsightsCard } from '../components/dashboard/FinancialInsightsCard';
import {
  ChannelAnalysisCard,
  PaymentMethodAnalysisCard,
} from '../components/dashboard/PaymentChannelCards';
import { BudgetOverviewWidget } from '../components/budgets/BudgetOverviewWidget';
import { UpcomingRecurringWidget } from '../components/recurring/UpcomingRecurringWidget';

export function DashboardPage() {
  const navigate = useNavigate();
  const {
    recentTransactions,
    recentTotalCount,
    recentLoading,
    recentError,
    refreshRecentTransactions,
    categories,
    categoryMap,
    dataVersion,
    user,
    preferences,
    openAddTransactionModal,
    bumpDataVersionAndRefresh,
  } = useFinance();

  const {
    todayIso,
    period,
    selectPeriod,
    customStartDate,
    setCustomStartDate,
    customEndDate,
    setCustomEndDate,
    customRangeError,
    groupBy,
    setGroupBy,
    summary,
    trend,
    savingsTrend,
    expenseCategories,
    incomeCategories,
    paymentMethods,
    channels,
    insightsData,
    loading,
    trendLoading,
    error,
    retry,
  } = useAnalyticsData({ dataVersion });

  const todayDisplay = new Intl.DateTimeFormat('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date());

  const handleCategoryNavigate = (item, txnType) => {
    const sp = new URLSearchParams();
    if (item?.category_id) sp.set('category_id', item.category_id);
    if (txnType) sp.set('transaction_type', txnType);
    const dr = summary?.date_range;
    if (dr?.start_date) sp.set('start_date', dr.start_date);
    if (dr?.end_date) sp.set('end_date', dr.end_date);
    navigate(`/transactions?${sp.toString()}`);
  };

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
            <Badge variant="success">Real-Time Analytics</Badge>
          </div>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 4 }}>
            {todayDisplay} — Tracking{' '}
            <strong className="tabular-nums" style={{ color: 'var(--text-primary)' }}>
              {recentTotalCount}
            </strong>{' '}
            recorded transaction{recentTotalCount === 1 ? '' : 's'} across{' '}
            <strong className="tabular-nums" style={{ color: 'var(--text-primary)' }}>
              {categories.length}
            </strong>{' '}
            categories.
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <Link to="/analytics">
            <Button variant="secondary">
              <BarChart3 size={15} />
              Full Analytics
            </Button>
          </Link>
          <Link to="/transactions">
            <Button variant="secondary">
              <ArrowLeftRight size={15} />
              All Transactions
            </Button>
          </Link>
          <Button variant="primary" onClick={openAddTransactionModal}>
            <Plus size={16} />
            Add Transaction
          </Button>
        </div>
      </section>

      {/* Date Range Selector */}
      <DateRangeFilter
        period={period}
        onSelectPeriod={selectPeriod}
        customStartDate={customStartDate}
        onCustomStartChange={setCustomStartDate}
        customEndDate={customEndDate}
        onCustomEndChange={setCustomEndDate}
        customRangeError={customRangeError}
        todayIso={todayIso}
        resolvedDateRange={summary?.date_range}
        dateFormat={preferences.dateFormat}
        extraRight={
          <Button variant="ghost" size="sm" onClick={retry} aria-label="Refresh analytics">
            <RefreshCw size={14} />
            Refresh
          </Button>
        }
      />

      {/* API Error Banner with Retry */}
      {error ? (
        <Card>
          <EmptyState
            icon={AlertCircle}
            title="Unable to load dashboard analytics"
            description={error}
            action={
              <Button variant="primary" size="sm" onClick={retry}>
                Retry
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          {/* 5 Financial Summary KPI Cards */}
          <SummaryKpiStrip summary={summary} currency={preferences.currency} loading={loading} />

          {/* First-time / Empty Range Callout */}
          {!loading && summary && !summary.has_data && recentTotalCount === 0 && (
            <Card>
              <EmptyState
                icon={BarChart3}
                title="Welcome to Fintrace — Add Your First Move"
                description="Your dashboard is connected to your live ledger with zero fabricated metrics. Record your first income or expense transaction to unlock cashflow charts and rule-based insights."
                action={
                  <Button variant="primary" onClick={openAddTransactionModal}>
                    <Plus size={16} />
                    Add First Transaction
                  </Button>
                }
              />
            </Card>
          )}

          {/* Primary Charts: Income vs Expense Trend + Expense Category Breakdown */}
          <section className="grid-dashboard-main">
            <IncomeExpenseChart
              series={trend?.series || []}
              granularity={groupBy}
              onGranularityChange={setGroupBy}
              currency={preferences.currency}
              loading={loading || trendLoading}
              dateRangeLabel={summary?.date_range?.label || ''}
            />

            <ExpenseBreakdownCard
              breakdown={expenseCategories?.categories || []}
              totalAmount={expenseCategories?.total_amount || 0}
              totalCount={expenseCategories?.total_count || 0}
              currency={preferences.currency}
              type="expense"
              loading={loading}
              onSelectCategory={(item) => handleCategoryNavigate(item, 'expense')}
            />
          </section>

          {/* Recent Transactions & Deterministic Financial Insights */}
          <section className="grid-dashboard-main">
            <RecentTransactionsCard
              transactions={recentTransactions}
              categoryMap={categoryMap}
              currency={preferences.currency}
              dateFormat={preferences.dateFormat}
              loading={recentLoading}
              error={recentError}
              onRetry={refreshRecentTransactions}
              onAddTransaction={openAddTransactionModal}
            />

            <FinancialInsightsCard insightsData={insightsData} loading={loading} />
          </section>

          {/* Active Budgets & Upcoming Recurring Widgets */}
          <section className="grid-2-col">
            <BudgetOverviewWidget dataVersion={dataVersion} currency={preferences.currency} />
            <UpcomingRecurringWidget
              dataVersion={dataVersion}
              currency={preferences.currency}
              dateFormat={preferences.dateFormat}
              onUpdated={bumpDataVersionAndRefresh}
            />
          </section>

          {/* Secondary Breakdowns: Savings Trend + Income Categories */}
          <section className="grid-2-col">
            <SavingsTrendCard
              series={savingsTrend?.series || []}
              positiveBuckets={savingsTrend?.positive_buckets || 0}
              negativeBuckets={savingsTrend?.negative_buckets || 0}
              currency={preferences.currency}
              loading={loading || trendLoading}
              granularity={groupBy}
            />

            <ExpenseBreakdownCard
              breakdown={incomeCategories?.categories || []}
              totalAmount={incomeCategories?.total_amount || 0}
              totalCount={incomeCategories?.total_count || 0}
              currency={preferences.currency}
              type="income"
              loading={loading}
              onSelectCategory={(item) => handleCategoryNavigate(item, 'income')}
            />
          </section>

          {/* Payment Method & Online/Offline Channel Breakdown */}
          <PaymentMethodAnalysisCard data={paymentMethods} currency={preferences.currency} loading={loading} />

          <ChannelAnalysisCard data={channels} currency={preferences.currency} loading={loading} />
        </>
      )}
    </div>
  );
}
