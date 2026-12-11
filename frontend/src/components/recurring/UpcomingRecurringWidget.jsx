import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CalendarClock, Check, Plus } from 'lucide-react';
import { recurringTransactionService } from '../../services/recurringTransactionService';
import { useToast } from '../../hooks/useToast';
import { formatCurrency, formatDate } from '../../utils/formatters';
import { Badge, Button, Card, EmptyState, Skeleton } from '../common';

export function UpcomingRecurringWidget({
  dataVersion = 0,
  currency = 'INR',
  dateFormat = 'DD MMM YYYY',
  onUpdated,
}) {
  const { addToast } = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [confirmingId, setConfirmingId] = useState('');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setUnavailable(false);
    recurringTransactionService
      .getUpcoming({ days: 30 })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch(() => {
        if (!cancelled) setUnavailable(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [dataVersion]);

  if (unavailable) return null;

  const combined = [
    ...(data?.pending_confirmations || []).map((i) => ({ ...i, isPendingConfirm: true })),
    ...(data?.upcoming || []),
  ].slice(0, 5);

  const handleQuickConfirm = async (item) => {
    setConfirmingId(item.recurring_transaction_id);
    try {
      await recurringTransactionService.confirm(item.recurring_transaction_id, {
        scheduled_date: item.due_date,
      });
      addToast({
        type: 'success',
        title: 'Transaction confirmed',
        message: `"${item.title}" recorded in ledger.`,
      });
      onUpdated?.();
    } catch (err) {
      addToast({ type: 'error', title: 'Confirm failed', message: err.message });
    } finally {
      setConfirmingId('');
    }
  };

  return (
    <Card
      title="Upcoming Recurring Payments"
      subtitle="Scheduled bills, subscriptions, and recurring income in the next 30 days"
      action={
        <Link to="/recurring">
          <Button variant="ghost" size="sm">
            Manage Schedules <ArrowRight size={14} />
          </Button>
        </Link>
      }
    >
      {loading && !data ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Skeleton width="100%" height={40} />
          <Skeleton width="90%" height={40} />
        </div>
      ) : combined.length === 0 ? (
        <EmptyState
          icon={CalendarClock}
          title="No upcoming recurring moves"
          description="Set up rent, EMIs, subscriptions, or salary schedules to track due dates automatically."
          action={
            <Link to="/recurring">
              <Button variant="primary" size="sm">
                <Plus size={14} /> Add Schedule
              </Button>
            </Link>
          }
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {combined.map((item) => {
            const isIncome = item.transaction_type === 'income';
            return (
              <div
                key={`${item.recurring_transaction_id}-${item.due_date}`}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                  padding: '10px 12px',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid var(--border-default)',
                  backgroundColor: item.isPendingConfirm ? 'var(--color-warning-bg)' : 'var(--bg-canvas)',
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <span style={{ fontWeight: 600, fontSize: 'var(--text-sm)' }}>{item.title}</span>
                    {item.is_overdue ? (
                      <Badge variant="error">Overdue</Badge>
                    ) : item.is_due_today ? (
                      <Badge variant="warning">Due Today</Badge>
                    ) : (
                      <Badge variant="neutral">In {item.days_until_due}d</Badge>
                    )}
                  </div>
                  <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 2 }}>
                    {formatDate(item.due_date, dateFormat)} • {item.category?.name || 'Category'} •{' '}
                    {item.generation_mode === 'manual' ? 'Manual confirmation' : 'Auto'}
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <strong
                    className="tabular-nums"
                    style={{
                      fontSize: 'var(--text-sm)',
                      color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                    }}
                  >
                    {formatCurrency(item.amount, currency, { showSign: isIncome })}
                  </strong>
                  {item.isPendingConfirm && (
                    <Button
                      variant="primary"
                      size="sm"
                      disabled={confirmingId === item.recurring_transaction_id}
                      onClick={() => handleQuickConfirm(item)}
                    >
                      <Check size={14} /> Confirm
                    </Button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
