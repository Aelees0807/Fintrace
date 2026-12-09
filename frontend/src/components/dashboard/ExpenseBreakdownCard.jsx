import React from 'react';
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts';
import { PieChart as PieIcon } from 'lucide-react';
import { Card, EmptyState } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';
import { formatCurrency, formatMonthLabel } from '../../utils/formatters';

export function ExpenseBreakdownCard({ breakdown, activeMonth, totalExpenses, currency }) {
  return (
    <Card
      title="Expense Breakdown"
      subtitle={`Category share for ${formatMonthLabel(activeMonth)}`}
    >
      {breakdown.length === 0 ? (
        <EmptyState
          icon={PieIcon}
          title="No expenses in this period"
          description="Record an expense transaction to visualize category spending."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div style={{ width: '100%', height: 210, position: 'relative' }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={breakdown}
                  dataKey="amount"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={58}
                  outerRadius={86}
                  paddingAngle={2}
                >
                  {breakdown.map((entry) => (
                    <Cell key={entry.categoryId} fill={entry.color} stroke="var(--bg-surface)" strokeWidth={2} />
                  ))}
                </Pie>
                <Tooltip content={<ChartTooltip currency={currency} />} />
              </PieChart>
            </ResponsiveContainer>
            <div
              style={{
                position: 'absolute',
                inset: 0,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                pointerEvents: 'none',
              }}
            >
              <span style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Total Spend</span>
              <span className="tabular-nums" style={{ fontSize: 'var(--text-md)', fontWeight: 700, color: 'var(--text-primary)' }}>
                {formatCurrency(totalExpenses, currency, { compact: true })}
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {breakdown.slice(0, 6).map((item) => (
              <div key={item.categoryId} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 'var(--text-sm)' }}>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, color: 'var(--text-primary)', fontWeight: 500 }}>
                    <span
                      style={{
                        width: 9,
                        height: 9,
                        borderRadius: 'var(--radius-full)',
                        backgroundColor: item.color,
                      }}
                    />
                    {item.name}
                  </span>
                  <span className="tabular-nums" style={{ color: 'var(--text-secondary)' }}>
                    <strong style={{ color: 'var(--text-primary)' }}>{formatCurrency(item.amount, currency)}</strong>{' '}
                    <span style={{ fontSize: 'var(--text-xs)' }}>({item.percentage}%)</span>
                  </span>
                </div>
                <div
                  style={{
                    height: 5,
                    width: '100%',
                    borderRadius: 'var(--radius-full)',
                    backgroundColor: 'var(--bg-subtle)',
                    overflow: 'hidden',
                  }}
                >
                  <div
                    style={{
                      width: `${Math.min(100, item.percentage)}%`,
                      height: '100%',
                      backgroundColor: item.color,
                      borderRadius: 'var(--radius-full)',
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
