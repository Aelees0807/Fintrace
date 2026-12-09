import React from 'react';
import { Lightbulb, Info } from 'lucide-react';
import { Badge, Card, EmptyState } from '../common';

export function FinancialInsightsCard({ insights }) {
  const toneStyles = {
    positive: { bg: 'var(--color-success-bg)', color: 'var(--color-success)' },
    warning: { bg: 'var(--color-warning-bg)', color: 'var(--color-warning)' },
    negative: { bg: 'var(--color-error-bg)', color: 'var(--color-error)' },
    neutral: { bg: 'var(--color-primary-soft)', color: 'var(--color-primary)' },
  };

  return (
    <Card
      title="Financial Observations"
      subtitle="Calculated from current mock ledger data"
      action={<Badge variant="neutral">Demo Insights</Badge>}
    >
      {insights.length === 0 ? (
        <EmptyState
          icon={Lightbulb}
          title="Not enough data yet"
          description="Add transactions across categories to see computed spending observations."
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
                    width: 28,
                    height: 28,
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
                <div>
                  <div style={{ fontSize: 'var(--text-sm)', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {item.title}
                  </div>
                  <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 2 }}>
                    {item.description}
                  </p>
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
            <span>Frontend demonstration metrics only — not financial advice.</span>
          </div>
        </div>
      )}
    </Card>
  );
}
