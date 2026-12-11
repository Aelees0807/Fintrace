import React from 'react';
import { Bell, BellOff, Check, CheckCheck } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '../common';

const ALERT_BADGE = {
  warning: { variant: 'warning', label: '70% Threshold' },
  critical: { variant: 'warning', label: '90% Threshold' },
  exceeded: { variant: 'error', label: '100% Exceeded' },
};

export function BudgetAlertsPanel({
  alerts = [],
  unreadCount = 0,
  alertsEnabled = true,
  loading = false,
  toggling = false,
  onToggleEnabled,
  onMarkRead,
  onMarkAllRead,
}) {
  return (
    <Card
      title="Budget Alerts"
      subtitle="In-app threshold notifications triggered at 70%, 90%, and 100% utilization"
      action={
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <Button
            variant={alertsEnabled ? 'secondary' : 'ghost'}
            size="sm"
            disabled={toggling}
            onClick={() => onToggleEnabled?.(!alertsEnabled)}
          >
            {alertsEnabled ? <Bell size={14} /> : <BellOff size={14} />}
            {alertsEnabled ? 'Alerts Enabled' : 'Alerts Paused'}
          </Button>
          {unreadCount > 0 && (
            <Button variant="ghost" size="sm" onClick={onMarkAllRead}>
              <CheckCheck size={14} />
              Mark all read ({unreadCount})
            </Button>
          )}
        </div>
      }
    >
      {loading && alerts.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Skeleton width="100%" height={60} />
          <Skeleton width="90%" height={60} />
        </div>
      ) : !alertsEnabled && alerts.length === 0 ? (
        <EmptyState
          icon={BellOff}
          title="Budget alerts are disabled"
          description="Re-enable budget alerts anytime to get notified when spending reaches 70%, 90%, or 100%."
        />
      ) : alerts.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="No budget alerts triggered"
          description="You are currently within safe spending limits across all active budgets."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
          {alerts.map((alert) => {
            const meta = ALERT_BADGE[alert.alert_level] || ALERT_BADGE.warning;
            return (
              <div
                key={alert.id}
                style={{
                  padding: '12px 14px',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid var(--border-default)',
                  backgroundColor: alert.is_read ? 'var(--bg-surface)' : 'var(--color-primary-soft)',
                  display: 'flex',
                  alignItems: 'flex-start',
                  justifyContent: 'space-between',
                  gap: 12,
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <span style={{ fontWeight: 600, fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
                      {alert.title}
                    </span>
                    <Badge variant={meta.variant}>{meta.label}</Badge>
                    {!alert.is_read && <Badge variant="primary">Unread</Badge>}
                  </div>
                  <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 3 }}>
                    {alert.message}
                  </p>
                </div>

                {!alert.is_read && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onMarkRead?.(alert.id)}
                    aria-label={`Mark ${alert.title} as read`}
                  >
                    <Check size={14} />
                    Mark read
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
