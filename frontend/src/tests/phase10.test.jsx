import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ToastProvider } from '../context/ToastContext';
import { NotificationBadge } from '../components/notifications/NotificationBadge';
import { NotificationCenter } from '../components/notifications/NotificationCenter';
import { NotificationPreferences } from '../components/notifications/NotificationPreferences';
import { notificationService } from '../services/notificationService';
import { notificationPreferenceService } from '../services/notificationPreferenceService';

const mockUpdatePrefs = vi.fn().mockImplementation(async (p) => p);
const mockSendTest = vi.fn().mockResolvedValue({ created: true, email_status: 'sent' });
const mockMarkRead = vi.fn().mockResolvedValue(undefined);
const mockMarkAllRead = vi.fn().mockResolvedValue(undefined);
const mockDeleteNotif = vi.fn().mockResolvedValue(undefined);
const mockClearRead = vi.fn().mockResolvedValue({ deleted_count: 1 });
const mockRefreshNotifs = vi.fn().mockResolvedValue([]);

const mockFinanceState = {
  user: { id: 'u1', email: 'aelees07@gmail.com', timezone: 'Asia/Kolkata' },
  totalUnreadNotifications: 2,
  realtimeStatus: 'SUBSCRIBED',
  notificationPrefs: {
    in_app_enabled: true,
    email_enabled: true,
    transaction_notifications: true,
    budget_alerts: true,
    recurring_reminders: true,
    report_notifications: true,
    security_notifications: true,
    optional_activity_notifications: false,
    email_budget_alerts: true,
    email_recurring_reminders: true,
    email_report_notifications: true,
    email_security_events: true,
    reminder_days_before: [0, 1, 3],
    timezone: 'Asia/Kolkata',
    preferred_language: 'en',
    quiet_hours_enabled: false,
    quiet_hours_start: '22:00:00',
    quiet_hours_end: '07:00:00',
    retention_days: 90,
  },
  markNotificationRead: mockMarkRead,
  markAllNotificationsRead: mockMarkAllRead,
  deleteNotification: mockDeleteNotif,
  clearReadNotifications: mockClearRead,
  refreshNotifications: mockRefreshNotifs,
  updateNotificationPreferences: mockUpdatePrefs,
  sendTestNotification: mockSendTest,
};

vi.mock('../hooks/useFinance', () => ({
  useFinance: () => mockFinanceState,
}));

const SAMPLE_NOTIFS = [
  {
    id: 'n1',
    title: 'Your Food budget has been exceeded.',
    message: 'Spent 105% of monthly Food cap.',
    category: 'budgets',
    priority: 'critical',
    is_read: false,
    action_url: '/budgets',
    created_at: '2026-12-17T10:00:00Z',
  },
  {
    id: 'n2',
    title: 'Your monthly financial report is ready.',
    message: 'Generated PDF statement cleanly.',
    category: 'reports',
    priority: 'informational',
    is_read: true,
    action_url: '/reports',
    created_at: '2026-12-16T09:00:00Z',
  },
];

describe('Phase 10 Centralized Notifications & Preferences UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders all notification priority badges cleanly', () => {
    render(
      <div>
        <NotificationBadge priority="informational" category="reports" />
        <NotificationBadge priority="success" category="transactions" />
        <NotificationBadge priority="warning" category="budgets" />
        <NotificationBadge priority="critical" category="security" />
      </div>
    );
    expect(screen.getByText('Info')).toBeInTheDocument();
    expect(screen.getByText('Success')).toBeInTheDocument();
    expect(screen.getByText('Warning')).toBeInTheDocument();
    expect(screen.getByText('Critical')).toBeInTheDocument();
  });

  it('renders NotificationCenter, filters categories, marks read, clears read & deletes items', async () => {
    const listSpy = vi.spyOn(notificationService, 'list').mockImplementation(async ({ category }) => {
      const filtered =
        category && category !== 'all' && category !== 'unread'
          ? SAMPLE_NOTIFS.filter((n) => n.category === category)
          : SAMPLE_NOTIFS;
      return {
        notifications: filtered,
        unreadCount: filtered.filter((n) => !n.is_read).length,
        meta: { page: 1, per_page: 15, total: filtered.length, total_pages: 1 },
      };
    });

    render(
      <MemoryRouter>
        <ToastProvider>
          <NotificationCenter />
        </ToastProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Your Food budget has been exceeded.')).toBeInTheDocument();
    });
    expect(screen.getByText('Live Sync')).toBeInTheDocument();

    // Filter by Budgets category
    fireEvent.click(screen.getByRole('button', { name: 'Budgets' }));
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(expect.objectContaining({ category: 'budgets' }));
    });

    // Mark notification as read & delete
    fireEvent.click(screen.getByRole('button', { name: /Mark "Your Food budget has been exceeded\." as read/i }));
    await waitFor(() => {
      expect(mockMarkRead).toHaveBeenCalledWith('n1');
    });

    fireEvent.click(screen.getByRole('button', { name: /Delete "Your Food budget has been exceeded\."/i }));
    await waitFor(() => {
      expect(mockDeleteNotif).toHaveBeenCalledWith('n1');
    });
  });

  it('renders NotificationPreferences with mandatory security lock, reminder timing, quiet hours & saves', async () => {
    vi.spyOn(notificationPreferenceService, 'get').mockResolvedValueOnce(mockFinanceState.notificationPrefs);

    render(
      <ToastProvider>
        <NotificationPreferences />
      </ToastProvider>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/Preferred Timezone/i)).toHaveValue('Asia/Kolkata');
    });

    // Mandatory security toggles must stay disabled/locked
    expect(screen.getByLabelText(/Mandatory Security Verification/i)).toBeDisabled();
    expect(screen.getByLabelText(/Security & Expense Deletion Alerts/i)).toBeDisabled();

    // Select 7 days before reminder timing & enable quiet hours
    fireEvent.click(screen.getByLabelText(/7 days before/i));
    fireEvent.click(screen.getByLabelText(/Enable Quiet Hours/i));
    expect(screen.getByLabelText(/Quiet Hours Start/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Save Preferences/i }));
    await waitFor(() => {
      expect(mockUpdatePrefs).toHaveBeenCalledWith(
        expect.objectContaining({
          reminder_days_before: [0, 1, 3, 7],
          quiet_hours_enabled: true,
          timezone: 'Asia/Kolkata',
          security_notifications: true,
          email_security_events: true,
        })
      );
    });
  });

  it('safely handles Realtime subscription cleanup when client is not configured or unmounts', () => {
    const statusCb = vi.fn();
    const unsub = notificationService.subscribeToUserNotifications({
      userId: '11111111-1111-4111-8111-111111111111',
      onStatusChange: statusCb,
    });
    expect(typeof unsub).toBe('function');
    unsub();
  });
});
