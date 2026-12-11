import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Flame,
  Gauge,
  Plus,
  RefreshCw,
  RotateCcw,
  Target,
  Wallet,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  ReferenceLine,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import {
  BUDGET_PERIOD_OPTIONS,
  BUDGET_STATUS_META,
  budgetService,
} from '../services/budgetService';
import { formatCurrency } from '../utils/formatters';
import { CategoryIcon } from '../utils/categoryIcons';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  Pagination,
  Select,
  Skeleton,
  StatCard,
} from '../components/common';
import { ChartTooltip } from '../components/charts/ChartTooltip';
import { BudgetCard } from '../components/budgets/BudgetCard';
import { BudgetFormModal } from '../components/budgets/BudgetFormModal';
import { BudgetProgressModal } from '../components/budgets/BudgetProgressModal';
import { BudgetAlertsPanel } from '../components/budgets/BudgetAlertsPanel';

const PAGE_SIZE = 9;

export function BudgetsPage() {
  const {
    categories,
    dataVersion,
    preferences,
    budgetAlerts,
    unreadAlertCount,
    budgetAlertsEnabled,
    markNotificationRead,
    markAllNotificationsRead,
    toggleBudgetAlerts,
    bumpDataVersionAndRefresh,
  } = useFinance();
  const { addToast } = useToast();

  const [timeframeFilter, setTimeframeFilter] = useState('active');
  const [periodFilter, setPeriodFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [page, setPage] = useState(1);

  const [budgets, setBudgets] = useState([]);
  const [meta, setMeta] = useState({ page: 1, per_page: PAGE_SIZE, total: 0, total_pages: 1 });
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [formOpen, setFormOpen] = useState(false);
  const [editingBudget, setEditingBudget] = useState(null);
  const [progressBudget, setProgressBudget] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [togglingAlerts, setTogglingAlerts] = useState(false);

  const expenseCategories = useMemo(
    () => categories.filter((c) => c.type === 'expense' || c.type === 'both'),
    [categories]
  );

  const fetchBudgetData = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [listRes, summaryRes] = await Promise.all([
        budgetService.list({
          page,
          per_page: PAGE_SIZE,
          timeframe: timeframeFilter,
          period: periodFilter,
          status: statusFilter,
          category_id: categoryFilter,
        }),
        budgetService.getSummary({
          timeframe: timeframeFilter === 'all' ? 'all' : timeframeFilter,
          period: periodFilter,
          category_id: categoryFilter,
        }),
      ]);
      setBudgets(listRes.items);
      setMeta(listRes.meta);
      setSummary(summaryRes);
    } catch (err) {
      setErrorMsg(err.message || 'Unable to load budgets.');
    } finally {
      setLoading(false);
    }
  }, [page, timeframeFilter, periodFilter, statusFilter, categoryFilter]);

  useEffect(() => {
    fetchBudgetData();
  }, [fetchBudgetData, dataVersion]);

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await budgetService.remove(deleteTarget.id);
      await bumpDataVersionAndRefresh();
      addToast({
        type: 'success',
        title: 'Budget deleted',
        message: `${deleteTarget.scope_name} budget was removed.`,
      });
      setDeleteTarget(null);
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Delete failed',
        message: err.message || 'Could not delete budget.',
      });
    } finally {
      setDeleting(false);
    }
  };

  const handleToggleAlerts = async (nextEnabled) => {
    setTogglingAlerts(true);
    try {
      await toggleBudgetAlerts(nextEnabled);
      addToast({
        type: 'info',
        title: nextEnabled ? 'Budget alerts enabled' : 'Budget alerts paused',
        message: nextEnabled
          ? 'You will receive in-app alerts at 70%, 90%, and 100% budget usage.'
          : 'New threshold alert generation has been paused.',
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Failed to update preference',
        message: err.message || 'Could not update alert preference.',
      });
    } finally {
      setTogglingAlerts(false);
    }
  };

  const resetFilters = () => {
    setTimeframeFilter('active');
    setPeriodFilter('');
    setStatusFilter('');
    setCategoryFilter('');
    setPage(1);
  };

  const hasCustomFilter = Boolean(
    timeframeFilter !== 'active' || periodFilter || statusFilter || categoryFilter
  );

  const monthlyChartData = (summary?.monthly_budget_vs_actual || []).map((m) => ({
    label: m.label,
    budget: Number(m.budget_amount || 0),
    actual: Number(m.actual_spent || 0),
    utilization: Number(m.utilization_pct || 0),
  }));

  const prevComp = summary?.previous_period_comparison;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Budgets & Spending Limits"
        description="Configure overall and category expense caps tracked automatically against your transaction ledger."
        actions={
          <>
            <Button variant="secondary" onClick={fetchBudgetData} aria-label="Refresh budgets">
              <RefreshCw size={15} />
              Refresh
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setEditingBudget(null);
                setFormOpen(true);
              }}
            >
              <Plus size={16} />
              Create Budget
            </Button>
          </>
        }
      />

      {errorMsg ? (
        <Card>
          <EmptyState
            icon={AlertCircle}
            title="Unable to load budgets"
            description={errorMsg}
            action={
              <Button variant="primary" size="sm" onClick={fetchBudgetData}>
                Retry
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          {/* 6 KPI Summary Cards */}
          <section
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
              gap: 'var(--space-4)',
            }}
            aria-label="Budget summary KPIs"
          >
            <StatCard
              label="Total Budget"
              value={loading && !summary ? '—' : formatCurrency(summary?.total_budget || 0, preferences.currency)}
              icon={Target}
              accentTone="primary"
              footerText={
                summary?.overall_budget_limit && Number(summary.overall_budget_limit) > 0
                  ? `Category caps: ${formatCurrency(summary.allocated_category_budget, preferences.currency)}`
                  : 'Sum of scoped category caps'
              }
            />
            <StatCard
              label="Total Amount Spent"
              value={loading && !summary ? '—' : formatCurrency(summary?.total_spent || 0, preferences.currency)}
              icon={Wallet}
              accentTone="error"
              changePct={prevComp?.spent_change_pct ?? null}
              changeLabel={prevComp ? `vs ${prevComp.previous_label}` : 'vs last month'}
              invertTrendColor
              footerText={prevComp?.spent_change_pct == null ? 'No prior spending baseline' : ''}
            />
            <StatCard
              label="Remaining Amount"
              value={loading && !summary ? '—' : formatCurrency(summary?.remaining_amount || 0, preferences.currency)}
              icon={CheckCircle2}
              accentTone={Number(summary?.remaining_amount || 0) >= 0 ? 'success' : 'error'}
              footerText={
                Number(summary?.exceeded_amount || 0) > 0
                  ? `Over limit by ${formatCurrency(summary.exceeded_amount, preferences.currency)}`
                  : 'Available within scoped budget'
              }
            />
            <StatCard
              label="Budget Utilization"
              value={loading && !summary ? '—' : `${summary?.utilization_percentage || '0.00'}%`}
              icon={Gauge}
              accentTone={
                Number(summary?.utilization_percentage || 0) >= 100
                  ? 'error'
                  : Number(summary?.utilization_percentage || 0) >= 70
                  ? 'neutral'
                  : 'success'
              }
              footerText={
                BUDGET_STATUS_META[summary?.overall_status || 'healthy']?.label || 'Healthy'
              }
            />
            <StatCard
              label="Active Budgets"
              value={loading && !summary ? '—' : String(summary?.active_budgets_count ?? 0)}
              icon={Target}
              accentTone="neutral"
              footerText={`${summary?.total_budgets_count ?? 0} total configured`}
            />
            <StatCard
              label="Exceeded Budgets"
              value={loading && !summary ? '—' : String(summary?.exceeded_budgets_count ?? 0)}
              icon={AlertTriangle}
              accentTone={(summary?.exceeded_budgets_count || 0) > 0 ? 'error' : 'success'}
              footerText={
                (summary?.critical_budgets_count || 0) > 0
                  ? `${summary.critical_budgets_count} critical (90%–99%)`
                  : 'Threshold >= 100%'
              }
            />
          </section>

          {/* Filters & Timeframe Bar */}
          <Card>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 'var(--space-3)',
                  flexWrap: 'wrap',
                }}
              >
                <div className="ft-segmented" role="group" aria-label="Budget Timeframe">
                  {[
                    { value: 'active', label: 'Active' },
                    { value: 'all', label: 'All History' },
                    { value: 'completed', label: 'Completed' },
                    { value: 'upcoming', label: 'Upcoming' },
                  ].map((t) => (
                    <button
                      key={t.value}
                      type="button"
                      className={`ft-segmented-btn ${timeframeFilter === t.value ? 'active' : ''}`}
                      onClick={() => {
                        setTimeframeFilter(t.value);
                        setPage(1);
                      }}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>

                {hasCustomFilter && (
                  <Button variant="ghost" size="sm" onClick={resetFilters}>
                    <RotateCcw size={14} /> Reset Filters
                  </Button>
                )}
              </div>

              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: 'var(--space-3)',
                }}
              >
                <Select
                  label="Period"
                  placeholder="All Periods"
                  value={periodFilter}
                  onChange={(e) => {
                    setPeriodFilter(e.target.value);
                    setPage(1);
                  }}
                  options={BUDGET_PERIOD_OPTIONS}
                />
                <Select
                  label="Status"
                  placeholder="All Statuses"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setPage(1);
                  }}
                  options={[
                    { value: 'healthy', label: 'Healthy (< 70%)' },
                    { value: 'warning', label: 'Warning (70%–89%)' },
                    { value: 'critical', label: 'Critical (90%–99%)' },
                    { value: 'exceeded', label: 'Exceeded (>= 100%)' },
                  ]}
                />
                <Select
                  label="Category"
                  placeholder="All Categories"
                  value={categoryFilter}
                  onChange={(e) => {
                    setCategoryFilter(e.target.value);
                    setPage(1);
                  }}
                  options={expenseCategories.map((c) => ({ value: c.id, label: c.name }))}
                />
              </div>
            </div>
          </Card>

          {/* Budgets Cards Grid */}
          {loading && budgets.length === 0 ? (
            <section className="grid-categories">
              {Array.from({ length: 3 }).map((_, idx) => (
                <div key={idx} className="ft-card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <Skeleton width="60%" height={20} />
                  <Skeleton width="100%" height={10} />
                  <Skeleton width="45%" height={16} />
                </div>
              ))}
            </section>
          ) : budgets.length === 0 ? (
            <Card>
              <EmptyState
                icon={Target}
                title={hasCustomFilter ? 'No budgets match these filters' : 'No budgets configured yet'}
                description={
                  hasCustomFilter
                    ? 'Adjust your timeframe, period, status, or category filters to inspect other budgets.'
                    : 'Set an overall monthly budget or category spending limits to monitor your expenses in real time.'
                }
                action={
                  hasCustomFilter ? (
                    <Button variant="secondary" onClick={resetFilters}>
                      Show Active Budgets
                    </Button>
                  ) : (
                    <Button
                      variant="primary"
                      onClick={() => {
                        setEditingBudget(null);
                        setFormOpen(true);
                      }}
                    >
                      <Plus size={16} /> Create First Budget
                    </Button>
                  )
                }
              />
            </Card>
          ) : (
            <>
              <section className="grid-categories" aria-label="Configured budgets">
                {budgets.map((b) => (
                  <BudgetCard
                    key={b.id}
                    budget={b}
                    currency={preferences.currency}
                    dateFormat={preferences.dateFormat}
                    onEdit={(item) => {
                      setEditingBudget(item);
                      setFormOpen(true);
                    }}
                    onDelete={(item) => setDeleteTarget(item)}
                    onViewProgress={(item) => setProgressBudget(item)}
                  />
                ))}
              </section>

              <Pagination
                page={meta.page}
                totalPages={meta.total_pages}
                totalItems={meta.total}
                pageSize={meta.per_page}
                onPageChange={setPage}
              />
            </>
          )}

          {/* Budget Analytics Section */}
          {summary && (
            <>
              <section className="grid-2-col">
                <Card
                  title="Monthly Budget vs. Actual Spending"
                  subtitle="Last 6 months budget limit compared against real expense transactions"
                >
                  <div style={{ width: '100%', height: 280 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={monthlyChartData} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                        <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                        <YAxis
                          tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                          tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                          axisLine={false}
                          tickLine={false}
                          width={60}
                        />
                        <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="budget" name="Budget Limit" fill="#64748B" radius={[4, 4, 0, 0]} maxBarSize={28} />
                        <Bar dataKey="actual" name="Actual Spent" fill="#0F766E" radius={[4, 4, 0, 0]} maxBarSize={28} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Card>

                <Card
                  title="Budget Utilization Over Time"
                  subtitle="Monthly percentage consumed with 70% warning & 100% cap lines"
                >
                  <div style={{ width: '100%', height: 280 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={monthlyChartData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                        <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                        <YAxis
                          unit="%"
                          tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                          axisLine={false}
                          tickLine={false}
                          width={46}
                        />
                        <Tooltip formatter={(val) => [`${val}%`, 'Utilization']} />
                        <ReferenceLine y={70} stroke="#D97706" strokeDasharray="4 4" />
                        <ReferenceLine y={100} stroke="#DC2626" strokeDasharray="4 4" />
                        <Line
                          type="monotone"
                          dataKey="utilization"
                          name="Utilization %"
                          stroke="#0F766E"
                          strokeWidth={2.5}
                          dot={{ r: 4 }}
                          activeDot={{ r: 6 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
              </section>

              {/* Category-wise Overview Table + Highest / Exceeded Callouts */}
              {summary.spending_by_category?.length > 0 && (
                <Card
                  title="Category-Wise Budget Overview"
                  subtitle="Real-time status across all budgeted expense categories"
                  action={
                    summary.highest_spending_category && (
                      <Badge variant="primary">
                        <Flame size={12} /> Highest Spend: {summary.highest_spending_category.scope_name} (
                        {formatCurrency(summary.highest_spending_category.spent_amount, preferences.currency)})
                      </Badge>
                    )
                  }
                >
                  <div className="ft-table-wrap">
                    <table className="ft-table">
                      <thead>
                        <tr>
                          <th>Category</th>
                          <th style={{ textAlign: 'right' }}>Allocated</th>
                          <th style={{ textAlign: 'right' }}>Spent</th>
                          <th style={{ textAlign: 'right' }}>Remaining</th>
                          <th style={{ minWidth: 160 }}>Utilization</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {summary.spending_by_category.map((row) => {
                          const sMeta = BUDGET_STATUS_META[row.status] || BUDGET_STATUS_META.healthy;
                          const pctNum = Number(row.utilization_pct || 0);
                          return (
                            <tr key={row.budget_id}>
                              <td>
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                                  <span
                                    style={{
                                      width: 28,
                                      height: 28,
                                      borderRadius: 'var(--radius-sm)',
                                      backgroundColor: `${row.color}1A`,
                                      color: row.color,
                                      display: 'inline-flex',
                                      alignItems: 'center',
                                      justifyContent: 'center',
                                    }}
                                  >
                                    <CategoryIcon name={row.icon} size={14} />
                                  </span>
                                  <span style={{ fontWeight: 600 }}>{row.name}</span>
                                </span>
                              </td>
                              <td className="tabular-nums" style={{ textAlign: 'right' }}>
                                {formatCurrency(row.budget_amount, preferences.currency)}
                              </td>
                              <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600 }}>
                                {formatCurrency(row.spent_amount, preferences.currency)}
                              </td>
                              <td
                                className="tabular-nums"
                                style={{
                                  textAlign: 'right',
                                  fontWeight: 600,
                                  color: Number(row.remaining_amount) < 0 ? 'var(--color-error)' : 'var(--color-success)',
                                }}
                              >
                                {formatCurrency(row.remaining_amount, preferences.currency)}
                              </td>
                              <td>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                  <div
                                    style={{
                                      flex: 1,
                                      height: 6,
                                      borderRadius: 'var(--radius-full)',
                                      backgroundColor: 'var(--bg-subtle)',
                                      overflow: 'hidden',
                                    }}
                                  >
                                    <div
                                      style={{
                                        width: `${Math.min(100, Math.max(0, pctNum))}%`,
                                        height: '100%',
                                        backgroundColor: sMeta.barColor,
                                      }}
                                    />
                                  </div>
                                  <span className="tabular-nums" style={{ fontSize: 'var(--text-xs)', fontWeight: 600 }}>
                                    {row.utilization_pct}%
                                  </span>
                                </div>
                              </td>
                              <td>
                                <Badge variant={sMeta.variant}>{sMeta.label}</Badge>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </>
          )}

          {/* Budget Threshold Alerts Panel */}
          <BudgetAlertsPanel
            alerts={budgetAlerts}
            unreadCount={unreadAlertCount}
            alertsEnabled={budgetAlertsEnabled}
            loading={loading}
            toggling={togglingAlerts}
            onToggleEnabled={handleToggleAlerts}
            onMarkRead={markNotificationRead}
            onMarkAllRead={markAllNotificationsRead}
          />
        </>
      )}

      <BudgetFormModal
        open={formOpen}
        budget={editingBudget}
        onClose={() => {
          setFormOpen(false);
          setEditingBudget(null);
        }}
      />

      <BudgetProgressModal
        open={Boolean(progressBudget)}
        budget={progressBudget}
        currency={preferences.currency}
        dateFormat={preferences.dateFormat}
        onClose={() => setProgressBudget(null)}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => !deleting && setDeleteTarget(null)}
        onConfirm={confirmDelete}
        title="Delete Budget"
        message={
          deleteTarget
            ? `Are you sure you want to delete the "${deleteTarget.scope_name}" budget (${formatCurrency(
                deleteTarget.amount,
                preferences.currency
              )})? Existing transactions will not be affected.`
            : ''
        }
        confirmLabel={deleting ? 'Deleting...' : 'Delete'}
      />
    </div>
  );
}
