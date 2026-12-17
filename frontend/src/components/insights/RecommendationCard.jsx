import React from 'react';
import { ArrowRight, Sparkles } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '../common';

const PRIORITY_META = {
  critical: { label: 'Critical Priority', variant: 'error' },
  high: { label: 'High Priority', variant: 'warning' },
  medium: { label: 'Medium Priority', variant: 'info' },
  low: { label: 'Low Priority', variant: 'success' },
};

export function RecommendationCard({ data, loading = false, onNavigate }) {
  if (loading && !data) {
    return (
      <Card title="Smart Recommendations">
        <Skeleton height={120} />
      </Card>
    );
  }

  const recommendations = data?.recommendations || [];

  return (
    <Card
      title="Smart Recommendations"
      subtitle="Evidence-based actions derived from deterministic rules — your budgets and transactions are never modified automatically"
      action={<Badge variant="primary">{recommendations.length} Suggestions</Badge>}
    >
      {recommendations.length === 0 ? (
        <EmptyState
          icon={Sparkles}
          title="No urgent recommendations for this range"
          description="Keep logging expenses, budgets, and recurring items to receive tailored evidence-backed suggestions."
        />
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 'var(--space-4)' }}>
          {recommendations.map((rec) => {
            const pMeta = PRIORITY_META[rec.priority] || PRIORITY_META.medium;
            const evidenceEntries = Object.entries(rec.evidence || {}).filter(([, v]) => v !== null && v !== undefined);
            return (
              <div
                key={rec.id || rec.dedup_key}
                style={{
                  padding: 'var(--space-4)',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid var(--border-default)',
                  backgroundColor: 'var(--bg-canvas)',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  gap: 'var(--space-3)',
                }}
              >
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                    <Badge variant={pMeta.variant}>{pMeta.label}</Badge>
                    <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      {rec.period_start} to {rec.period_end}
                    </span>
                  </div>
                  <div style={{ fontWeight: 700, fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
                    {rec.title}
                  </div>
                  <p style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 4, lineHeight: 1.5 }}>
                    {rec.description}
                  </p>

                  {evidenceEntries.length > 0 && (
                    <div
                      style={{
                        marginTop: 8,
                        padding: '8px 10px',
                        borderRadius: 'var(--radius-sm)',
                        backgroundColor: 'var(--bg-subtle)',
                        fontSize: 11,
                        color: 'var(--text-secondary)',
                      }}
                    >
                      <strong>Evidence:</strong>{' '}
                      {evidenceEntries
                        .slice(0, 4)
                        .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${v}`)
                        .join(' • ')}
                    </div>
                  )}
                </div>

                {rec.action_url && (
                  <div>
                    <Button variant="secondary" size="sm" onClick={() => onNavigate?.(rec.action_url)}>
                      {rec.suggested_action ? 'Take Action' : 'Inspect'} <ArrowRight size={13} />
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
