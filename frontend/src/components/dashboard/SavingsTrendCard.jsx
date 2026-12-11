import React from 'react';
import {
  BarChart,
  Bar,
  Cell,
  ReferenceLine,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { PiggyBank } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';
import { ChartTooltip } from '../charts/ChartTooltip';
import { formatCurrency } from '../../utils/formatters';

export function SavingsTrendCard({
  series = [],
  positiveBuckets = 0,
  negativeBuckets = 0,
  currency = 'INR',
  loading = false,
  granularity = 'monthly',
}) {
  const chartData = series.map((item) => ({
    ...item,
    savingsNum: Number(item.savings) || 0,
  }));

  return (
    <Card
      title="Savings Trend"
      subtitle={`Net Income minus Expenses per ${granularity} bucket`}
      action={
        chartData.length > 0 && (
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <Badge variant="success" className="tabular-nums">
              +{positiveBuckets} Surplus
            </Badge>
            {negativeBuckets > 0 && (
              <Badge variant="error" className="tabular-nums">
                -{negativeBuckets} Deficit
              </Badge>
            )}
          </div>
        )
      }
    >
      {loading && chartData.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: '20px 0' }}>
          <Skeleton width="100%" height={230} />
        </div>
      ) : chartData.length === 0 ? (
        <EmptyState
          icon={PiggyBank}
          title="No savings trend yet"
          description="Record income or expense transactions within this range to plot net savings over time."
        />
      ) : (
        <div style={{ width: '100%', height: 280 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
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
              <ReferenceLine y={0} stroke="var(--border-strong)" strokeWidth={1.2} />
              <Tooltip content={<ChartTooltip currency={currency} />} cursor={{ fill: 'var(--bg-subtle)', opacity: 0.45 }} />
              <Bar dataKey="savingsNum" name="Net Savings" radius={[5, 5, 5, 5]} maxBarSize={36}>
                {chartData.map((entry) => (
                  <Cell
                    key={entry.bucket_start}
                    fill={entry.savingsNum >= 0 ? '#0F766E' : '#DC2626'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
