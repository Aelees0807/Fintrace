import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ToastProvider } from '../context/ToastContext';
import {
  getFrequencyLabel,
  serializeRecurringPayload,
  validateRecurringForm,
} from '../services/recurringTransactionService';
import { RecurringFormModal } from '../components/recurring/RecurringFormModal';

const mockFinanceState = {
  categories: [
    { id: 'cat-rent', name: 'Rent', type: 'expense' },
    { id: 'cat-sal', name: 'Salary', type: 'income' },
    { id: 'cat-other', name: 'Other', type: 'both' },
  ],
  categoriesLoading: false,
  refreshCategories: vi.fn(),
  preferences: { currency: 'INR', dateFormat: 'DD MMM YYYY' },
  bumpDataVersionAndRefresh: vi.fn(),
};

vi.mock('../hooks/useFinance', () => ({
  useFinance: () => mockFinanceState,
}));

describe('Phase 7 Recurring Transactions UI & Validation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('validates recurring form rules, custom intervals, and formats frequency labels', () => {
    expect(getFrequencyLabel('biweekly')).toBe('Biweekly');
    expect(getFrequencyLabel('custom', 10, 'days')).toBe('Every 10 days');
    expect(getFrequencyLabel('custom', 1, 'months')).toBe('Every 1 month');

    const bad = validateRecurringForm({
      title: '',
      amount: '0',
      categoryId: '',
      paymentMethod: 'upi',
      startDate: '2026-12-15',
      endDate: '2026-12-10',
      frequency: 'custom',
      interval: 0,
    });
    expect(bad.title).toMatch(/title is required/i);
    expect(bad.amount).toMatch(/greater than 0/i);
    expect(bad.categoryId).toMatch(/select a category/i);
    expect(bad.endDate).toMatch(/earlier than start date/i);
    expect(bad.interval).toMatch(/between 1 and 365/i);

    const payload = serializeRecurringPayload({
      title: 'House Rent',
      amount: '15000.00',
      type: 'expense',
      categoryId: 'cat-rent',
      paymentMethod: 'cash',
      channel: 'online', // Should be overridden to offline for Cash
      frequency: 'monthly',
      startDate: '2026-12-01',
      generationMode: 'auto',
      reminderDaysBefore: '3',
    });
    expect(payload.transaction_channel).toBe('offline');
    expect(payload.reminder_days_before).toBe(3);
  });

  it('enforces payment-method to channel auto-detection in RecurringFormModal and exposes Edit Scope', () => {
    const { rerender } = render(
      <ToastProvider>
        <RecurringFormModal open schedule={null} onClose={vi.fn()} />
      </ToastProvider>
    );

    const methodSelect = screen.getByLabelText(/payment method/i);
    const onlineBtn = screen.getByRole('button', { name: 'Online' });
    const offlineBtn = screen.getByRole('button', { name: 'Offline' });

    // Default UPI -> Online & locked
    expect(onlineBtn).toBeDisabled();
    expect(screen.getByText(/Online · Auto-detected/i)).toBeInTheDocument();

    // Switch to Cash -> Offline & locked
    fireEvent.change(methodSelect, { target: { value: 'cash' } });
    expect(screen.getByText(/Offline · Auto-detected/i)).toBeInTheDocument();
    expect(offlineBtn).toBeDisabled();

    // Switch to Other -> manual selection unlocked
    fireEvent.change(methodSelect, { target: { value: 'other' } });
    expect(onlineBtn).not.toBeDisabled();
    expect(offlineBtn).not.toBeDisabled();

    // Editing an existing schedule exposes Edit Scope ("future_only" default)
    rerender(
      <ToastProvider>
        <RecurringFormModal
          open
          schedule={{
            id: 'sched-1',
            title: 'Netflix',
            amount: '649.00',
            transaction_type: 'expense',
            category_id: 'cat-other',
            payment_method: 'credit_card',
            transaction_channel: 'online',
            recurrence_frequency: 'monthly',
            recurrence_interval: 1,
            recurrence_unit: 'months',
            start_date: '2026-12-01',
            generation_mode: 'auto',
            reminder_days_before: 1,
          }}
          onClose={vi.fn()}
        />
      </ToastProvider>
    );
    expect(screen.getByLabelText(/Edit Scope/i)).toHaveValue('future_only');
  });
});
