import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Bell,
  BellOff,
  Calendar,
  Check,
  CheckCheck,
  Clock,
  History,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Repeat,
  SkipForward,
  Trash2,
  XCircle,
} from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import {
  getFrequencyLabel,
  RECURRENCE_FREQUENCIES,
  recurringTransactionService,
} from '../services/recurringTransactionService';
import { getChannelLabel, getPaymentMethodLabel, TRANSACTION_TYPES } from '../utils/constants';
import { formatCurrency, formatDate, getTodayISO } from '../utils/formatters';
import { CategoryIcon } from '../utils/categoryIcons';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Input,
  PageHeader,
  Pagination,
  Select,
  Skeleton,
  StatCard,
} from '../components/common';
import { RecurringFormModal } from '../components/recurring/RecurringFormModal';
import { OccurrenceHistoryModal } from '../components/recurring/OccurrenceHistoryModal';
import { OccurrenceConfirmModal } from '../components/recurring/OccurrenceConfirmModal';

const STATUS_BADGE = {
  active: { variant: 'success', label: 'Active' },
  paused: { variant: 'warning', label: 'Paused' },
  cancelled: { variant: 'neutral', label: 'Cancelled' },
  completed: { variant: 'info', label: 'Completed' },
};

const CAL_BADGE = {
  upcoming: { variant: 'info', label: 'Upcoming' },
  overdue: { variant: 'error', label: 'Overdue' },
  completed: { variant: 'success', label: 'Completed' },
};

export function RecurringTransactionsPage() {
  const {
    dataVersion,
    preferences,
    recurringReminders,
    unreadReminderCount,
    recurringRemindersEnabled,
    markRecurringReminderRead,
    markAllRecurringRemindersRead,
    toggleRecurringReminders,
    bumpDataVersionAndRefresh,
  } = useFinance();
  const { addToast } = useToast();

  const [activeTab, setActiveTab] = useState('schedules');
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [modeFilter, setModeFilter] = useState('');
  const [freqFilter, setFreqFilter] = useState('');
  const [page, setPage] = useState(1);

  const [schedules, setSchedules] = useState([]);
  const [meta, setMeta] = useState({ page: 1, per_page: 12, total: 0, total_pages: 1, summary: {} });
  const [upcomingData, setUpcomingData] = useState(null);
  const [calendarData, setCalendarData] = useState(null);

  const [calTypeFilter, setCalTypeFilter] = useState('all');
  const [calStatusFilter, setCalStatusFilter] = useState('all');
  const [calStart, setCalStart] = useState(() => `${getTodayISO().slice(0, 7)}-01`);
  const [calEnd, setCalEnd] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 60);
    return d.toISOString().slice(0, 10);
  });

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [formOpen, setFormOpen] = useState(false);
  const [editingSchedule, setEditingSchedule] = useState(null);
  const [historySchedule, setHistorySchedule] = useState(null);
  const [confirmModalItem, setConfirmModalItem] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [cancelTarget, setCancelTarget] = useState(null);
  const [processingAction, setProcessingAction] = useState(false);
  const [togglingReminders, setTogglingReminders] = useState(false);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [listRes, upcomingRes, calRes] = await Promise.all([
        recurringTransactionService.list({
          page,
          per_page: 12,
          status: statusFilter,
          transaction_type: typeFilter,
          generation_mode: modeFilter,
          frequency: freqFilter,
        }),
        recurringTransactionService.getUpcoming({ days: 45 }),
        recurringTransactionService.getCalendar({
          start_date: calStart,
          end_date: calEnd,
          transaction_type: calTypeFilter,
          status: calStatusFilter,
        }),
      ]);
      setSchedules(listRes.items);
      setMeta(listRes.meta);
      setUpcomingData(upcomingRes);
      setCalendarData(calRes);
    } catch (err) {
      setErrorMsg(err.message || 'Unable to load recurring schedules.');
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, typeFilter, modeFilter, freqFilter, calStart, calEnd, calTypeFilter, calStatusFilter]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll, dataVersion]);

  const handlePauseResume = async (schedule) => {
    try {
      if (schedule.status === 'active') {
        await recurringTransactionService.pause(schedule.id);
        addToast({ type: 'info', title: 'Schedule paused', message: `"${schedule.title}" will not generate until resumed.` });
      } else {
        await recurringTransactionService.resume(schedule.id);
        addToast({ type: 'success', title: 'Schedule resumed', message: `"${schedule.title}" is active again.` });
      }
      await bumpDataVersionAndRefresh();
    } catch (err) {
      addToast({ type: 'error', title: 'Action failed', message: err.message });
    }
  };

  const confirmCancel = async () => {
    if (!cancelTarget) return;
    setProcessingAction(true);
    try {
      await recurringTransactionService.cancel(cancelTarget.id);
      await bumpDataVersionAndRefresh();
      addToast({
        type: 'info',
        title: 'Schedule cancelled',
        message: `"${cancelTarget.title}" future occurrences stopped; past ledger transactions remain intact.`,
      });
      setCancelTarget(null);
    } catch (err) {
      addToast({ type: 'error', title: 'Cancel failed', message: err.message });
    } finally {
      setProcessingAction(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setProcessingAction(true);
    try {
      await recurringTransactionService.remove(deleteTarget.id);
      await bumpDataVersionAndRefresh();
      addToast({
        type: 'success',
        title: 'Schedule deleted',
        message: `"${deleteTarget.title}" removed. Previously generated transactions remain in your ledger.`,
      });
      setDeleteTarget(null);
    } catch (err) {
      addToast({ type: 'error', title: 'Delete failed', message: err.message });
    } finally {
      setProcessingAction(false);
    }
  };

  const handleSkipOccurrence = async (item) => {
    try {
      await recurringTransactionService.skip(item.recurring_transaction_id, {
        scheduled_date: item.due_date,
      });
      await bumpDataVersionAndRefresh();
      addToast({
        type: 'info',
        title: 'Occurrence skipped',
        message: `Skipped ${item.title} for ${item.due_date}.`,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Skip failed', message: err.message });
    }
  };

  const handleToggleReminders = async (nextEnabled) => {
    setTogglingReminders(true);
    try {
      await toggleRecurringReminders(nextEnabled);
      addToast({
        type: 'info',
        title: nextEnabled ? 'Reminders enabled' : 'Reminders paused',
        message: nextEnabled
          ? 'In-app due reminders will appear ahead of scheduled bills & income.'
          : 'Upcoming recurring reminder notifications are paused.',
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: err.message });
    } finally {
      setTogglingReminders(false);
    }
  };

  const summary = meta.summary || {};
  const counts = upcomingData?.counts || {};
  const pendingList = upcomingData?.pending_confirmations || [];
  const upcomingList = upcomingData?.upcoming || [];
  const failedList = upcomingData?.failed_occurrences || [];
  const calendarEvents = calendarData?.events || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Recurring Transactions"
        description="Automate salaries, bills, EMIs, and subscriptions with zero-drift scheduling, manual confirmations, and reminders."
        actions={
          <>
            <Button variant="secondary" onClick={fetchAll} aria-label="Refresh recurring schedules">
              <RefreshCw size={15} />
              Refresh
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setEditingSchedule(null);
                setFormOpen(true);
              }}
            >
              <Plus size={16} />
              Add Recurring
            </Button>
          </>
        }
      />

      {errorMsg ? (
        <Card>
          <EmptyState
            icon={AlertCircle}
            title="Unable to load recurring transactions"
            description={errorMsg}
            action={
              <Button variant="primary" size="sm" onClick={fetchAll}>
                Retry
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          {/* Summary Strip */}
          <section className="grid-kpi-5">
            <StatCard
              label="Active Schedules"
              value={loading && !summary.active_count && summary.active_count !== 0 ? '—' : String(summary.active_count || 0)}
              icon={Repeat}
              accentTone="primary"
              footerText={`${summary.paused_count || 0} paused • ${summary.completed_count || 0} completed`}
            />
            <StatCard
              label="Monthly Recurring Outflow"
              value={formatCurrency(summary.monthly_recurring_expense || 0, preferences.currency)}
              icon={Clock}
              accentTone="error"
              footerText="Estimated monthly active expense"
            />
            <StatCard
              label="Monthly Recurring Inflow"
              value={formatCurrency(summary.monthly_recurring_income || 0, preferences.currency)}
              icon={Check}
              accentTone="success"
              footerText="Estimated monthly active income"
            />
            <StatCard
              label="Pending Confirmations"
              value={String(counts.pending_count || 0)}
              icon={Clock}
              accentTone={(counts.pending_count || 0) > 0 ? 'neutral' : 'success'}
              footerText="Manual mode awaiting approval"
            />
            <StatCard
              label="Overdue / Failed"
              value={String((counts.overdue_count || 0) + (counts.failed_count || 0))}
              icon={AlertCircle}
              accentTone={(counts.overdue_count || 0) + (counts.failed_count || 0) > 0 ? 'error' : 'success'}
              footerText={`${counts.failed_count || 0} worker retry queue`}
            />
          </section>

          {/* Navigation Tabs */}
          <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
            {[
              { id: 'schedules', label: 'All Schedules', icon: Repeat },
              {
                id: 'pending',
                label: `Pending & Upcoming (${counts.pending_count || 0})`,
                icon: Clock,
              },
              { id: 'calendar', label: 'Payment Calendar', icon: Calendar },
              { id: 'reminders', label: `Reminders (${unreadReminderCount || 0})`, icon: Bell },
            ].map(({ id, label, icon: Icon }) => (
              <Button
                key={id}
                variant={activeTab === id ? 'primary' : 'secondary'}
                size="sm"
                onClick={() => setActiveTab(id)}
              >
                <Icon size={15} />
                {label}
              </Button>
            ))}
          </div>

          {/* TAB 1: SCHEDULES */}
          {activeTab === 'schedules' && (
            <>
              <Card>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))',
                    gap: 'var(--space-3)',
                  }}
                >
                  <Select
                    label="Status"
                    placeholder="All Statuses"
                    value={statusFilter}
                    onChange={(e) => {
                      setStatusFilter(e.target.value);
                      setPage(1);
                    }}
                    options={[
                      { value: 'active', label: 'Active' },
                      { value: 'paused', label: 'Paused' },
                      { value: 'cancelled', label: 'Cancelled' },
                      { value: 'completed', label: 'Completed' },
                    ]}
                  />
                  <Select
                    label="Type"
                    placeholder="All Types"
                    value={typeFilter}
                    onChange={(e) => {
                      setTypeFilter(e.target.value);
                      setPage(1);
                    }}
                    options={TRANSACTION_TYPES}
                  />
                  <Select
                    label="Generation Mode"
                    placeholder="All Modes"
                    value={modeFilter}
                    onChange={(e) => {
                      setModeFilter(e.target.value);
                      setPage(1);
                    }}
                    options={[
                      { value: 'auto', label: 'Automatic' },
                      { value: 'manual', label: 'Manual Confirmation' },
                    ]}
                  />
                  <Select
                    label="Frequency"
                    placeholder="All Frequencies"
                    value={freqFilter}
                    onChange={(e) => {
                      setFreqFilter(e.target.value);
                      setPage(1);
                    }}
                    options={RECURRENCE_FREQUENCIES}
                  />
                </div>
              </Card>

              <Card>
                {loading && schedules.length === 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                    <Skeleton width="100%" height={48} />
                    <Skeleton width="100%" height={48} />
                  </div>
                ) : schedules.length === 0 ? (
                  <EmptyState
                    icon={Repeat}
                    title="No recurring schedules found"
                    description="Create a recurring expense (rent, EMI, bills) or recurring income (salary) schedule to automate tracking."
                    action={
                      <Button
                        variant="primary"
                        onClick={() => {
                          setEditingSchedule(null);
                          setFormOpen(true);
                        }}
                      >
                        <Plus size={16} /> Add Recurring Schedule
                      </Button>
                    }
                  />
                ) : (
                  <>
                    <div className="ft-table-wrap desktop-only">
                      <table className="ft-table">
                        <thead>
                          <tr>
                            <th>Schedule</th>
                            <th>Cadence</th>
                            <th>Next Due</th>
                            <th>Mode</th>
                            <th>Status</th>
                            <th style={{ textAlign: 'right' }}>Amount</th>
                            <th style={{ textAlign: 'right' }}>Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {schedules.map((s) => {
                            const st = STATUS_BADGE[s.status] || STATUS_BADGE.active;
                            const isIncome = s.transaction_type === 'income';
                            const cat = s.category || { name: 'Category', icon: 'circle-dot', color: '#64748B' };
                            return (
                              <tr key={s.id}>
                                <td>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                                    <span
                                      style={{
                                        width: 30,
                                        height: 30,
                                        borderRadius: 'var(--radius-sm)',
                                        backgroundColor: `${cat.color}1A`,
                                        color: cat.color,
                                        display: 'inline-flex',
                                        alignItems: 'center',
                                        justifyContent: 'center',
                                      }}
                                    >
                                      <CategoryIcon name={cat.icon} size={15} />
                                    </span>
                                    <div>
                                      <div style={{ fontWeight: 600 }}>{s.title}</div>
                                      <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                                        {cat.name} • {getPaymentMethodLabel(s.payment_method)} ({getChannelLabel(s.transaction_channel)})
                                      </div>
                                    </div>
                                  </div>
                                </td>
                                <td style={{ fontSize: 'var(--text-sm)' }}>
                                  {getFrequencyLabel(s.recurrence_frequency, s.recurrence_interval, s.recurrence_unit)}
                                </td>
                                <td className="tabular-nums" style={{ fontSize: 'var(--text-sm)' }}>
                                  {s.next_due_date ? formatDate(s.next_due_date, preferences.dateFormat) : '—'}
                                </td>
                                <td>
                                  <Badge variant={s.generation_mode === 'auto' ? 'info' : 'neutral'}>
                                    {s.generation_mode === 'auto' ? 'Auto' : 'Manual'}
                                  </Badge>
                                </td>
                                <td>
                                  <Badge variant={st.variant}>{st.label}</Badge>
                                </td>
                                <td
                                  className="tabular-nums"
                                  style={{
                                    textAlign: 'right',
                                    fontWeight: 700,
                                    color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                                  }}
                                >
                                  {formatCurrency(s.amount, preferences.currency, { showSign: isIncome })}
                                </td>
                                <td style={{ textAlign: 'right' }}>
                                  <div style={{ display: 'inline-flex', gap: 2 }}>
                                    <Button
                                      variant="ghost"
                                      iconOnly
                                      onClick={() => setHistorySchedule(s)}
                                      title="Occurrence history"
                                      aria-label={`View history for ${s.title}`}
                                    >
                                      <History size={15} />
                                    </Button>
                                    {(s.status === 'active' || s.status === 'paused') && (
                                      <Button
                                        variant="ghost"
                                        iconOnly
                                        onClick={() => handlePauseResume(s)}
                                        title={s.status === 'active' ? 'Pause' : 'Resume'}
                                        aria-label={s.status === 'active' ? `Pause ${s.title}` : `Resume ${s.title}`}
                                      >
                                        {s.status === 'active' ? <Pause size={15} /> : <Play size={15} />}
                                      </Button>
                                    )}
                                    <Button
                                      variant="ghost"
                                      iconOnly
                                      onClick={() => {
                                        setEditingSchedule(s);
                                        setFormOpen(true);
                                      }}
                                      title="Edit"
                                      aria-label={`Edit ${s.title}`}
                                    >
                                      <Pencil size={15} />
                                    </Button>
                                    {s.status !== 'cancelled' && s.status !== 'completed' && (
                                      <Button
                                        variant="ghost"
                                        iconOnly
                                        onClick={() => setCancelTarget(s)}
                                        title="Cancel schedule"
                                        aria-label={`Cancel ${s.title}`}
                                      >
                                        <XCircle size={15} />
                                      </Button>
                                    )}
                                    <Button
                                      variant="ghost"
                                      iconOnly
                                      onClick={() => setDeleteTarget(s)}
                                      title="Delete schedule"
                                      aria-label={`Delete ${s.title}`}
                                      style={{ color: 'var(--color-error)' }}
                                    >
                                      <Trash2 size={15} />
                                    </Button>
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {/* Mobile Cards */}
                    <div className="mobile-only" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                      {schedules.map((s) => {
                        const st = STATUS_BADGE[s.status] || STATUS_BADGE.active;
                        const isIncome = s.transaction_type === 'income';
                        return (
                          <div
                            key={s.id}
                            style={{
                              padding: 'var(--space-3)',
                              border: '1px solid var(--border-default)',
                              borderRadius: 'var(--radius-md)',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: 8,
                            }}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                              <div>
                                <div style={{ fontWeight: 600 }}>{s.title}</div>
                                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                                  {getFrequencyLabel(s.recurrence_frequency, s.recurrence_interval, s.recurrence_unit)} • Next:{' '}
                                  {s.next_due_date ? formatDate(s.next_due_date, preferences.dateFormat) : '—'}
                                </div>
                              </div>
                              <strong
                                className="tabular-nums"
                                style={{ color: isIncome ? 'var(--color-success)' : 'var(--text-primary)' }}
                              >
                                {formatCurrency(s.amount, preferences.currency, { showSign: isIncome })}
                              </strong>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <div style={{ display: 'flex', gap: 6 }}>
                                <Badge variant={st.variant}>{st.label}</Badge>
                                <Badge variant="neutral">{s.generation_mode}</Badge>
                              </div>
                              <div style={{ display: 'flex', gap: 4 }}>
                                <Button variant="ghost" size="sm" onClick={() => setHistorySchedule(s)}>
                                  History
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setEditingSchedule(s);
                                    setFormOpen(true);
                                  }}
                                >
                                  Edit
                                </Button>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    <Pagination
                      page={meta.page}
                      totalPages={meta.total_pages}
                      totalItems={meta.total}
                      pageSize={meta.per_page}
                      onPageChange={setPage}
                    />
                  </>
                )}
              </Card>
            </>
          )}

          {/* TAB 2: PENDING & UPCOMING */}
          {activeTab === 'pending' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
              <Card
                title="Pending Manual Confirmations"
                subtitle="Approve, customize, postpone, or skip due manual occurrences before adding to your ledger"
              >
                {pendingList.length === 0 ? (
                  <EmptyState
                    icon={Check}
                    title="No pending confirmations"
                    description="All due manual recurring transactions have been confirmed, skipped, or postponed."
                  />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                    {pendingList.map((item) => (
                      <div
                        key={`${item.recurring_transaction_id}-${item.due_date}`}
                        style={{
                          padding: 'var(--space-4)',
                          borderRadius: 'var(--radius-md)',
                          border: '1px solid var(--border-default)',
                          backgroundColor: 'var(--bg-canvas)',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: 12,
                          flexWrap: 'wrap',
                        }}
                      >
                        <div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <strong>{item.title}</strong>
                            <Badge variant={item.is_overdue ? 'error' : 'warning'}>
                              {item.is_overdue ? 'Overdue' : 'Due Today'}
                            </Badge>
                          </div>
                          <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 3 }}>
                            Scheduled: {formatDate(item.due_date, preferences.dateFormat)} •{' '}
                            <strong style={{ color: 'var(--text-primary)' }}>
                              {formatCurrency(item.amount, preferences.currency)}
                            </strong>
                          </div>
                        </div>

                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                          <Button variant="primary" size="sm" onClick={() => setConfirmModalItem(item)}>
                            <Check size={14} /> Confirm / Edit
                          </Button>
                          <Button variant="secondary" size="sm" onClick={() => handleSkipOccurrence(item)}>
                            <SkipForward size={14} /> Skip
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              {failedList.length > 0 && (
                <Card title="Failed Automated Occurrences" subtitle="Scheduled for exponential-backoff retry by the worker">
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {failedList.map((f) => (
                      <div
                        key={f.id}
                        style={{
                          padding: '10px 12px',
                          borderRadius: 'var(--radius-md)',
                          backgroundColor: 'var(--color-error-bg)',
                          color: 'var(--color-error)',
                          fontSize: 'var(--text-sm)',
                        }}
                      >
                        <strong>Scheduled {f.scheduled_date}</strong> — {f.error_message || 'Processing failed'} (Attempt {f.attempt_count})
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              <Card title="Upcoming Scheduled Moves (Next 45 Days)" subtitle="Projected upcoming dates across active schedules">
                {upcomingList.length === 0 ? (
                  <EmptyState title="Nothing upcoming in the next 45 days" description="No active schedules fall inside the next 45-day window." />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {upcomingList.map((u) => (
                      <div
                        key={`${u.recurring_transaction_id}-${u.due_date}`}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          padding: '10px 12px',
                          borderRadius: 'var(--radius-md)',
                          border: '1px solid var(--border-default)',
                        }}
                      >
                        <div>
                          <div style={{ fontWeight: 600 }}>{u.title}</div>
                          <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                            {formatDate(u.due_date, preferences.dateFormat)} • In {u.days_until_due} day(s) • {u.generation_mode}
                          </div>
                        </div>
                        <strong className="tabular-nums">{formatCurrency(u.amount, preferences.currency)}</strong>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}

          {/* TAB 3: UPCOMING PAYMENT CALENDAR */}
          {activeTab === 'calendar' && (
            <>
              <Card>
                <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', alignItems: 'flex-end' }}>
                  <div style={{ width: 165 }}>
                    <Input label="From Date" type="date" value={calStart} onChange={(e) => setCalStart(e.target.value)} />
                  </div>
                  <div style={{ width: 165 }}>
                    <Input label="To Date" type="date" value={calEnd} onChange={(e) => setCalEnd(e.target.value)} />
                  </div>
                  <div style={{ width: 160 }}>
                    <Select
                      label="Type"
                      value={calTypeFilter}
                      onChange={(e) => setCalTypeFilter(e.target.value)}
                      options={[
                        { value: 'all', label: 'All Types' },
                        { value: 'income', label: 'Income' },
                        { value: 'expense', label: 'Expenses' },
                      ]}
                    />
                  </div>
                  <div style={{ width: 165 }}>
                    <Select
                      label="Status"
                      value={calStatusFilter}
                      onChange={(e) => setCalStatusFilter(e.target.value)}
                      options={[
                        { value: 'all', label: 'All Statuses' },
                        { value: 'upcoming', label: 'Upcoming' },
                        { value: 'overdue', label: 'Overdue' },
                        { value: 'completed', label: 'Completed' },
                      ]}
                    />
                  </div>
                </div>
              </Card>

              <Card title="Upcoming Payment Timeline" subtitle="Chronological calendar of upcoming, overdue, and completed occurrences">
                {calendarEvents.length === 0 ? (
                  <EmptyState
                    icon={Calendar}
                    title="No calendar events in range"
                    description="Adjust your calendar date range or filters to inspect scheduled payments."
                  />
                ) : (
                  <div className="ft-table-wrap">
                    <table className="ft-table">
                      <thead>
                        <tr>
                          <th>Due Date</th>
                          <th>Title</th>
                          <th>Category</th>
                          <th>Mode</th>
                          <th>Status</th>
                          <th style={{ textAlign: 'right' }}>Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {calendarEvents.map((ev) => {
                          const cb = CAL_BADGE[ev.calendar_status] || CAL_BADGE.upcoming;
                          const isIncome = ev.transaction_type === 'income';
                          return (
                            <tr key={ev.id}>
                              <td className="tabular-nums">{formatDate(ev.due_date, preferences.dateFormat)}</td>
                              <td style={{ fontWeight: 600 }}>{ev.title}</td>
                              <td>{ev.category?.name || 'Category'}</td>
                              <td>
                                <Badge variant="neutral">{ev.generation_mode}</Badge>
                              </td>
                              <td>
                                <Badge variant={cb.variant}>{cb.label}</Badge>
                              </td>
                              <td
                                className="tabular-nums"
                                style={{
                                  textAlign: 'right',
                                  fontWeight: 700,
                                  color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                                }}
                              >
                                {formatCurrency(ev.amount, preferences.currency, { showSign: isIncome })}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </>
          )}

          {/* TAB 4: IN-APP REMINDERS */}
          {activeTab === 'reminders' && (
            <Card
              title="In-App Recurring Payment Reminders"
              subtitle="Notifications triggered on due date or 1, 3, or 7 days ahead based on your schedule preferences"
              action={
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <Button
                    variant={recurringRemindersEnabled ? 'secondary' : 'ghost'}
                    size="sm"
                    disabled={togglingReminders}
                    onClick={() => handleToggleReminders(!recurringRemindersEnabled)}
                  >
                    {recurringRemindersEnabled ? <Bell size={14} /> : <BellOff size={14} />}
                    {recurringRemindersEnabled ? 'Reminders Enabled' : 'Reminders Paused'}
                  </Button>
                  {unreadReminderCount > 0 && (
                    <Button variant="ghost" size="sm" onClick={markAllRecurringRemindersRead}>
                      <CheckCheck size={14} /> Mark all read ({unreadReminderCount})
                    </Button>
                  )}
                </div>
              }
            >
              {recurringReminders.length === 0 ? (
                <EmptyState
                  icon={Bell}
                  title="No recurring reminders right now"
                  description="Reminders trigger cleanly without duplicates when an upcoming recurring payment enters your configured reminder window."
                />
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
                  {recurringReminders.map((r) => (
                    <div
                      key={r.id}
                      style={{
                        padding: '12px 14px',
                        borderRadius: 'var(--radius-md)',
                        border: '1px solid var(--border-default)',
                        backgroundColor: r.is_read ? 'var(--bg-surface)' : 'var(--color-primary-soft)',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'flex-start',
                        gap: 12,
                      }}
                    >
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <strong style={{ fontSize: 'var(--text-sm)' }}>{r.title}</strong>
                          {!r.is_read && <Badge variant="primary">Unread</Badge>}
                        </div>
                        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 2 }}>
                          {r.message}
                        </p>
                      </div>
                      {!r.is_read && (
                        <Button variant="ghost" size="sm" onClick={() => markRecurringReminderRead(r.id)}>
                          <Check size={14} /> Mark read
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}
        </>
      )}

      <RecurringFormModal
        open={formOpen}
        schedule={editingSchedule}
        onClose={() => {
          setFormOpen(false);
          setEditingSchedule(null);
        }}
      />

      <OccurrenceHistoryModal
        open={Boolean(historySchedule)}
        schedule={historySchedule}
        dateFormat={preferences.dateFormat}
        onClose={() => setHistorySchedule(null)}
      />

      <OccurrenceConfirmModal
        open={Boolean(confirmModalItem)}
        item={confirmModalItem}
        onClose={() => setConfirmModalItem(null)}
      />

      <ConfirmDialog
        open={Boolean(cancelTarget)}
        onClose={() => !processingAction && setCancelTarget(null)}
        onConfirm={confirmCancel}
        title="Cancel Recurring Schedule"
        message={
          cancelTarget
            ? `Cancel "${cancelTarget.title}"? Future transaction generation will stop, while all past transactions remain in your ledger.`
            : ''
        }
        confirmLabel={processingAction ? 'Cancelling...' : 'Cancel Schedule'}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => !processingAction && setDeleteTarget(null)}
        onConfirm={confirmDelete}
        title="Delete Recurring Schedule"
        message={
          deleteTarget
            ? `Delete "${deleteTarget.title}"? Previously generated transactions in your ledger will NOT be deleted.`
            : ''
        }
        confirmLabel={processingAction ? 'Deleting...' : 'Delete'}
      />
    </div>
  );
}
