import React from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { Card, EmptyState } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';
import { formatCurrency } from '../../utils/formatters';

export function IncomeExpenseChart({ data, periodMonths, onPeriodChange, currency }) {
  return (
    <Card
      title="Income vs Expenses"
      subtitle="Monthly cashflow comparison from demonstration ledger"
      action={
        <div className="ft-segmented" role="group" aria-label="Chart Period">
          {[3, 6, 12].map((m) => (
            <button
              key={m}
              type="button"
              className={`ft-segmented-btn ${periodMonths === m ? 'active' : ''}`}
              onClick={() => onPeriodChange(m)}
            >
              {m}M
            </button>
          ))}
        </div>
      }
    >
      {data.length === 0 ? (
        <EmptyState
          title="No monthly cashflow yet"
          description="Add income or expense transactions to view monthly comparisons."
        />
      ) : (
        <div style={{ width: '100%', height: 300 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={6}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
              <XAxis
                dataKey="label"
                tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
                axisLine={{ stroke: 'var(--border-default)' }}
                tickLine={false}
              />
              <YAxis
                tickFormatter={(val) => formatCurrency(val, currency, { compact: true })}
                tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip content={<ChartTooltip currency={currency} />} cursor={{ fill: 'var(--bg-subtle)', opacity: 0.5 }} />
              <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }} />
              <Bar dataKey="income" name="Income" fill="#0F766E" radius={[5, 5, 0, 0]} maxBarSize={32} />
              <Bar dataKey="expenses" name="Expenses" fill="#DC2626" radius={[5, 5, 0, 0]} maxBarSize={32} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
