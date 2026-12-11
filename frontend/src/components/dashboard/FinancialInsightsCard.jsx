import React from 'react';
import { Lightbulb, Info } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';

export function FinancialInsightsCard({ insightsData, loading = false }) {
  const insights = insightsData?.insights || [];
  const insufficientData = Boolean(insightsData?.insufficient_data);
  const disclaimer =
    insightsData?.disclaimer ||
    'Rule-based observations computed from your recorded transactions — not financial advice.';

  const toneStyles = {
    positive: { bg: 'var(--color-success-bg)', color: 'var(--color-success)' },
    warning: { bg: 'var(--color-warning-bg)', color: 'var(--color-warning)' },
    negative: { bg: 'var(--color-error-bg)', color: 'var(--color-error)' },
    neutral: { bg: 'var(--color-primary-soft)', color: 'var(--color-primary)' },
  };

  return (
    <Card
      title="Financial Insights"
      subtitle="Rule-based observations from your authenticated ledger"
      action={<Badge variant="primary">Rule Engine</Badge>}
    >
      {loading && !insightsData ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          <Skeleton width="100%" height={68} />
          <Skeleton width="100%" height={68} />
          <Skeleton width="92%" height={68} />
        </div>
      ) : insufficientData || insights.length === 0 ? (
        <EmptyState
          icon={Lightbulb}
          title="Insufficient transaction history for this range"
          description="Add income or expense transactions within the selected date range to generate verified observations."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          {insights.map((item) => {
            const style = toneStyles[item.tone] || toneStyles.neutral;
            return (
              <div
                key={item.id}
                style={{
                  padding: '12px 14px',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid var(--border-default)',
                  backgroundColor: 'var(--bg-canvas)',
                  display: 'flex',
                  gap: 'var(--space-3)',
                  alignItems: 'flex-start',
                }}
              >
                <span
                  style={{
                    width: 30,
                    height: 30,
                    borderRadius: 'var(--radius-md)',
                    backgroundColor: style.bg,
                    color: style.color,
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                    marginTop: 2,
                  }}
                >
                  <Lightbulb size={15} aria-hidden="true" />
                </span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 'var(--text-sm)', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {item.title}
                  </div>
                  <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 3 }}>
                    {item.description}
                  </p>
                  {item.reason && (
                    <p style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                      <strong>Reason:</strong> {item.reason}
                    </p>
                  )}
                  {item.comparison_period && (
                    <div
                      className="tabular-nums"
                      style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}
                    >
                      Scope: {item.comparison_period}
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              fontSize: 'var(--text-xs)',
              color: 'var(--text-muted)',
              paddingTop: 4,
            }}
          >
            <Info size={13} aria-hidden="true" />
            <span>{disclaimer}</span>
          </div>
        </div>
      )}
    </Card>
  );
}
