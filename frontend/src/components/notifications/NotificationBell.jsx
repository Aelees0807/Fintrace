import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell } from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { Dropdown } from '../common';
import { NotificationDropdown } from './NotificationDropdown';

export function NotificationBell() {
  const navigate = useNavigate();
  const {
    notifications,
    totalUnreadNotifications,
    notificationsLoading,
    markNotificationRead,
    markAllNotificationsRead,
    deleteNotification,
  } = useFinance();

  const unreadCount = Number(totalUnreadNotifications ?? 0);

  return (
    <Dropdown
      menuWidth={360}
      trigger={
        <button
          type="button"
          className="ft-btn ft-btn-ghost ft-btn-icon"
          aria-label={`Notifications (${unreadCount} unread)`}
          style={{ position: 'relative' }}
        >
          <Bell size={18} />
          {unreadCount > 0 && (
            <span
              data-testid="notification-unread-badge"
              style={{
                position: 'absolute',
                top: 2,
                right: 2,
                minWidth: 16,
                height: 16,
                padding: '0 4px',
                borderRadius: 'var(--radius-full)',
                backgroundColor: 'var(--color-primary)',
                color: '#FFFFFF',
                fontSize: 10,
                fontWeight: 700,
                lineHeight: '16px',
                textAlign: 'center',
              }}
            >
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </button>
      }
    >
      {({ close }) => (
        <NotificationDropdown
          notifications={notifications}
          unreadCount={unreadCount}
          loading={notificationsLoading}
          onMarkRead={markNotificationRead}
          onMarkAllRead={markAllNotificationsRead}
          onDelete={deleteNotification}
          onNavigate={navigate}
          onClose={close}
        />
      )}
    </Dropdown>
  );
}
