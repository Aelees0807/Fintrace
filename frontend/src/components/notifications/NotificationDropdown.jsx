import React, { useState } from 'react';
import { BellOff, CheckCheck, ArrowRight, Settings } from 'lucide-react';
import { Button } from '../common';
import { NotificationItem } from './NotificationItem';

export function NotificationDropdown({
  notifications = [],
  unreadCount = 0,
  loading = false,
  onMarkRead,
  onMarkAllRead,
  onDelete,
  onNavigate,
  onClose,
}) {
  const [quickFilter, setQuickFilter] = useState('all');

  const visible = notifications.filter((n) => (quickFilter === 'unread' ? !n.is_read : true)).slice(0, 8);

  return (
    <div style={{ padding: '4px 6px' }}>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '6px 6px 8px',
          borderBottom: '1px solid var(--border-default)',
          gap: 8,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontWeight: 700, fontSize: 'var(--text-sm)' }}>Notifications</span>
          {unreadCount > 0 && (
            <span
              style={{
                fontSize: 11,
                fontWeight: 700,
                padding: '2px 7px',
                borderRadius: 'var(--radius-full)',
                backgroundColor: 'var(--color-primary-soft)',
                color: 'var(--color-primary)',
              }}
            >
              {unreadCount} unread
            </span>
          )}
        </div>
        {unreadCount > 0 && (
          <button
            type="button"
            onClick={onMarkAllRead}
            style={{
              border: 'none',
              background: 'transparent',
              color: 'var(--color-primary)',
              fontSize: 'var(--text-xs)',
              fontWeight: 600,
              cursor: 'pointer',
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
            }}
          >
            <CheckCheck size={13} />
            Mark all read
          </button>
        )}
      </div>

      {/* Quick Filter Tabs */}
      <div style={{ display: 'flex', gap: 6, padding: '8px 6px 6px' }}>
        <Button
          size="sm"
          variant={quickFilter === 'all' ? 'primary' : 'ghost'}
          onClick={() => setQuickFilter('all')}
        >
          All
        </Button>
        <Button
          size="sm"
          variant={quickFilter === 'unread' ? 'primary' : 'ghost'}
          onClick={() => setQuickFilter('unread')}
        >
          Unread ({unreadCount})
        </Button>
      </div>

      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: 6,
          maxHeight: 300,
          overflowY: 'auto',
          padding: '2px 4px',
        }}
      >
        {loading ? (
          <div style={{ padding: '18px 10px', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
            Loading notifications...
          </div>
        ) : visible.length === 0 ? (
          <div
            style={{
              padding: '20px 10px',
              textAlign: 'center',
              fontSize: 'var(--text-xs)',
              color: 'var(--text-muted)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 6,
            }}
          >
            <BellOff size={18} />
            <span>
              {quickFilter === 'unread'
                ? 'You are all caught up — zero unread notifications.'
                : 'No notifications yet across transactions, budgets, reminders, reports, or security.'}
            </span>
          </div>
        ) : (
          visible.map((item) => (
            <NotificationItem
              key={item.id}
              notification={item}
              compact
              onMarkRead={onMarkRead}
              onDelete={onDelete}
              onNavigate={(path) => {
                onClose?.();
                onNavigate?.(path);
              }}
            />
          ))
        )}
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          paddingTop: 8,
          marginTop: 6,
          borderTop: '1px solid var(--border-default)',
        }}
      >
        <button
          type="button"
          className="ft-btn ft-btn-ghost"
          style={{ fontSize: 'var(--text-xs)', padding: '4px 8px', height: 28 }}
          onClick={() => {
            onClose?.();
            onNavigate?.('/settings?tab=notifications');
          }}
        >
          <Settings size={13} /> Preferences
        </button>
        <button
          type="button"
          className="ft-btn ft-btn-ghost"
          style={{ fontSize: 'var(--text-xs)', padding: '4px 8px', height: 28, color: 'var(--color-primary)' }}
          onClick={() => {
            onClose?.();
            onNavigate?.('/notifications');
          }}
        >
          View All <ArrowRight size={13} />
        </button>
      </div>
    </div>
  );
}
