import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { AnomalyAlert } from '../components/insights/AnomalyAlert';
import { FinancialHealthCard } from '../components/insights/FinancialHealthCard';
import { RecommendationCard } from '../components/insights/RecommendationCard';
import { SavingsInsightCard } from '../components/insights/SavingsInsightCard';
import { InsightHistory } from '../components/insights/InsightHistory';

describe('Phase 11 Intelligent Financial Insights UI Components', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders FinancialHealthCard insufficient data cleanly and score breakdown when available', () => {
    const { rerender } = render(
      <FinancialHealthCard
        data={{
          available: false,
          score: null,
          reason: 'Record at least 3 transactions with income.',
          disclaimer: 'Not a credit score.',
        }}
      />
    );
    expect(screen.getByText(/Financial health score unavailable yet/i)).toBeInTheDocument();

    rerender(
      <FinancialHealthCard
        data={{
          available: true,
          score: 78,
          previous_score: 70,
          score_delta: 8,
          band: 'Steady',
          formula_summary: 'Weighted 100-point rule formula',
          disclaimer: 'Not a credit score or professional financial assessment.',
          components: [
            {
              key: 'savings_rate',
              label: 'Savings Rate',
              score: 25,
              max_score: 30,
              observed_value: '25.00%',
              explanation: 'Full 30 pts at >= 30%.',
            },
          ],
        }}
      />
    );
    expect(screen.getByText('78')).toBeInTheDocument();
    expect(screen.getByText('Steady')).toBeInTheDocument();
    expect(screen.getByText(/Savings Rate/i)).toBeInTheDocument();
  });

  it('renders AnomalyAlert findings, SavingsInsightCard zero-income/deficit state, Recommendations, and InsightHistory actions', () => {
    const onNav = vi.fn();
    const onRead = vi.fn();
    const onDismiss = vi.fn();

    render(
      <div>
        <AnomalyAlert
          data={{
            insufficient_data: false,
            evaluated_transactions: 12,
            anomalies: [
              {
                dedup_key: 'anomaly:txn:1',
                severity: 'high',
                confidence: 0.88,
                title: 'Your Food expense is unusually high compared with your recent history',
                description: '3.2x larger than median.',
                evidence: { category_median: '200.00', iqr_upper_fence: '450.00', baseline_sample_size: 10 },
                action_url: '/transactions?category_id=cat1',
              },
            ],
            weekly_spikes: [],
            category_deviations: [],
          }}
          onNavigate={onNav}
        />

        <SavingsInsightCard
          data={{
            insufficient_data: false,
            disclaimer: 'Historical cashflow observations.',
            metrics: {
              total_income: '0.00',
              total_expenses: '600.00',
              net_savings: '-600.00',
              savings_rate: '0.00',
              expense_to_income_ratio: null,
              savings_consistency_pct: '0.00',
              active_months_analyzed: 1,
              positive_savings_months: 0,
              recurring_burden_pct: '0.00',
              monthly_recurring_commitment: '0.00',
              zero_income: true,
              negative_savings: true,
            },
            observations: [],
            monthly_savings_series: [],
          }}
        />

        <RecommendationCard
          data={{
            recommendations: [
              {
                id: 'r1',
                title: 'Review rising Food spending (+45%)',
                description: 'Food rose significantly vs last period.',
                evidence: { category_name: 'Food', change_pct: 45 },
                period_start: '2026-12-01',
                period_end: '2026-12-17',
                priority: 'high',
                action_url: '/budgets',
              },
            ],
          }}
          onNavigate={onNav}
        />

        <InsightHistory
          items={[
            {
              id: 'ins-1',
              insight_type: 'recommendation',
              priority: 'high',
              title: 'Historical Insight Item',
              description: 'Supporting details here.',
              period_start: '2026-12-01',
              period_end: '2026-12-17',
              confidence: 0.9,
              is_read: false,
              action_url: '/transactions',
            },
          ]}
          onMarkRead={onRead}
          onDismiss={onDismiss}
          onNavigate={onNav}
        />
      </div>
    );

    expect(screen.getByText(/Your Food expense is unusually high/i)).toBeInTheDocument();
    expect(screen.getByText(/Zero Income in Period/i)).toBeInTheDocument();
    expect(screen.getByText(/Review rising Food spending/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Mark Read/i }));
    expect(onRead).toHaveBeenCalledWith('ins-1');

    fireEvent.click(screen.getByRole('button', { name: /Dismiss/i }));
    expect(onDismiss).toHaveBeenCalledWith('ins-1');
  });
});
