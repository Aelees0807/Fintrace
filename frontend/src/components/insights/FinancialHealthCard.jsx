import React from 'react';
import { ShieldCheck, Info } from 'lucide-react';
import { Badge, Card, EmptyState, Skeleton } from '../common';

export function FinancialHealthCard({ data, loading = false }) {
  if (loading && !data) {
    return (
      <Card title="Financial Health Indicator">
        <Skeleton height={160} />
      </Card>
    );
  }

  if (!data || !data.available) {
    return (
      <Card
        title="Financial Health Indicator (Optional)"
        subtitle="Transparent weighted score shown only when sufficient financial history is present"
        action={<Badge variant="neutral">Insufficient History</Badge>}
      >
        <EmptyState
          icon={ShieldCheck}
          title="Financial health score unavailable yet"
          description={
            data?.reason ||
            'Record at least 3 transactions with income (or 5+ ledger entries) to view the weighted component breakdown.'
          }
        />
        {data?.disclaimer && (
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 10 }}>{data.disclaimer}</div>
        )}
      </Card>
    );
  }

  const bandVariant =
    data.score >= 80 ? 'success' : data.score >= 60 ? 'info' : data.score >= 40 ? 'warning' : 'error';

  return (
    <Card
      title="Financial Health Indicator"
      subtitle={data.formula_summary}
      action={<Badge variant={bandVariant}>{data.band}</Badge>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 'var(--space-4)',
            padding: 'var(--space-4)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--bg-subtle)',
          }}
        >
          <div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Composite Indicator Score</div>
            <div className="tabular-nums" style={{ fontSize: 34, fontWeight: 800, color: 'var(--color-primary)' }}>
              {data.score}
              <span style={{ fontSize: 16, fontWeight: 600, color: 'var(--text-muted)' }}> / 100</span>
            </div>
          </div>

          {data.previous_score !== null && data.previous_score !== undefined && (
            <div style={{ textAlign: 'right' }}>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Previous Period Comparison</div>
              <div className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-md)', marginTop: 2 }}>
                Prev: {data.previous_score}/100 ({data.score_delta >= 0 ? `+${data.score_delta}` : data.score_delta} pts)
              </div>
            </div>
          )}
        </div>

        {/* Component Breakdown */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          {(data.components || []).map((comp) => {
            const pct = comp.max_score > 0 ? Math.min(100, (comp.score / comp.max_score) * 100) : 0;
            return (
              <div key={comp.key}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--text-sm)', gap: 8 }}>
                  <span style={{ fontWeight: 600 }}>{comp.label}</span>
                  <span className="tabular-nums" style={{ color: 'var(--text-secondary)' }}>
                    {comp.observed_value} • <strong>{comp.score}/{comp.max_score}</strong>
                  </span>
                </div>
                <div
                  style={{
                    height: 8,
                    borderRadius: 'var(--radius-full)',
                    backgroundColor: 'var(--bg-subtle)',
                    overflow: 'hidden',
                    marginTop: 4,
                  }}
                >
                  <div
                    style={{
                      width: `${pct}%`,
                      height: '100%',
                      backgroundColor: 'var(--color-primary)',
                      borderRadius: 'var(--radius-full)',
                    }}
                  />
                </div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{comp.explanation}</div>
              </div>
            );
          })}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
          <Info size={14} style={{ flexShrink: 0 }} />
          <span>{data.disclaimer}</span>
        </div>
      </div>
    </Card>
  );
}
