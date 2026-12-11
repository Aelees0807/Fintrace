import React from 'react';
import { ArrowDownLeft, ArrowUpRight, Percent, PiggyBank, Wallet } from 'lucide-react';
import { formatCurrency } from '../../utils/formatters';
import { Skeleton, StatCard } from '../common';

export function SummaryKpiStrip({ summary, currency = 'INR', loading = false }) {
  if (loading && !summary) {
    return (
      <section className="grid-kpi-5" aria-label="Loading financial summary">
        {Array.from({ length: 5 }).map((_, idx) => (
          <div key={idx} className="ft-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Skeleton width="55%" height={16} />
            <Skeleton width="78%" height={28} />
            <Skeleton width="62%" height={14} />
          </div>
        ))}
      </section>
    );
  }

  const metrics = summary?.metrics || {
    total_income: '0.00',
    total_expenses: '0.00',
    balance: '0.00',
    savings: '0.00',
    savings_rate: '0.00',
    overall_balance: '0.00',
  };
  const changes = summary?.changes || {};
  const comparisonLabel = summary?.date_range?.comparison_label || 'vs previous period';
  const hasComparison = Boolean(summary?.has_comparison_data);

  const savingsNum = Number(metrics.savings || 0);
  const balanceNum = Number(metrics.balance || 0);
  const rateNum = Number(metrics.savings_rate || 0);

  return (
    <section className="grid-kpi-5" aria-label="Financial summary metrics">
      <StatCard
        label="Total Income"
        value={formatCurrency(metrics.total_income, currency)}
        icon={ArrowUpRight}
        accentTone="success"
        changePct={hasComparison ? changes.income_change_pct : null}
        changeLabel={comparisonLabel}
        footerText={!hasComparison ? 'No prior comparison data' : ''}
      />

      <StatCard
        label="Total Expenses"
        value={formatCurrency(metrics.total_expenses, currency)}
        icon={ArrowDownLeft}
        accentTone="error"
        invertTrendColor
        changePct={hasComparison ? changes.expenses_change_pct : null}
        changeLabel={comparisonLabel}
        footerText={!hasComparison ? 'No prior comparison data' : ''}
      />

      <StatCard
        label="Current Balance"
        value={formatCurrency(metrics.balance, currency)}
        icon={Wallet}
        accentTone={balanceNum >= 0 ? 'primary' : 'error'}
        changePct={hasComparison ? changes.balance_change_pct : null}
        changeLabel={comparisonLabel}
        footerText={`All-time net: ${formatCurrency(metrics.overall_balance ?? metrics.balance, currency)}`}
      />

      <StatCard
        label="Savings"
        value={formatCurrency(metrics.savings, currency)}
        icon={PiggyBank}
        accentTone={savingsNum >= 0 ? 'success' : 'error'}
        changePct={hasComparison ? changes.savings_change_pct : null}
        changeLabel={comparisonLabel}
        footerText={savingsNum < 0 ? 'Deficit (Expenses > Income)' : 'Income minus Expenses'}
      />

      <StatCard
        label="Savings Rate"
        value={`${metrics.savings_rate}%`}
        icon={Percent}
        accentTone={rateNum > 0 ? 'primary' : rateNum < 0 ? 'error' : 'neutral'}
        changePct={hasComparison ? changes.savings_rate_diff_pct : null}
        changeLabel={`pts ${comparisonLabel}`}
        footerText={Number(metrics.total_income || 0) === 0 ? 'Zero income in period' : '(Savings / Income) × 100'}
      />
    </section>
  );
}
