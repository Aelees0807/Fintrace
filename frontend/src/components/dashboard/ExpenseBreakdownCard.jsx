import React from 'react';
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts';
import { PieChart as PieIcon, ArrowUpRight } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';
import { formatCurrency } from '../../utils/formatters';

export function ExpenseBreakdownCard({
  breakdown = [],
  totalAmount = 0,
  totalCount = 0,
  currency = 'INR',
  type = 'expense',
  title,
  subtitle,
  loading = false,
  onSelectCategory,
}) {
  const isIncome = type === 'income';
  const resolvedTitle = title || (isIncome ? 'Income Category Breakdown' : 'Expense Category Breakdown');
  const resolvedSubtitle =
    subtitle ||
    (isIncome
      ? 'Click any category to filter matching income transactions'
      : 'Click any category to filter matching expense transactions');

  const chartData = breakdown.map((item) => ({
    ...item,
    amountNum: Number(item.amount) || 0,
    pctNum: Number(item.percentage) || 0,
  }));

  return (
    <Card
      title={resolvedTitle}
      subtitle={resolvedSubtitle}
      action={
        chartData.length > 0 && (
          <Badge variant="neutral" className="tabular-nums">
            {totalCount} txn{totalCount === 1 ? '' : 's'}
          </Badge>
        )
      }
    >
      {loading && chartData.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: '16px 0' }}>
          <Skeleton width="100%" height={200} />
          <Skeleton width="85%" height={18} />
          <Skeleton width="72%" height={18} />
        </div>
      ) : chartData.length === 0 ? (
        <EmptyState
          icon={PieIcon}
          title={isIncome ? 'No income in this period' : 'No expenses in this period'}
          description={
            isIncome
              ? 'Record an income transaction to visualize income sources.'
              : 'Record an expense transaction to visualize category spending.'
          }
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div style={{ width: '100%', height: 220, position: 'relative' }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  dataKey="amountNum"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={58}
                  outerRadius={88}
                  paddingAngle={2}
                  style={{ cursor: onSelectCategory ? 'pointer' : 'default' }}
                  onClick={(entry) => {
                    if (onSelectCategory && entry?.category_id) {
                      onSelectCategory(entry);
                    }
                  }}
                >
                  {chartData.map((entry) => (
                    <Cell
                      key={entry.category_id}
                      fill={entry.color || '#64748B'}
                      stroke="var(--bg-surface)"
                      strokeWidth={2}
                    />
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
              <span style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                {isIncome ? 'Total Income' : 'Total Spend'}
              </span>
              <span
                className="tabular-nums"
                style={{ fontSize: 'var(--text-md)', fontWeight: 700, color: 'var(--text-primary)' }}
              >
                {formatCurrency(totalAmount, currency, { compact: true })}
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {chartData.map((item) => {
              const interactive = Boolean(onSelectCategory);
              return (
                <button
                  key={item.category_id}
                  type="button"
                  disabled={!interactive}
                  onClick={() => interactive && onSelectCategory(item)}
                  style={{
                    width: '100%',
                    textAlign: 'left',
                    background: 'transparent',
                    border: '1px solid transparent',
                    borderRadius: 'var(--radius-md)',
                    padding: '6px 8px',
                    cursor: interactive ? 'pointer' : 'default',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 5,
                    transition: 'background-color var(--transition-fast), border-color var(--transition-fast)',
                  }}
                  onMouseEnter={(e) => {
                    if (interactive) {
                      e.currentTarget.style.backgroundColor = 'var(--bg-canvas)';
                      e.currentTarget.style.borderColor = 'var(--border-default)';
                    }
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.backgroundColor = 'transparent';
                    e.currentTarget.style.borderColor = 'transparent';
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 8,
                      fontSize: 'var(--text-sm)',
                    }}
                  >
                    <span
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: 8,
                        color: 'var(--text-primary)',
                        fontWeight: 600,
                      }}
                    >
                      <span
                        style={{
                          width: 10,
                          height: 10,
                          borderRadius: 'var(--radius-full)',
                          backgroundColor: item.color || '#64748B',
                          flexShrink: 0,
                        }}
                      />
                      <span>{item.name}</span>
                      <span style={{ fontSize: 'var(--text-xs)', fontWeight: 400, color: 'var(--text-muted)' }}>
                        ({item.transaction_count} txn{item.transaction_count === 1 ? '' : 's'})
                      </span>
                      {interactive && <ArrowUpRight size={13} style={{ color: 'var(--text-muted)' }} aria-hidden="true" />}
                    </span>
                    <span className="tabular-nums" style={{ color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      <strong style={{ color: 'var(--text-primary)' }}>
                        {formatCurrency(item.amount, currency)}
                      </strong>{' '}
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
                        width: `${Math.min(100, item.pctNum)}%`,
                        height: '100%',
                        backgroundColor: item.color || '#64748B',
                        borderRadius: 'var(--radius-full)',
                      }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </Card>
  );
}
