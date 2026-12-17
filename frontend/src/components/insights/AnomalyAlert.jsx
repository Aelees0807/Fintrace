import React from 'react';
import { AlertTriangle, CheckCircle2, ExternalLink } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '../common';
import { formatCurrency } from '../../utils/formatters';

const SEVERITY_VARIANT = {
  critical: 'error',
  high: 'warning',
  medium: 'info',
};

export function AnomalyAlert({ data, currency = 'INR', loading = false, onNavigate }) {
  if (loading && !data) {
    return (
      <Card title="Unusual Activity & Anomaly Detection">
        <Skeleton height={86} />
      </Card>
    );
  }

  if (!data || data.insufficient_data) {
    return (
      <Card
        title="Unusual Activity & Anomaly Detection"
        subtitle="Statistical outlier detection grounded strictly in your historical baseline"
        action={<Badge variant="neutral">Baseline Building</Badge>}
      >
        <EmptyState
          icon={AlertTriangle}
          title="Insufficient history for outlier baselines"
          description="At least 5 historical expenses in a category are required before unusual spikes are flagged cleanly."
        />
      </Card>
    );
  }

  const anomalies = data.anomalies || [];
  const weeklySpikes = data.weekly_spikes || [];
  const deviations = data.category_deviations || [];

  const hasFindings = anomalies.length > 0 || weeklySpikes.length > 0 || deviations.length > 0;

  return (
    <Card
      title="Unusual Activity & Anomaly Detection"
      subtitle="Per-category IQR & median multiple checks (recurring bills excluded; never labels items fraudulent)"
      action={
        <Badge variant={hasFindings ? 'warning' : 'success'}>
          {hasFindings ? `${anomalies.length + weeklySpikes.length} Flagged` : 'No Anomalies'}
        </Badge>
      }
    >
      {!hasFindings ? (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 'var(--space-3)',
            padding: 'var(--space-3)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--color-success-bg)',
            border: '1px solid var(--color-success-border)',
            fontSize: 'var(--text-sm)',
          }}
        >
          <CheckCircle2 size={18} style={{ color: 'var(--color-success)', flexShrink: 0 }} />
          <span>
            Evaluated {data.evaluated_transactions || 0} transaction(s) — all expenses stayed within your expected category ranges.
          </span>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          {anomalies.map((item) => (
            <div
              key={item.dedup_key}
              style={{
                padding: '12px 14px',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--color-warning-border)',
                backgroundColor: 'var(--bg-canvas)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                gap: 'var(--space-3)',
                flexWrap: 'wrap',
              }}
            >
              <div style={{ flex: 1, minWidth: 220 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <Badge variant={SEVERITY_VARIANT[item.severity] || 'warning'}>
                    {String(item.severity || 'medium').toUpperCase()}
                  </Badge>
                  <Badge variant="neutral">Confidence {Math.round((item.confidence || 0.8) * 100)}%</Badge>
                  <span style={{ fontWeight: 600, fontSize: 'var(--text-sm)' }}>{item.title}</span>
                </div>
                <p style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 4, lineHeight: 1.5 }}>
                  {item.description}
                </p>
                <div className="tabular-nums" style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                  Median: {formatCurrency(item.evidence?.category_median, currency)} • IQR Fence:{' '}
                  {formatCurrency(item.evidence?.iqr_upper_fence, currency)} • Baseline:{' '}
                  {item.evidence?.baseline_sample_size} txns
                </div>
              </div>
              {item.action_url && (
                <Button variant="secondary" size="sm" onClick={() => onNavigate?.(item.action_url)}>
                  Inspect <ExternalLink size={12} />
                </Button>
              )}
            </div>
          ))}

          {weeklySpikes.map((sp) => (
            <div
              key={sp.dedup_key}
              style={{
                padding: '10px 14px',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-default)',
                backgroundColor: 'var(--bg-subtle)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Badge variant="info">Weekly Spike</Badge>
                <strong style={{ fontSize: 'var(--text-sm)' }}>{sp.title}</strong>
              </div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 4 }}>
                {sp.description}
              </div>
            </div>
          ))}

          {deviations.map((dev) => (
            <div
              key={dev.category_id}
              style={{
                padding: '10px 14px',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-subtle)',
                fontSize: 'var(--text-xs)',
                color: 'var(--text-secondary)',
              }}
            >
              <strong>Category Surge ({dev.category_name}):</strong> {dev.explanation}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
