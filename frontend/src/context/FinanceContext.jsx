import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { DEFAULT_UI_PREFERENCES } from '../data/user';
import { categoryService } from '../services/categoryService';
import { transactionService } from '../services/transactionService';
import { budgetService } from '../services/budgetService';
import { recurringTransactionService } from '../services/recurringTransactionService';
import { notificationService } from '../services/notificationService';
import { notificationPreferenceService } from '../services/notificationPreferenceService';
import { useAuth } from './AuthContext';

const FinanceContext = createContext(null);

function computeInitials(name, email) {
  const source = (name || '').trim() || (email || '').split('@')[0] || 'U';
  return (
    source
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0].toUpperCase())
      .join('') || 'U'
  );
}

export function FinanceProvider({ children }) {
  const {
    user: authUser,
    profile,
    isAuthenticated,
    isEmailVerified,
    updateProfile: updateAuthProfile,
  } = useAuth();

  const [categories, setCategories] = useState([]);
  const [categoriesLoading, setCategoriesLoading] = useState(false);
  const [categoriesError, setCategoriesError] = useState(null);

  const [recentTransactions, setRecentTransactions] = useState([]);
  const [recentTotalCount, setRecentTotalCount] = useState(0);
  const [recentLoading, setRecentLoading] = useState(false);
  const [recentError, setRecentError] = useState(null);

  // Incremented after every transaction/category mutation so pages refetch consistently
  const [dataVersion, setDataVersion] = useState(0);

  const [preferences, setPreferences] = useState(() => {
    const savedTheme =
      typeof window !== 'undefined' ? window.localStorage.getItem('fintrace_theme') : null;
    return {
      ...DEFAULT_UI_PREFERENCES,
      theme: savedTheme === 'dark' ? 'dark' : 'light',
    };
  });
  const [notifications, setNotifications] = useState([]);
  const [totalUnreadNotifications, setTotalUnreadNotifications] = useState(0);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [realtimeStatus, setRealtimeStatus] = useState('IDLE');
  const [notificationPrefs, setNotificationPrefs] = useState(null);

  const [budgetAlerts, setBudgetAlerts] = useState([]);
  const [unreadAlertCount, setUnreadAlertCount] = useState(0);
  const [budgetAlertsEnabled, setBudgetAlertsEnabled] = useState(true);
  const [recurringReminders, setRecurringReminders] = useState([]);
  const [unreadReminderCount, setUnreadReminderCount] = useState(0);
  const [recurringRemindersEnabled, setRecurringRemindersEnabled] = useState(true);
  const [txnModalState, setTxnModalState] = useState({ open: false, transaction: null });

  // Sync currency & date_format from verified backend profile
  useEffect(() => {
    if (profile) {
      setPreferences((prev) => ({
        ...prev,
        currency: profile.currency || prev.currency,
        dateFormat: profile.date_format || prev.dateFormat,
      }));
    }
  }, [profile]);

  const refreshCategories = useCallback(async () => {
    if (!isAuthenticated || !isEmailVerified) {
      setCategories([]);
      setCategoriesError(null);
      return [];
    }
    setCategoriesLoading(true);
    setCategoriesError(null);
    try {
      const items = await categoryService.list();
      setCategories(items);
      return items;
    } catch (err) {
      setCategoriesError(err.message || 'Unable to load categories.');
      return [];
    } finally {
      setCategoriesLoading(false);
    }
  }, [isAuthenticated, isEmailVerified]);

  const refreshRecentTransactions = useCallback(async () => {
    if (!isAuthenticated || !isEmailVerified) {
      setRecentTransactions([]);
      setRecentTotalCount(0);
      setRecentError(null);
      return [];
    }
    setRecentLoading(true);
    setRecentError(null);
    try {
      const res = await transactionService.list({
        page: 1,
        per_page: 6,
        sort_by: 'transaction_date',
        sort_order: 'desc',
      });
      setRecentTransactions(res.items);
      setRecentTotalCount(res.meta?.total ?? res.items.length);
      return res.items;
    } catch (err) {
      setRecentError(err.message || 'Unable to load recent transactions.');
      return [];
    } finally {
      setRecentLoading(false);
    }
  }, [isAuthenticated, isEmailVerified]);

  const refreshBudgetAlerts = useCallback(async () => {
    if (!isAuthenticated || !isEmailVerified) {
      setBudgetAlerts([]);
      setUnreadAlertCount(0);
      return [];
    }
    try {
      const res = await budgetService.listAlerts({ page: 1, per_page: 10 });
      setBudgetAlerts(res.alerts || []);
      setUnreadAlertCount(res.unreadCount ?? 0);
      setBudgetAlertsEnabled(res.budgetAlertsEnabled ?? true);
      return res.alerts || [];
    } catch {
      return [];
    }
  }, [isAuthenticated, isEmailVerified]);

  const refreshRecurringReminders = useCallback(async () => {
    if (!isAuthenticated || !isEmailVerified) {
      setRecurringReminders([]);
      setUnreadReminderCount(0);
      return [];
    }
    try {
      const res = await recurringTransactionService.listReminders({ page: 1, per_page: 10 });
      setRecurringReminders(res.reminders || []);
      setUnreadReminderCount(res.unreadCount ?? 0);
      setRecurringRemindersEnabled(res.recurringRemindersEnabled ?? true);
      return res.reminders || [];
    } catch {
      return [];
    }
  }, [isAuthenticated, isEmailVerified]);

  const refreshNotifications = useCallback(async () => {
    if (!isAuthenticated || !isEmailVerified) {
      setNotifications([]);
      setTotalUnreadNotifications(0);
      return [];
    }
    setNotificationsLoading(true);
    try {
      const res = await notificationService.list({ page: 1, perPage: 25 });
      setNotifications(res.notifications || []);
      setTotalUnreadNotifications(res.unreadCount ?? 0);
      return res.notifications || [];
    } catch {
      return [];
    } finally {
      setNotificationsLoading(false);
    }
  }, [isAuthenticated, isEmailVerified]);

  const refreshNotificationPreferences = useCallback(async () => {
    if (!isAuthenticated || !isEmailVerified) {
      setNotificationPrefs(null);
      return null;
    }
    try {
      const prefs = await notificationPreferenceService.get();
      setNotificationPrefs(prefs);
      return prefs;
    } catch {
      return null;
    }
  }, [isAuthenticated, isEmailVerified]);

  // Fetch real categories, transactions, alerts, reminders & centralized notifications on login; clear on logout
  useEffect(() => {
    if (isAuthenticated && isEmailVerified) {
      refreshCategories();
      refreshRecentTransactions();
      refreshBudgetAlerts();
      refreshRecurringReminders();
      refreshNotifications();
      refreshNotificationPreferences();
    } else {
      setCategories([]);
      setCategoriesError(null);
      setRecentTransactions([]);
      setRecentTotalCount(0);
      setRecentError(null);
      setBudgetAlerts([]);
      setUnreadAlertCount(0);
      setRecurringReminders([]);
      setUnreadReminderCount(0);
      setNotifications([]);
      setTotalUnreadNotifications(0);
      setNotificationPrefs(null);
      setRealtimeStatus('IDLE');
    }
  }, [
    isAuthenticated,
    isEmailVerified,
    refreshCategories,
    refreshRecentTransactions,
    refreshBudgetAlerts,
    refreshRecurringReminders,
    refreshNotifications,
    refreshNotificationPreferences,
  ]);

  // Supabase Realtime subscription scoped to authenticated user + safe logout cleanup
  useEffect(() => {
    const uid = authUser?.id;
    if (!isAuthenticated || !isEmailVerified || !uid) {
      setRealtimeStatus('IDLE');
      return undefined;
    }

    const unsubscribe = notificationService.subscribeToUserNotifications({
      userId: uid,
      onStatusChange: (status) => {
        setRealtimeStatus(status);
      },
      onInsert: (row) => {
        setNotifications((prev) => {
          if (prev.some((item) => item.id === row.id)) return prev;
          return [row, ...prev].slice(0, 25);
        });
        if (!row.is_read) {
          setTotalUnreadNotifications((c) => c + 1);
        }
      },
      onUpdate: (nextRow) => {
        setNotifications((prev) => {
          const prevItem = prev.find((item) => item.id === nextRow.id);
          if (prevItem && !prevItem.is_read && nextRow.is_read) {
            setTotalUnreadNotifications((c) => Math.max(0, c - 1));
          } else if (prevItem && prevItem.is_read && !nextRow.is_read) {
            setTotalUnreadNotifications((c) => c + 1);
          }
          return prev.map((item) => (item.id === nextRow.id ? { ...item, ...nextRow } : item));
        });
      },
      onDelete: (oldRow) => {
        setNotifications((prev) => {
          const target = prev.find((item) => item.id === oldRow.id);
          if (target && !target.is_read) {
            setTotalUnreadNotifications((c) => Math.max(0, c - 1));
          }
          return prev.filter((item) => item.id !== oldRow.id);
        });
      },
    });

    return () => {
      unsubscribe?.();
      setRealtimeStatus('IDLE');
    };
  }, [authUser?.id, isAuthenticated, isEmailVerified]);

  // Efficient polling fallback whenever Realtime is not SUBSCRIBED (e.g. network drop or disabled)
  useEffect(() => {
    if (!isAuthenticated || !isEmailVerified || realtimeStatus === 'SUBSCRIBED') {
      return undefined;
    }
    const timer = window.setInterval(() => {
      refreshNotifications();
    }, 45000);
    return () => window.clearInterval(timer);
  }, [isAuthenticated, isEmailVerified, realtimeStatus, refreshNotifications]);

  // Apply light/dark theme attribute on document root (light is default)
  useEffect(() => {
    const theme = preferences.theme || 'light';
    document.documentElement.setAttribute('data-theme', theme);
    if (typeof window !== 'undefined') {
      window.localStorage.setItem('fintrace_theme', theme);
    }
  }, [preferences.theme]);

  const user = useMemo(() => {
    const displayName =
      profile?.full_name ||
      authUser?.user_metadata?.full_name ||
      authUser?.email?.split('@')[0] ||
      'Account User';
    const email = profile?.email || authUser?.email || '';
    return {
      id: profile?.id || authUser?.id || '',
      name: displayName,
      email,
      avatarUrl: profile?.avatar_url || null,
      timezone: profile?.timezone || 'Asia/Kolkata',
      initials: computeInitials(displayName, email),
      roleLabel: isAuthenticated ? 'Verified Account' : 'Guest',
    };
  }, [profile, authUser, isAuthenticated]);

  const openAddTransactionModal = useCallback(() => {
    setTxnModalState({ open: true, transaction: null });
  }, []);

  const openEditTransactionModal = useCallback((transaction) => {
    setTxnModalState({ open: true, transaction });
  }, []);

  const closeTransactionModal = useCallback(() => {
    setTxnModalState({ open: false, transaction: null });
  }, []);

  const bumpDataVersionAndRefresh = useCallback(async () => {
    setDataVersion((v) => v + 1);
    await Promise.all([
      refreshRecentTransactions(),
      refreshCategories(),
      refreshBudgetAlerts(),
      refreshRecurringReminders(),
      refreshNotifications(),
    ]);
  }, [
    refreshRecentTransactions,
    refreshCategories,
    refreshBudgetAlerts,
    refreshRecurringReminders,
    refreshNotifications,
  ]);

  const addTransaction = useCallback(
    async (payload) => {
      const created = await transactionService.create(payload);
      await bumpDataVersionAndRefresh();
      return created;
    },
    [bumpDataVersionAndRefresh]
  );

  const updateTransaction = useCallback(
    async (id, updates) => {
      const updated = await transactionService.update(id, updates);
      await bumpDataVersionAndRefresh();
      return updated;
    },
    [bumpDataVersionAndRefresh]
  );

  const deleteTransaction = useCallback(
    async (id) => {
      const res = await transactionService.remove(id);
      await bumpDataVersionAndRefresh();
      return res;
    },
    [bumpDataVersionAndRefresh]
  );

  const addCategory = useCallback(
    async (payload) => {
      const created = await categoryService.create(payload);
      await refreshCategories();
      return created;
    },
    [refreshCategories]
  );

  const updateCategory = useCallback(
    async (id, updates) => {
      const updated = await categoryService.update(id, updates);
      await Promise.all([refreshCategories(), refreshRecentTransactions()]);
      setDataVersion((v) => v + 1);
      return updated;
    },
    [refreshCategories, refreshRecentTransactions]
  );

  const deleteCategory = useCallback(
    async (id, reassignTo = null) => {
      const result = await categoryService.remove(id, reassignTo);
      await bumpDataVersionAndRefresh();
      return result;
    },
    [bumpDataVersionAndRefresh]
  );

  const updateUserProfile = useCallback(
    async (updates) => {
      const apiPayload = {};
      if (updates.name !== undefined) apiPayload.full_name = updates.name;
      if (updates.avatarUrl !== undefined) apiPayload.avatar_url = updates.avatarUrl || null;
      if (updates.timezone !== undefined) apiPayload.timezone = updates.timezone;

      if (isAuthenticated && Object.keys(apiPayload).length > 0) {
        return updateAuthProfile(apiPayload);
      }
      return null;
    },
    [isAuthenticated, updateAuthProfile]
  );

  const updatePreferences = useCallback(
    async (updates) => {
      setPreferences((prev) => ({ ...prev, ...updates }));

      const apiPayload = {};
      if (updates.currency !== undefined) apiPayload.currency = updates.currency;
      if (updates.dateFormat !== undefined) apiPayload.date_format = updates.dateFormat;

      if (isAuthenticated && Object.keys(apiPayload).length > 0) {
        return updateAuthProfile(apiPayload);
      }
      return null;
    },
    [isAuthenticated, updateAuthProfile]
  );

  const toggleTheme = useCallback(() => {
    setPreferences((prev) => ({
      ...prev,
      theme: prev.theme === 'dark' ? 'light' : 'dark',
    }));
  }, []);

  const markNotificationRead = useCallback(
    async (id) => {
      let wasUnread = false;
      setNotifications((prev) =>
        prev.map((n) => {
          if (n.id === id) {
            wasUnread = !n.is_read;
            return { ...n, is_read: true };
          }
          return n;
        })
      );
      if (wasUnread) {
        setTotalUnreadNotifications((c) => Math.max(0, c - 1));
      }
      try {
        await notificationService.markRead(id);
      } catch {
        await refreshNotifications();
      }
    },
    [refreshNotifications]
  );

  const markAllNotificationsRead = useCallback(async () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    setTotalUnreadNotifications(0);
    try {
      await notificationService.markAllRead();
      await Promise.allSettled([
        budgetService.markAllAlertsRead(),
        recurringTransactionService.markAllRemindersRead(),
      ]);
      await Promise.all([refreshBudgetAlerts(), refreshRecurringReminders()]);
    } catch {
      await refreshNotifications();
    }
  }, [refreshNotifications, refreshBudgetAlerts, refreshRecurringReminders]);

  const deleteNotification = useCallback(
    async (id) => {
      let wasUnread = false;
      setNotifications((prev) => {
        const target = prev.find((n) => n.id === id);
        if (target && !target.is_read) wasUnread = true;
        return prev.filter((n) => n.id !== id);
      });
      if (wasUnread) {
        setTotalUnreadNotifications((c) => Math.max(0, c - 1));
      }
      try {
        await notificationService.remove(id);
      } catch {
        await refreshNotifications();
      }
    },
    [refreshNotifications]
  );

  const clearReadNotifications = useCallback(async () => {
    const res = await notificationService.clearRead();
    await refreshNotifications();
    return res;
  }, [refreshNotifications]);

  const updateNotificationPreferences = useCallback(
    async (payload) => {
      const updated = await notificationPreferenceService.update(payload);
      setNotificationPrefs(updated);
      setBudgetAlertsEnabled(Boolean(updated.budget_alerts));
      setRecurringRemindersEnabled(Boolean(updated.recurring_reminders));
      return updated;
    },
    []
  );

  const sendTestNotification = useCallback(
    async (channel = 'both', category = 'budgets') => {
      const res = await notificationPreferenceService.sendTest(channel, category);
      await refreshNotifications();
      return res;
    },
    [refreshNotifications]
  );

  const toggleBudgetAlerts = useCallback(
    async (nextEnabled) => {
      const res = await budgetService.updateAlertPreferences(nextEnabled);
      setBudgetAlertsEnabled(Boolean(res.budget_alerts_enabled));
      await Promise.all([refreshBudgetAlerts(), refreshNotificationPreferences()]);
      return res;
    },
    [refreshBudgetAlerts, refreshNotificationPreferences]
  );

  const markRecurringReminderRead = useCallback(
    async (reminderId) => {
      await recurringTransactionService.markReminderRead(reminderId);
      await refreshRecurringReminders();
    },
    [refreshRecurringReminders]
  );

  const markAllRecurringRemindersRead = useCallback(async () => {
    await recurringTransactionService.markAllRemindersRead();
    await refreshRecurringReminders();
  }, [refreshRecurringReminders]);

  const toggleRecurringReminders = useCallback(
    async (nextEnabled) => {
      const res = await recurringTransactionService.updateReminderPreferences(nextEnabled);
      setRecurringRemindersEnabled(Boolean(res.recurring_reminders_enabled));
      await Promise.all([refreshRecurringReminders(), refreshNotificationPreferences()]);
      return res;
    },
    [refreshRecurringReminders, refreshNotificationPreferences]
  );

  const categoryMap = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);

  const value = useMemo(
    () => ({
      transactions: recentTransactions,
      recentTransactions,
      recentTotalCount,
      recentLoading,
      recentError,
      categories,
      categoriesLoading,
      categoriesError,
      categoryMap,
      dataVersion,
      user,
      preferences,
      notifications,
      totalUnreadNotifications,
      notificationsLoading,
      realtimeStatus,
      notificationPrefs,
      budgetAlerts,
      unreadAlertCount,
      budgetAlertsEnabled,
      recurringReminders,
      unreadReminderCount,
      recurringRemindersEnabled,
      txnModalState,
      openAddTransactionModal,
      openEditTransactionModal,
      closeTransactionModal,
      refreshCategories,
      refreshRecentTransactions,
      refreshBudgetAlerts,
      refreshRecurringReminders,
      refreshNotifications,
      refreshNotificationPreferences,
      bumpDataVersionAndRefresh,
      addTransaction,
      updateTransaction,
      deleteTransaction,
      addCategory,
      updateCategory,
      deleteCategory,
      updateUserProfile,
      updatePreferences,
      toggleTheme,
      markNotificationRead,
      markAllNotificationsRead,
      deleteNotification,
      clearReadNotifications,
      updateNotificationPreferences,
      sendTestNotification,
      toggleBudgetAlerts,
      markRecurringReminderRead,
      markAllRecurringRemindersRead,
      toggleRecurringReminders,
    }),
    [
      recentTransactions,
      recentTotalCount,
      recentLoading,
      recentError,
      categories,
      categoriesLoading,
      categoriesError,
      categoryMap,
      dataVersion,
      user,
      preferences,
      notifications,
      totalUnreadNotifications,
      notificationsLoading,
      realtimeStatus,
      notificationPrefs,
      budgetAlerts,
      unreadAlertCount,
      budgetAlertsEnabled,
      recurringReminders,
      unreadReminderCount,
      recurringRemindersEnabled,
      txnModalState,
      openAddTransactionModal,
      openEditTransactionModal,
      closeTransactionModal,
      refreshCategories,
      refreshRecentTransactions,
      refreshBudgetAlerts,
      refreshRecurringReminders,
      refreshNotifications,
      refreshNotificationPreferences,
      bumpDataVersionAndRefresh,
      addTransaction,
      updateTransaction,
      deleteTransaction,
      addCategory,
      updateCategory,
      deleteCategory,
      updateUserProfile,
      updatePreferences,
      toggleTheme,
      markNotificationRead,
      markAllNotificationsRead,
      deleteNotification,
      clearReadNotifications,
      updateNotificationPreferences,
      sendTestNotification,
      toggleBudgetAlerts,
      markRecurringReminderRead,
      markAllRecurringRemindersRead,
      toggleRecurringReminders,
    ]
  );

  return <FinanceContext.Provider value={value}>{children}</FinanceContext.Provider>;
}

export function useFinance() {
  const ctx = useContext(FinanceContext);
  if (!ctx) {
    throw new Error('useFinance must be used within FinanceProvider');
  }
  return ctx;
}
