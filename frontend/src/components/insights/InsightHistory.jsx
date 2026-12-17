import React, { useState } from 'react';
import { Check, EyeOff, ExternalLink, History } from 'lucide-react';
import { Badge, Button, Card, EmptyState } from '../common';

const TYPE_LABELS = {
  all: 'All Types',
  spending_pattern: 'Spending Patterns',
  anomaly: 'Unusual Activity',
  savings: 'Savings Habits',
  recommendation: 'Recommendations',
  financial_health: 'Health Snapshots',
};

export function InsightHistory({
  items = [],
  onMarkRead,
  onDismiss,
  onNavigate,
}) {
  const [filterType, setFilterType] = useState('all');

  const visible = items.filter((it) => (filterType === 'all' ? true : it.insight_type === filterType));

  return (
    <Card
      title="Insight History"
      subtitle="Persisted findings with deduplication keys — mark read, dismiss irrelevant observations, or jump to source records"
      action={
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {Object.entries(TYPE_LABELS).map(([k, lbl]) => (
            <Button
              key={k}
              size="sm"
              variant={filterType === k ? 'primary' : 'ghost'}
              onClick={() => setFilterType(k)}
            >
              {lbl}
            </Button>
          ))}
        </div>
      }
    >
      {visible.length === 0 ? (
        <EmptyState
          icon={History}
          title="No persisted insights in this view"
          description="Generated insights and dismissed status are saved here without duplicating identical entries."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          {visible.map((it) => (
            <div
              key={it.id}
              style={{
                padding: '12px 14px',
                borderRadius: 'var(--radius-md)',
                border: `1px solid ${!it.is_read ? 'var(--color-primary)' : 'var(--border-subtle)'}`,
                backgroundColor: !it.is_read ? 'var(--color-primary-soft)' : 'var(--bg-surface)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                gap: 'var(--space-3)',
                flexWrap: 'wrap',
              }}
            >
              <div style={{ flex: 1, minWidth: 230 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <Badge variant="neutral">{TYPE_LABELS[it.insight_type] || it.insight_type}</Badge>
                  <Badge variant={it.priority === 'critical' ? 'error' : it.priority === 'high' ? 'warning' : 'info'}>
                    {it.priority}
                  </Badge>
                  <span style={{ fontWeight: !it.is_read ? 700 : 600, fontSize: 'var(--text-sm)' }}>
                    {it.title}
                  </span>
                </div>
                <p style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 4 }}>
                  {it.description}
                </p>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                  Period: {it.period_start} to {it.period_end} • Confidence:{' '}
                  {Math.round(Number(it.confidence || 0.8) * 100)}%
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                {it.action_url && (
                  <Button variant="secondary" size="sm" onClick={() => onNavigate?.(it.action_url)}>
                    <ExternalLink size={12} /> View
                  </Button>
                )}
                {!it.is_read && onMarkRead && (
                  <Button variant="ghost" size="sm" onClick={() => onMarkRead(it.id)}>
                    <Check size={13} /> Mark Read
                  </Button>
                )}
                {onDismiss && (
                  <Button variant="ghost" size="sm" onClick={() => onDismiss(it.id)}>
                    <EyeOff size={13} /> Dismiss
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
