import React from 'react';
import {
  ArrowLeftRight,
  BellRing,
  Check,
  FileSpreadsheet,
  ShieldAlert,
  Target,
  Trash2,
  ExternalLink,
} from 'lucide-react';
import { NotificationBadge } from './NotificationBadge';

const CATEGORY_ICONS = {
  transactions: ArrowLeftRight,
  budgets: Target,
  reminders: BellRing,
  reports: FileSpreadsheet,
  security: ShieldAlert,
};

function formatNotificationTime(rawTs) {
  if (!rawTs) return '';
  try {
    const dt = new Date(rawTs);
    if (Number.isNaN(dt.getTime())) return String(rawTs).slice(0, 10);
    return dt.toLocaleString('en-IN', {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return String(rawTs).slice(0, 10);
  }
}

export function NotificationItem({
  notification,
  compact = false,
  onMarkRead,
  onDelete,
  onNavigate,
}) {
  const Icon = CATEGORY_ICONS[notification.category] || BellRing;
  const isUnread = !notification.is_read;

  const handleOpen = () => {
    if (isUnread && onMarkRead) {
      onMarkRead(notification.id);
    }
    if (onNavigate) {
      onNavigate(notification.action_url || '/notifications');
    }
  };

  return (
    <div
      role="article"
      aria-label={notification.title}
      style={{
        display: 'flex',
        gap: compact ? 'var(--space-2)' : 'var(--space-3)',
        alignItems: 'flex-start',
        padding: compact ? '10px' : 'var(--space-4)',
        borderRadius: 'var(--radius-md)',
        border: `1px solid ${isUnread ? 'var(--color-primary-border, var(--border-default))' : 'var(--border-subtle)'}`,
        backgroundColor: isUnread ? 'var(--color-primary-soft)' : 'var(--bg-surface)',
        transition: 'background-color 0.15s ease',
      }}
    >
      <div
        style={{
          width: compact ? 32 : 38,
          height: compact ? 32 : 38,
          borderRadius: 'var(--radius-md)',
          backgroundColor: 'var(--bg-subtle)',
          color: notification.priority === 'critical' ? 'var(--color-error)' : 'var(--color-primary)',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        <Icon size={compact ? 16 : 18} aria-hidden="true" />
      </div>

      <div style={{ flex: 1, minWidth: 0 }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'flex-start',
            justifyContent: 'space-between',
            gap: 8,
            flexWrap: 'wrap',
          }}
        >
          <button
            type="button"
            onClick={handleOpen}
            style={{
              background: 'none',
              border: 'none',
              padding: 0,
              margin: 0,
              textAlign: 'left',
              cursor: 'pointer',
              fontWeight: isUnread ? 700 : 600,
              fontSize: compact ? 'var(--text-xs)' : 'var(--text-sm)',
              color: 'var(--text-primary)',
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
            }}
          >
            {isUnread && (
              <span
                aria-label="Unread"
                style={{
                  width: 7,
                  height: 7,
                  borderRadius: 'var(--radius-full)',
                  backgroundColor: 'var(--color-primary)',
                  display: 'inline-block',
                  flexShrink: 0,
                }}
              />
            )}
            <span>{notification.title}</span>
          </button>

          <span style={{ fontSize: 11, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
            {formatNotificationTime(notification.created_at)}
          </span>
        </div>

        <p
          style={{
            fontSize: compact ? 'var(--text-xs)' : 'var(--text-sm)',
            color: 'var(--text-secondary)',
            margin: '4px 0 8px 0',
            lineHeight: 1.45,
          }}
        >
          {notification.message}
        </p>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 8,
            flexWrap: 'wrap',
          }}
        >
          <NotificationBadge
            priority={notification.priority}
            category={compact ? undefined : notification.category}
          />

          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            {notification.action_url && !compact && (
              <button
                type="button"
                className="ft-btn ft-btn-ghost"
                style={{ padding: '4px 8px', height: 28, fontSize: 12 }}
                onClick={handleOpen}
              >
                <ExternalLink size={12} /> Open
              </button>
            )}
            {isUnread && onMarkRead && (
              <button
                type="button"
                className="ft-btn ft-btn-ghost"
                style={{ padding: '4px 8px', height: 28, fontSize: 12 }}
                aria-label={`Mark "${notification.title}" as read`}
                onClick={(e) => {
                  e.stopPropagation();
                  onMarkRead(notification.id);
                }}
              >
                <Check size={13} /> Read
              </button>
            )}
            {onDelete && (
              <button
                type="button"
                className="ft-btn ft-btn-ghost"
                style={{ padding: '4px 8px', height: 28, fontSize: 12, color: 'var(--color-error)' }}
                aria-label={`Delete "${notification.title}"`}
                onClick={(e) => {
                  e.stopPropagation();
                  onDelete(notification.id);
                }}
              >
                <Trash2 size={13} />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
