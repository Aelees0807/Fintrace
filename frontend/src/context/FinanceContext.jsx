import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { INITIAL_MOCK_CATEGORIES } from '../data/categories';
import { INITIAL_MOCK_TRANSACTIONS } from '../data/transactions';
import {
  INITIAL_MOCK_EMAIL_REPORTS,
  INITIAL_MOCK_NOTIFICATIONS,
  INITIAL_MOCK_PREFERENCES,
  INITIAL_MOCK_USER,
} from '../data/user';

const FinanceContext = createContext(null);

export function FinanceProvider({ children }) {
  // Phase 1 mock state — cleanly structured for Phase 3/4 API replacement
  const [transactions, setTransactions] = useState(INITIAL_MOCK_TRANSACTIONS);
  const [categories, setCategories] = useState(INITIAL_MOCK_CATEGORIES);
  const [user, setUser] = useState(INITIAL_MOCK_USER);
  const [preferences, setPreferences] = useState(INITIAL_MOCK_PREFERENCES);
  const [emailReportSettings, setEmailReportSettings] = useState(INITIAL_MOCK_EMAIL_REPORTS);
  const [notifications, setNotifications] = useState(INITIAL_MOCK_NOTIFICATIONS);

  // Global Add/Edit Transaction modal state so any screen (+ Add Transaction) can open it
  const [txnModalState, setTxnModalState] = useState({ open: false, transaction: null });

  // Apply light/dark theme attribute on document root (light is default)
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', preferences.theme || 'light');
  }, [preferences.theme]);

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

  const updateUserProfile = useCallback((updates) => {
    setUser((prev) => {
      const nextName = updates.name ?? prev.name;
      const initials = nextName
        .split(' ')
        .filter(Boolean)
        .slice(0, 2)
        .map((p) => p[0].toUpperCase())
        .join('') || 'U';
      return { ...prev, ...updates, initials };
    });
  }, []);

  const updatePreferences = useCallback((updates) => {
    setPreferences((prev) => ({ ...prev, ...updates }));
  }, []);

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
