import React, { useEffect, useState } from 'react';
import {
  AreaChart,
  Area,
  ReferenceLine,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { AlertCircle } from 'lucide-react';
import { BUDGET_STATUS_META, budgetService } from '../../services/budgetService';
import { formatCurrency, formatDate } from '../../utils/formatters';
import { Badge, Button, EmptyState, Modal, Skeleton } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';

export function BudgetProgressModal({ open, budget, currency = 'INR', dateFormat = 'DD MMM YYYY', onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open || !budget?.id) return;
    let cancelled = false;
    setLoading(true);
    setError('');

    budgetService
      .getProgress(budget.id)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Unable to load budget progress.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open, budget?.id]);

  const activeBudget = data?.budget || budget;
  const statusMeta = BUDGET_STATUS_META[activeBudget?.status] || BUDGET_STATUS_META.healthy;
  const limitNum = Number(activeBudget?.amount || 0);
  const trendData = (data?.daily_trend || []).map((d) => ({
    ...d,
    cumulativeNum: Number(d.cumulative_spent || 0),
    dailyNum: Number(d.daily_spent || 0),
  }));

  return (
    <Modal
      open={open}
      onClose={onClose}
      size="lg"
      title={activeBudget ? `${activeBudget.scope_name} — Progress & Transactions` : 'Budget Progress'}
      subtitle={
        activeBudget
          ? `${formatDate(activeBudget.start_date, dateFormat)} to ${formatDate(activeBudget.end_date, dateFormat)}`
          : ''
      }
      footer={
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      }
    >
      {loading ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <Skeleton width="100%" height={220} />
          <Skeleton width="100%" height={80} />
        </div>
      ) : error ? (
        <EmptyState icon={AlertCircle} title="Failed to load progress" description={error} />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
          {activeBudget && (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
                gap: 'var(--space-3)',
                padding: 'var(--space-4)',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-default)',
                backgroundColor: 'var(--bg-canvas)',
              }}
            >
              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Limit</div>
                <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-md)' }}>
                  {formatCurrency(activeBudget.amount, currency)}
                </div>
              </div>
              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Spent</div>
                <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-md)' }}>
                  {formatCurrency(activeBudget.spent_amount, currency)}
                </div>
              </div>
              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Remaining</div>
                <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-md)' }}>
                  {formatCurrency(activeBudget.remaining_amount, currency)}
                </div>
              </div>
              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Status</div>
                <Badge variant={statusMeta.variant}>
                  {statusMeta.label} ({activeBudget.utilization_pct}%)
                </Badge>
              </div>
            </div>
          )}

          {trendData.length > 0 && (
            <div>
              <h4 style={{ fontSize: 'var(--text-sm)', fontWeight: 600, marginBottom: 8 }}>
                Cumulative Spending vs Limit
              </h4>
              <div style={{ width: '100%', height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                    <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis
                      tickFormatter={(v) => formatCurrency(v, currency, { compact: true })}
                      tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={58}
                    />
                    <Tooltip content={<ChartTooltip currency={currency} />} />
                    <ReferenceLine
                      y={limitNum}
                      stroke="#DC2626"
                      strokeDasharray="4 4"
                      label={{ value: 'Limit', fill: '#DC2626', fontSize: 11, position: 'insideTopRight' }}
                    />
                    <Area
                      type="monotone"
                      dataKey="cumulativeNum"
                      name="Cumulative Spent"
                      stroke="#0F766E"
                      fill="#0F766E"
                      fillOpacity={0.14}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div>
            <h4 style={{ fontSize: 'var(--text-sm)', fontWeight: 600, marginBottom: 8 }}>
              Matching Expense Transactions ({data?.transactions?.length || 0})
            </h4>
            {!data?.transactions || data.transactions.length === 0 ? (
              <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)', padding: '8px 0' }}>
                No expense transactions recorded in this budget window yet.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 220, overflowY: 'auto' }}>
                {data.transactions.map((txn) => (
                  <div
                    key={txn.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      padding: '8px 10px',
                      borderRadius: 'var(--radius-sm)',
                      border: '1px solid var(--border-default)',
                      fontSize: 'var(--text-sm)',
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 500 }}>{txn.title}</div>
                      <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                        {formatDate(txn.transaction_date, dateFormat)} • {txn.category?.name || 'Category'}
                      </div>
                    </div>
                    <strong className="tabular-nums">{formatCurrency(txn.amount, currency)}</strong>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
