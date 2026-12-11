import React from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { CreditCard, Globe, Store } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';
import { formatCurrency } from '../../utils/formatters';

export function PaymentMethodAnalysisCard({ data, currency = 'INR', loading = false }) {
  const methods = data?.methods || [];
  const hasData = Boolean(data?.has_data);

  const chartData = methods.map((m) => ({
    label: m.label,
    expenses: Number(m.expenses) || 0,
    income: Number(m.income) || 0,
    totalVolume: Number(m.total_volume) || 0,
    count: m.transaction_count || 0,
  }));

  return (
    <Card
      title="Payment Method Analysis"
      subtitle="Total amount & transaction count across all 7 payment methods"
    >
      {loading && !data ? (
        <Skeleton width="100%" height={280} />
      ) : !hasData ? (
        <EmptyState
          icon={CreditCard}
          title="No payment activity in this period"
          description="Transactions across UPI, Cash, Cards, Net Banking, or Bank Transfer will appear here."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis
                  tickFormatter={(v) => formatCurrency(v, currency, { compact: true })}
                  tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  width={60}
                />
                <Tooltip content={<ChartTooltip currency={currency} />} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="expenses" name="Expenses" fill="#0F766E" radius={[4, 4, 0, 0]} maxBarSize={26} />
                <Bar dataKey="income" name="Income" fill="#64748B" radius={[4, 4, 0, 0]} maxBarSize={26} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
              gap: 'var(--space-2)',
            }}
          >
            {methods.map((m) => (
              <div
                key={m.payment_method}
                style={{
                  padding: '10px 12px',
                  border: '1px solid var(--border-default)',
                  borderRadius: 'var(--radius-md)',
                  backgroundColor: 'var(--bg-canvas)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 8,
                }}
              >
                <div>
                  <div style={{ fontSize: 'var(--text-sm)', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {m.label}
                  </div>
                  <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                    {m.transaction_count} txn{m.transaction_count === 1 ? '' : 's'}
                  </div>
                </div>
                <div className="tabular-nums" style={{ textAlign: 'right' }}>
                  <div style={{ fontSize: 'var(--text-sm)', fontWeight: 700, color: 'var(--text-primary)' }}>
                    {formatCurrency(m.total_volume, currency)}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                    Spend {m.expense_share_pct}%
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

export function ChannelAnalysisCard({ data, currency = 'INR', loading = false }) {
  const online = data?.channels?.online;
  const offline = data?.channels?.offline;
  const hasData = Boolean(data?.has_data);

  const chartData = hasData
    ? [
        {
          channel: 'Online',
          expenses: Number(online?.expenses) || 0,
          income: Number(online?.income) || 0,
        },
        {
          channel: 'Offline',
          expenses: Number(offline?.expenses) || 0,
          income: Number(offline?.income) || 0,
        },
      ]
    : [];

  return (
    <Card
      title="Online vs. Offline Analysis"
      subtitle="Computed strictly from stored transaction_channel records"
    >
      {loading && !data ? (
        <Skeleton width="100%" height={240} />
      ) : !hasData ? (
        <EmptyState
          icon={Globe}
          title="No channel distribution yet"
          description="Online and Offline spending distribution will appear once transactions exist in this range."
        />
      ) : (
        <div className="grid-2-col" style={{ alignItems: 'center' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            {[
              {
                key: 'online',
                label: 'Online Channel',
                item: online,
                icon: Globe,
                toneBg: 'var(--color-info-bg)',
                toneColor: 'var(--color-info)',
              },
              {
                key: 'offline',
                label: 'Offline Channel',
                item: offline,
                icon: Store,
                toneBg: 'var(--color-warning-bg)',
                toneColor: 'var(--color-warning)',
              },
            ].map((row) => {
              const Icon = row.icon;
              return (
                <div
                  key={row.key}
                  style={{
                    padding: 'var(--space-4)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-md)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 10,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                      <span
                        style={{
                          width: 38,
                          height: 38,
                          borderRadius: 'var(--radius-md)',
                          backgroundColor: row.toneBg,
                          color: row.toneColor,
                          display: 'inline-flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                        }}
                      >
                        <Icon size={18} aria-hidden="true" />
                      </span>
                      <div>
                        <div style={{ fontWeight: 600 }}>{row.label}</div>
                        <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                          {row.item?.transaction_count || 0} total txns ({row.item?.expense_count || 0} spend)
                        </div>
                      </div>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)' }}>
                        {formatCurrency(row.item?.expenses || 0, currency)}
                      </div>
                      <Badge variant="neutral" className="tabular-nums">
                        {row.item?.expense_percentage || '0.00'}% of spend
                      </Badge>
                    </div>
                  </div>
                  <div
                    style={{
                      height: 6,
                      width: '100%',
                      borderRadius: 'var(--radius-full)',
                      backgroundColor: 'var(--bg-subtle)',
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        width: `${Math.min(100, Number(row.item?.expense_percentage || 0))}%`,
                        height: '100%',
                        backgroundColor: row.key === 'online' ? '#0F766E' : '#D97706',
                        borderRadius: 'var(--radius-full)',
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div style={{ width: '100%', height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                <XAxis dataKey="channel" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis
                  tickFormatter={(v) => formatCurrency(v, currency, { compact: true })}
                  tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  width={60}
                />
                <Tooltip content={<ChartTooltip currency={currency} />} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="expenses" name="Expenses" fill="#0F766E" radius={[5, 5, 0, 0]} maxBarSize={48} />
                <Bar dataKey="income" name="Income" fill="#64748B" radius={[5, 5, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </Card>
  );
}
