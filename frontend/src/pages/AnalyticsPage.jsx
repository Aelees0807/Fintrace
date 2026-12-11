import React from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, BarChart3, RefreshCw } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useAnalyticsData } from '../hooks/useAnalyticsData';
import { GRANULARITY_OPTIONS } from '../services/analyticsService';
import { Button, Card, EmptyState, PageHeader } from '../components/common';
import { DateRangeFilter } from '../components/dashboard/DateRangeFilter';
import { SummaryKpiStrip } from '../components/dashboard/SummaryKpiStrip';
import { IncomeExpenseChart } from '../components/dashboard/IncomeExpenseChart';
import { SavingsTrendCard } from '../components/dashboard/SavingsTrendCard';
import { ExpenseBreakdownCard } from '../components/dashboard/ExpenseBreakdownCard';
import { FinancialInsightsCard } from '../components/dashboard/FinancialInsightsCard';
import {
  ChannelAnalysisCard,
  PaymentMethodAnalysisCard,
} from '../components/dashboard/PaymentChannelCards';

export function AnalyticsPage() {
  const navigate = useNavigate();
  const { dataVersion, preferences } = useFinance();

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
  } = useAnalyticsData({ dataVersion, includeSavingsTrendEndpoint: true });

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
      <PageHeader
        title="Analytics"
        description="Real-time SQL-aggregated cashflow trends, category concentration, payment methods, and channel insights."
        actions={
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
            <div className="ft-segmented" role="group" aria-label="Time Granularity">
              {GRANULARITY_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`ft-segmented-btn ${groupBy === opt.value ? 'active' : ''}`}
                  onClick={() => setGroupBy(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <Button variant="secondary" size="sm" onClick={retry} aria-label="Refresh analytics">
              <RefreshCw size={14} />
              Refresh
            </Button>
          </div>
        }
      />

      {/* Date Range Presets & Custom Range */}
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
      />

      {error ? (
        <Card>
          <EmptyState
            icon={AlertCircle}
            title="Unable to load analytics"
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
          {/* 5 Summary KPI Cards */}
          <SummaryKpiStrip summary={summary} currency={preferences.currency} loading={loading} />

          {!loading && summary && !summary.has_data ? (
            <Card>
              <EmptyState
                icon={BarChart3}
                title="No analytics data in this date range"
                description="Adjust your date range preset or record new transactions to view trends and breakdowns."
                action={
                  period !== 'this_year' && (
                    <Button variant="secondary" onClick={() => selectPeriod('this_year')}>
                      Switch to This Year
                    </Button>
                  )
                }
              />
            </Card>
          ) : (
            <>
              {/* Income vs Expense & Savings Trend */}
              <section className="grid-2-col">
                <IncomeExpenseChart
                  series={trend?.series || []}
                  granularity={groupBy}
                  onGranularityChange={setGroupBy}
                  currency={preferences.currency}
                  loading={loading || trendLoading}
                  dateRangeLabel={summary?.date_range?.label || ''}
                />

                <SavingsTrendCard
                  series={savingsTrend?.series || []}
                  positiveBuckets={savingsTrend?.positive_buckets || 0}
                  negativeBuckets={savingsTrend?.negative_buckets || 0}
                  currency={preferences.currency}
                  loading={loading || trendLoading}
                  granularity={groupBy}
                />
              </section>

              {/* Expense & Income Category Breakdowns (Clickable -> Filtered Transactions) */}
              <section className="grid-2-col">
                <ExpenseBreakdownCard
                  breakdown={expenseCategories?.categories || []}
                  totalAmount={expenseCategories?.total_amount || 0}
                  totalCount={expenseCategories?.total_count || 0}
                  currency={preferences.currency}
                  type="expense"
                  loading={loading}
                  onSelectCategory={(item) => handleCategoryNavigate(item, 'expense')}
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

              {/* Payment Methods & Channel Analysis */}
              <PaymentMethodAnalysisCard
                data={paymentMethods}
                currency={preferences.currency}
                loading={loading}
              />

              <ChannelAnalysisCard data={channels} currency={preferences.currency} loading={loading} />

              {/* Rule-Based Financial Insights */}
              <FinancialInsightsCard insightsData={insightsData} loading={loading} />
            </>
          )}
        </>
      )}
    </div>
  );
}
