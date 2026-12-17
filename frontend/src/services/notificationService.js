import { apiRequest, buildQueryString } from './api';
import { isSupabaseConfigured, supabase } from './supabaseClient';

export const NOTIFICATION_CATEGORY_OPTIONS = [
  { value: 'all', label: 'All' },
  { value: 'unread', label: 'Unread' },
  { value: 'transactions', label: 'Transactions' },
  { value: 'budgets', label: 'Budgets' },
  { value: 'reminders', label: 'Reminders' },
  { value: 'reports', label: 'Reports' },
  { value: 'security', label: 'Security' },
];

export const notificationService = {
  async list({ page = 1, perPage = 20, category = 'all', status = 'all', priority = '' } = {}) {
    const qs = buildQueryString({
      page,
      per_page: perPage,
      category: category === 'all' || category === 'unread' ? undefined : category,
      status: category === 'unread' ? 'unread' : status,
      priority: priority || undefined,
    });
    const res = await apiRequest(`/api/notifications${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      notifications: res.data?.notifications || [],
      unreadCount: res.data?.unread_count ?? 0,
      meta: res.meta || { page: 1, per_page: perPage, total: 0, total_pages: 1 },
    };
  },

  async getUnreadCount() {
    const data = await apiRequest('/api/notifications/unread-count', {
      method: 'GET',
      auth: true,
    });
    return data?.unread_count ?? 0;
  },

  markRead(notificationId) {
    return apiRequest(`/api/notifications/${notificationId}/read`, {
      method: 'PATCH',
      auth: true,
    });
  },

  markAllRead() {
    return apiRequest('/api/notifications/read-all', {
      method: 'PATCH',
      auth: true,
    });
  },

  remove(notificationId) {
    return apiRequest(`/api/notifications/${notificationId}`, {
      method: 'DELETE',
      auth: true,
    });
  },

  clearRead() {
    return apiRequest('/api/notifications/read', {
      method: 'DELETE',
      auth: true,
    });
  },

  /**
   * Subscribe to authenticated user's real-time PostgreSQL notification events via Supabase Realtime.
   * Always filters strictly to user_id=eq.<userId> and returns an unsubscribe cleanup function.
   */
  subscribeToUserNotifications({ userId, onInsert, onUpdate, onDelete, onStatusChange } = {}) {
    if (!userId || !isSupabaseConfigured || !supabase || typeof supabase.channel !== 'function') {
      onStatusChange?.('POLLING');
      return () => {};
    }

    const channelName = `fintrace-notifications-${userId}`;
    const channel = supabase
      .channel(channelName)
      .on(
        'postgres_changes',
        {
          event: 'INSERT',
          schema: 'public',
          table: 'notifications',
          filter: `user_id=eq.${userId}`,
        },
        (payload) => {
          if (payload?.new?.user_id === userId) {
            onInsert?.(payload.new);
          }
        }
      )
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'notifications',
          filter: `user_id=eq.${userId}`,
        },
        (payload) => {
          if (payload?.new?.user_id === userId) {
            onUpdate?.(payload.new, payload.old);
          }
        }
      )
      .on(
        'postgres_changes',
        {
          event: 'DELETE',
          schema: 'public',
          table: 'notifications',
          filter: `user_id=eq.${userId}`,
        },
        (payload) => {
          if (payload?.old?.id) {
            onDelete?.(payload.old);
          }
        }
      )
      .subscribe((status) => {
        onStatusChange?.(status);
      });

    return () => {
      try {
        supabase.removeChannel?.(channel);
      } catch {
        // Ignore teardown errors during unmount/logout
      }
    };
  },
};
