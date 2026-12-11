import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  INITIAL_MOCK_EMAIL_REPORTS,
  INITIAL_MOCK_PREFERENCES,
} from '../data/user';
import { categoryService } from '../services/categoryService';
import { transactionService } from '../services/transactionService';
import { budgetService } from '../services/budgetService';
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
      ...INITIAL_MOCK_PREFERENCES,
      theme: savedTheme === 'dark' ? 'dark' : 'light',
    };
  });
  const [emailReportSettings, setEmailReportSettings] = useState(INITIAL_MOCK_EMAIL_REPORTS);
  const [budgetAlerts, setBudgetAlerts] = useState([]);
  const [unreadAlertCount, setUnreadAlertCount] = useState(0);
  const [budgetAlertsEnabled, setBudgetAlertsEnabled] = useState(true);
  const [txnModalState, setTxnModalState] = useState({ open: false, transaction: null });

  // Sync currency & date_format from verified backend profile
  useEffect(() => {
    if (profile) {
      setPreferences((prev) => ({
        ...prev,
        currency: profile.currency || prev.currency,
        dateFormat: profile.date_format || prev.dateFormat,
      }));
      if (profile.email) {
        setEmailReportSettings((prev) => ({ ...prev, email: profile.email }));
      }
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
      // Non-blocking in case Phase 6 SQL migration has not yet been applied
      return [];
    }
  }, [isAuthenticated, isEmailVerified]);

  // Fetch real categories, recent transactions & budget alerts on login; clear on logout
  useEffect(() => {
    if (isAuthenticated && isEmailVerified) {
      refreshCategories();
      refreshRecentTransactions();
      refreshBudgetAlerts();
    } else {
      setCategories([]);
      setCategoriesError(null);
      setRecentTransactions([]);
      setRecentTotalCount(0);
      setRecentError(null);
      setBudgetAlerts([]);
      setUnreadAlertCount(0);
    }
  }, [isAuthenticated, isEmailVerified, refreshCategories, refreshRecentTransactions, refreshBudgetAlerts]);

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
    await Promise.all([refreshRecentTransactions(), refreshCategories(), refreshBudgetAlerts()]);
  }, [refreshRecentTransactions, refreshCategories, refreshBudgetAlerts]);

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

  const updateEmailReportSettings = useCallback((updates) => {
    setEmailReportSettings((prev) => ({ ...prev, ...updates }));
  }, []);

  const markNotificationRead = useCallback(
    async (alertId) => {
      try {
        await budgetService.markAlertRead(alertId);
        await refreshBudgetAlerts();
      } catch {
        setBudgetAlerts((prev) =>
          prev.map((a) => (a.id === alertId ? { ...a, is_read: true } : a))
        );
      }
    },
    [refreshBudgetAlerts]
  );

  const markAllNotificationsRead = useCallback(async () => {
    try {
      await budgetService.markAllAlertsRead();
      await refreshBudgetAlerts();
    } catch {
      setBudgetAlerts((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadAlertCount(0);
    }
  }, [refreshBudgetAlerts]);

  const toggleBudgetAlerts = useCallback(
    async (nextEnabled) => {
      const res = await budgetService.updateAlertPreferences(nextEnabled);
      setBudgetAlertsEnabled(Boolean(res.budget_alerts_enabled));
      await refreshBudgetAlerts();
      return res;
    },
    [refreshBudgetAlerts]
  );

  const notifications = useMemo(
    () =>
      budgetAlerts.map((a) => ({
        id: a.id,
        title: a.title,
        message: a.message,
        read: Boolean(a.is_read),
        level: a.alert_level,
        time: a.created_at ? a.created_at.slice(0, 10) : '',
      })),
    [budgetAlerts]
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
      emailReportSettings,
      notifications,
      budgetAlerts,
      unreadAlertCount,
      budgetAlertsEnabled,
      txnModalState,
      openAddTransactionModal,
      openEditTransactionModal,
      closeTransactionModal,
      refreshCategories,
      refreshRecentTransactions,
      refreshBudgetAlerts,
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
      updateEmailReportSettings,
      markNotificationRead,
      markAllNotificationsRead,
      toggleBudgetAlerts,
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
      emailReportSettings,
      notifications,
      budgetAlerts,
      unreadAlertCount,
      budgetAlertsEnabled,
      txnModalState,
      openAddTransactionModal,
      openEditTransactionModal,
      closeTransactionModal,
      refreshCategories,
      refreshRecentTransactions,
      refreshBudgetAlerts,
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
      updateEmailReportSettings,
      markNotificationRead,
      markAllNotificationsRead,
      toggleBudgetAlerts,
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
