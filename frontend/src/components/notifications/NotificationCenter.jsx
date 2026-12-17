import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  BellOff,
  CheckCheck,
  RefreshCw,
  Settings,
  Trash2,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Pagination,
  Skeleton,
} from '../common';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import {
  NOTIFICATION_CATEGORY_OPTIONS,
  notificationService,
} from '../../services/notificationService';
import { NotificationItem } from './NotificationItem';

export function NotificationCenter() {
  const navigate = useNavigate();
  const { addToast } = useToast();
  const {
    totalUnreadNotifications,
    realtimeStatus,
    markNotificationRead,
    markAllNotificationsRead,
    deleteNotification,
    clearReadNotifications,
    refreshNotifications,
  } = useFinance();

  const [activeFilter, setActiveFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [items, setItems] = useState([]);
  const [meta, setMeta] = useState({ page: 1, per_page: 20, total: 0, total_pages: 1 });
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const loadCenter = useCallback(
    async (targetPage = page, targetFilter = activeFilter) => {
      setLoading(true);
      setErrorMsg('');
      try {
        const res = await notificationService.list({
          page: targetPage,
          perPage: 15,
          category: targetFilter,
        });
        setItems(res.notifications || []);
        setMeta(res.meta || { page: targetPage, per_page: 15, total: 0, total_pages: 1 });
      } catch (err) {
        setErrorMsg(err.message || 'Unable to load notifications.');
      } finally {
        setLoading(false);
      }
    },
    [page, activeFilter]
  );

  useEffect(() => {
    loadCenter(page, activeFilter);
  }, [page, activeFilter, loadCenter]);

  const handleFilterChange = (val) => {
    setActiveFilter(val);
    setPage(1);
  };

  const handleMarkRead = async (id) => {
    setItems((prev) =>
      prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
    );
    try {
      await markNotificationRead(id);
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: err.message });
      loadCenter(page, activeFilter);
    }
  };

  const handleMarkAll = async () => {
    setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
    try {
      await markAllNotificationsRead();
      addToast({ type: 'success', title: 'All caught up', message: 'All notifications marked as read.' });
      await loadCenter(page, activeFilter);
    } catch (err) {
      addToast({ type: 'error', title: 'Action failed', message: err.message });
      loadCenter(page, activeFilter);
    }
  };

  const handleDeleteOne = async (id) => {
    setItems((prev) => prev.filter((n) => n.id !== id));
    try {
      await deleteNotification(id);
      await loadCenter(page, activeFilter);
    } catch (err) {
      addToast({ type: 'error', title: 'Delete failed', message: err.message });
      loadCenter(page, activeFilter);
    }
  };

  const handleClearRead = async () => {
    try {
      const res = await clearReadNotifications();
      addToast({
        type: 'success',
        title: 'Read notifications cleared',
        message: `Removed ${res?.deleted_count ?? 0} read notification(s).`,
      });
      await loadCenter(1, activeFilter);
    } catch (err) {
      addToast({ type: 'error', title: 'Clear failed', message: err.message });
    }
  };

  const hasReadItems = items.some((n) => n.is_read);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Notification Center"
        description="Unified feed across transactions, budgets, recurring reminders, reports, and security alerts."
        actions={
          <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap', alignItems: 'center' }}>
            <Badge variant={realtimeStatus === 'SUBSCRIBED' ? 'success' : 'neutral'}>
              {realtimeStatus === 'SUBSCRIBED' ? 'Live Sync' : 'Auto Sync'}
            </Badge>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                refreshNotifications();
                loadCenter(page, activeFilter);
              }}
            >
              <RefreshCw size={14} /> Refresh
            </Button>
            <Button variant="secondary" size="sm" onClick={() => navigate('/settings?tab=notifications')}>
              <Settings size={14} /> Preferences
            </Button>
            {totalUnreadNotifications > 0 && (
              <Button variant="primary" size="sm" onClick={handleMarkAll}>
                <CheckCheck size={14} /> Mark All Read ({totalUnreadNotifications})
              </Button>
            )}
            {hasReadItems && (
              <Button variant="ghost" size="sm" onClick={handleClearRead}>
                <Trash2 size={14} /> Clear Read
              </Button>
            )}
          </div>
        }
      />

      {/* Category & Status Filters */}
      <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }} role="tablist" aria-label="Notification filters">
        {NOTIFICATION_CATEGORY_OPTIONS.map(({ value, label }) => (
          <Button
            key={value}
            size="sm"
            variant={activeFilter === value ? 'primary' : 'secondary'}
            onClick={() => handleFilterChange(value)}
          >
            {label}
          </Button>
        ))}
      </div>

      <Card>
        {loading ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Skeleton height={74} />
            <Skeleton height={74} />
            <Skeleton height={74} />
          </div>
        ) : errorMsg ? (
          <EmptyState
            icon={BellOff}
            title="Unable to load notifications"
            description={errorMsg}
            actionLabel="Try Again"
            onAction={() => loadCenter(page, activeFilter)}
          />
        ) : items.length === 0 ? (
          <EmptyState
            icon={BellOff}
            title="No notifications in this view"
            description={
              activeFilter === 'unread'
                ? 'You have zero unread notifications right now.'
                : 'Notifications for transactions, budgets, recurring schedules, reports, and security events will appear here.'
            }
          />
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            {items.map((item) => (
              <NotificationItem
                key={item.id}
                notification={item}
                onMarkRead={handleMarkRead}
                onDelete={handleDeleteOne}
                onNavigate={(path) => navigate(path || '/notifications')}
              />
            ))}

            {meta.total_pages > 1 && (
              <div style={{ marginTop: 'var(--space-3)' }}>
                <Pagination
                  page={meta.page}
                  totalPages={meta.total_pages}
                  totalItems={meta.total}
                  onPageChange={(nextPage) => setPage(nextPage)}
                />
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
