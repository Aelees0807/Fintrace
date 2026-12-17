import React from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { PiggyBank } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';
import { formatCurrency } from '../../utils/formatters';

export function SavingsInsightCard({ data, currency = 'INR', loading = false }) {
  if (loading && !data) {
    return (
      <Card title="Savings & Financial Habits">
        <Skeleton height={220} />
      </Card>
    );
  }

  if (!data || data.insufficient_data) {
    return (
      <Card title="Savings & Financial Habits">
        <EmptyState
          icon={PiggyBank}
          title="Insufficient cashflow history"
          description="Add income and expense entries to track savings rate, consistency, and recurring expense burden."
        />
      </Card>
    );
  }

  const m = data.metrics || {};
  const series = data.monthly_savings_series || [];
  const observations = data.observations || [];

  return (
    <Card
      title="Savings & Financial Habits"
      subtitle={data.disclaimer}
      action={
        <Badge variant={m.negative_savings ? 'error' : m.zero_income ? 'neutral' : 'success'}>
          {m.zero_income
            ? 'Zero Income in Period'
            : m.negative_savings
              ? 'Deficit Cashflow'
              : `Savings Rate: ${m.savings_rate}%`}
        </Badge>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
            gap: 'var(--space-3)',
          }}
        >
          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Net Period Savings</div>
            <div
              className="tabular-nums"
              style={{
                fontWeight: 700,
                fontSize: 'var(--text-lg)',
                color: m.negative_savings ? 'var(--color-error)' : 'var(--color-success)',
              }}
            >
              {formatCurrency(m.net_savings, currency)}
            </div>
          </div>

          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Expense-to-Income Ratio</div>
            <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)' }}>
              {m.expense_to_income_ratio !== null ? `${m.expense_to_income_ratio}%` : 'N/A (Zero income)'}
            </div>
          </div>

          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Savings Consistency</div>
            <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)' }}>
              {m.savings_consistency_pct}%
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
              {m.positive_savings_months}/{m.active_months_analyzed} positive months
            </div>
          </div>

          <div style={{ padding: '12px', borderRadius: 'var(--radius-md)', backgroundColor: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Recurring Expense Burden</div>
            <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-lg)' }}>
              {m.recurring_burden_pct}%
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
              Est. {formatCurrency(m.monthly_recurring_commitment, currency)}/mo
            </div>
          </div>
        </div>

        {observations.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {observations.map((obs) => (
              <div
                key={obs.dedup_key}
                style={{
                  padding: '10px 12px',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--border-subtle)',
                  backgroundColor: 'var(--bg-canvas)',
                  fontSize: 'var(--text-sm)',
                }}
              >
                <strong>{obs.title}</strong>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 2 }}>
                  {obs.description}
                </div>
              </div>
            ))}
          </div>
        )}

        {series.length > 0 && (
          <div style={{ width: '100%', height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: 'var(--text-muted)' }} />
                <YAxis tick={{ fontSize: 11, fill: 'var(--text-muted)' }} />
                <Tooltip formatter={(val, name) => [formatCurrency(val, currency), name]} />
                <Area type="monotone" dataKey="income" name="Income" stroke="#16A34A" fill="#16A34A" fillOpacity={0.12} />
                <Area type="monotone" dataKey="expenses" name="Expenses" stroke="#DC2626" fill="#DC2626" fillOpacity={0.1} />
                <Area type="monotone" dataKey="savings" name="Net Savings" stroke="#0F766E" fill="#0F766E" fillOpacity={0.18} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </Card>
  );
}
