import React from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { Activity } from 'lucide-react';
import { GRANULARITY_OPTIONS } from '../../services/analyticsService';
import { Card, EmptyState, Skeleton } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';
import { formatCurrency } from '../../utils/formatters';

export function IncomeExpenseChart({
  series = [],
  granularity = 'monthly',
  onGranularityChange,
  currency = 'INR',
  loading = false,
  dateRangeLabel = '',
}) {
  const chartData = series.map((item) => ({
    ...item,
    incomeNum: Number(item.income) || 0,
    expensesNum: Number(item.expenses) || 0,
  }));

  return (
    <Card
      title="Income vs Expenses"
      subtitle={dateRangeLabel ? `Cashflow trajectory (${dateRangeLabel})` : 'Cashflow trajectory over selected range'}
      action={
        onGranularityChange && (
          <div className="ft-segmented" role="group" aria-label="Time Granularity">
            {GRANULARITY_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`ft-segmented-btn ${granularity === opt.value ? 'active' : ''}`}
                onClick={() => onGranularityChange(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        )
      }
    >
      {loading && chartData.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: '16px 0' }}>
          <Skeleton width="100%" height={260} />
        </div>
      ) : chartData.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No cashflow data in this range"
          description="Add income or expense transactions within the selected date range to visualize trends."
        />
      ) : (
        <div style={{ width: '100%', height: 300 }}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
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
              <Tooltip content={<ChartTooltip currency={currency} />} />
              <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }} />
              <Area
                type="monotone"
                dataKey="incomeNum"
                name="Income"
                stroke="#0F766E"
                fill="#0F766E"
                fillOpacity={0.14}
                strokeWidth={2.2}
                activeDot={{ r: 5 }}
              />
              <Area
                type="monotone"
                dataKey="expensesNum"
                name="Expenses"
                stroke="#DC2626"
                fill="#DC2626"
                fillOpacity={0.1}
                strokeWidth={2.2}
                activeDot={{ r: 5 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
