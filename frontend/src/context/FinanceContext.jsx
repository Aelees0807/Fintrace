import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { INITIAL_MOCK_CATEGORIES } from '../data/categories';
import { INITIAL_MOCK_TRANSACTIONS } from '../data/transactions';
import {
  INITIAL_MOCK_EMAIL_REPORTS,
  INITIAL_MOCK_NOTIFICATIONS,
  INITIAL_MOCK_PREFERENCES,
} from '../data/user';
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
  const { user: authUser, profile, isAuthenticated, updateProfile: updateAuthProfile } = useAuth();

  // Phase 1 mock ledger remains for Dashboard/Transactions/Categories until Phase 4
  const [transactions, setTransactions] = useState(INITIAL_MOCK_TRANSACTIONS);
  const [categories, setCategories] = useState(INITIAL_MOCK_CATEGORIES);
  const [preferences, setPreferences] = useState(() => {
    const savedTheme = typeof window !== 'undefined' ? window.localStorage.getItem('fintrace_theme') : null;
    return {
      ...INITIAL_MOCK_PREFERENCES,
      theme: savedTheme === 'dark' ? 'dark' : 'light',
    };
  });
  const [emailReportSettings, setEmailReportSettings] = useState(INITIAL_MOCK_EMAIL_REPORTS);
  const [notifications, setNotifications] = useState(INITIAL_MOCK_NOTIFICATIONS);

  const [txnModalState, setTxnModalState] = useState({ open: false, transaction: null });

  // Sync currency & date_format from verified backend profile when loaded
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

  // Reset user-scoped state cleanly on logout
  useEffect(() => {
    if (!isAuthenticated) {
      setTransactions(INITIAL_MOCK_TRANSACTIONS);
      setCategories(INITIAL_MOCK_CATEGORIES);
    }
  }, [isAuthenticated]);

  // Apply light/dark theme attribute on document root (light is default)
  useEffect(() => {
    const theme = preferences.theme || 'light';
    document.documentElement.setAttribute('data-theme', theme);
    if (typeof window !== 'undefined') {
      window.localStorage.setItem('fintrace_theme', theme);
    }
  }, [preferences.theme]);

  // Real authenticated user identity (never uses static mock user when logged in)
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

  const addTransaction = useCallback((payload) => {
    const newTxn = {
      ...payload,
      id: `txn-${Date.now()}`,
      amount: Number(Number(payload.amount).toFixed(2)),
    };
    setTransactions((prev) => [newTxn, ...prev]);
    return newTxn;
  }, []);

  const updateTransaction = useCallback((id, updates) => {
    setTransactions((prev) =>
      prev.map((t) =>
        t.id === id
          ? {
              ...t,
              ...updates,
              amount: Number(Number(updates.amount).toFixed(2)),
            }
          : t
      )
    );
  }, []);

  const deleteTransaction = useCallback((id) => {
    setTransactions((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const addCategory = useCallback((payload) => {
    const newCat = {
      id: `cat-${Date.now()}`,
      name: payload.name.trim(),
      type: payload.type,
      icon: payload.icon || 'circle-dot',
      color: payload.color || '#0F766E',
      isSystem: false,
    };
    setCategories((prev) => [...prev, newCat]);
    return newCat;
  }, []);

  const updateCategory = useCallback((id, updates) => {
    setCategories((prev) =>
      prev.map((c) =>
        c.id === id && !c.isSystem
          ? { ...c, ...updates, name: updates.name ? updates.name.trim() : c.name }
          : c
      )
    );
  }, []);

  const deleteCategory = useCallback(
    (id) => {
      const target = categories.find((c) => c.id === id);
      if (!target || target.isSystem) {
        return { ok: false, reason: 'System default categories cannot be deleted.' };
      }
      const inUse = transactions.some((t) => t.categoryId === id);
      if (inUse) {
        return {
          ok: false,
          reason: 'Cannot delete a category that has existing transactions. Reassign or delete those transactions first.',
        };
      }
      setCategories((prev) => prev.filter((c) => c.id !== id));
      return { ok: true };
    },
    [categories, transactions]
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

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const categoryMap = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);

  const value = useMemo(
    () => ({
      transactions,
      categories,
      categoryMap,
      user,
      preferences,
      emailReportSettings,
      notifications,
      txnModalState,
      openAddTransactionModal,
      openEditTransactionModal,
      closeTransactionModal,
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
      markAllNotificationsRead,
    }),
    [
      transactions,
      categories,
      categoryMap,
      user,
      preferences,
      emailReportSettings,
      notifications,
      txnModalState,
      openAddTransactionModal,
      openEditTransactionModal,
      closeTransactionModal,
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
      markAllNotificationsRead,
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
