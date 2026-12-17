import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TrendingDown, TrendingUp, Activity } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';
import { formatCurrency } from '../../utils/formatters';

export function SpendingPatternCard({ data, currency = 'INR', loading = false, onSelectCategory }) {
  if (loading && !data) {
    return (
      <Card title="Spending Overview & Pattern Detection">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <Skeleton height={64} />
          <Skeleton height={210} />
        </div>
      </Card>
    );
  }

  if (!data || data.insufficient_data) {
    return (
      <Card title="Spending Overview & Pattern Detection">
        <EmptyState
          icon={Activity}
          title="Insufficient spending history"
          description="Record expenses in this date range to analyse category trends, payment instruments, and weekday patterns."
        />
      </Card>
    );
  }

  const m = data.metrics || {};
  const patterns = data.patterns || [];
  const categoryTrends = data.category_trends || [];
  const weekdayData = data.weekday_breakdown || [];
  const pmSummary = (data.payment_method_summary || []).filter((p) => p.total_count > 0);
  const channels = data.channel_comparison || {};

  return (
    <Card
      title="Spending Overview & Pattern Detection"
      subtitle="Computed from verified category, weekday, payment method, and channel records"
      action={<Badge variant="primary">{m.consistency_label || 'Verified Patterns'}</Badge>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
        {/* Daily / Weekly / Weekday KPI Summary */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
            gap: 'var(--space-3)',
          }}
        >
          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Average Daily Spending</div>
            <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)', marginTop: 2 }}>
              {formatCurrency(m.average_daily_spending, currency)}
            </div>
          </div>
          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Average Weekly Spending</div>
            <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)', marginTop: 2 }}>
              {formatCurrency(m.average_weekly_spending, currency)}
            </div>
          </div>
          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Highest Spending Weekday</div>
            <div style={{ fontWeight: 700, fontSize: 'var(--text-lg)', marginTop: 2 }}>
              {m.highest_spending_weekday || 'Needs 14+ days & 10+ txns'}
            </div>
          </div>
          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Online vs Offline Share</div>
            <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-sm)', marginTop: 4 }}>
              Online {channels.online?.expense_percentage ?? 0}% • Offline {channels.offline?.expense_percentage ?? 0}%
            </div>
          </div>
        </div>

        {/* Pattern Highlights */}
        {patterns.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
            {patterns.slice(0, 4).map((p) => (
              <div
                key={p.dedup_key}
                style={{
                  padding: '10px 12px',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid var(--border-subtle)',
                  backgroundColor: 'var(--bg-canvas)',
                }}
              >
                <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>{p.title}</div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 2 }}>{p.description}</div>
              </div>
            ))}
          </div>
        )}

        {/* Weekday Chart + Category Trends */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))',
            gap: 'var(--space-5)',
          }}
        >
          <div>
            <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)', marginBottom: 8 }}>Weekday Spending Pattern</div>
            <div style={{ width: '100%', height: 210 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={weekdayData} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                  <XAxis dataKey="short_label" tick={{ fontSize: 11, fill: 'var(--text-muted)' }} />
                  <YAxis tick={{ fontSize: 11, fill: 'var(--text-muted)' }} />
                  <Tooltip
                    formatter={(val) => [formatCurrency(val, currency), 'Spent']}
                    labelFormatter={(lbl) => `Day: ${lbl}`}
                  />
                  <Bar dataKey="total_amount" fill="#0F766E" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div>
            <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)', marginBottom: 8 }}>Category Period Shifts &amp; Methods</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {categoryTrends.slice(0, 4).map((ct) => (
                <button
                  key={ct.category_id}
                  type="button"
                  onClick={() => onSelectCategory?.(ct.category_id)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    padding: '8px 10px',
                    borderRadius: 'var(--radius-sm)',
                    border: '1px solid var(--border-subtle)',
                    backgroundColor: 'var(--bg-surface)',
                    cursor: 'pointer',
                    textAlign: 'left',
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
                      {ct.name} ({ct.share_pct}%)
                    </div>
                    <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                      {formatCurrency(ct.current_amount, currency)} vs {formatCurrency(ct.previous_amount, currency)}
                    </div>
                  </div>
                  {ct.change_pct !== null ? (
                    <Badge variant={ct.change_pct > 0 ? 'warning' : 'success'}>
                      {ct.change_pct > 0 ? <TrendingUp size={12} /> : <TrendingDown size={12} />}{' '}
                      {ct.change_pct > 0 ? `+${ct.change_pct}%` : `${ct.change_pct}%`}
                    </Badge>
                  ) : (
                    <Badge variant="neutral">New</Badge>
                  )}
                </button>
              ))}

              {pmSummary.length > 0 && (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
                  {pmSummary.slice(0, 4).map((pm) => (
                    <Badge key={pm.payment_method} variant="neutral">
                      {pm.label}: {pm.count_share_pct}%
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}
