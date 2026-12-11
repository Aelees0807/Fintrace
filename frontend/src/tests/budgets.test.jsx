import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { getDefaultDatesForPeriod, validateBudgetForm } from '../services/budgetService';
import { BudgetCard } from '../components/budgets/BudgetCard';
import { BudgetAlertsPanel } from '../components/budgets/BudgetAlertsPanel';

describe('Phase 6 Budget Management UI & Validation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('computes accurate default period date boundaries and validates budget form inputs', () => {
    const dec11 = new Date(2026, 11, 11); // Fri Dec 11, 2026
    expect(getDefaultDatesForPeriod('weekly', dec11)).toEqual({
      startDate: '2026-12-07',
      endDate: '2026-12-13',
    });
    expect(getDefaultDatesForPeriod('monthly', dec11)).toEqual({
      startDate: '2026-12-01',
      endDate: '2026-12-31',
    });
    expect(getDefaultDatesForPeriod('quarterly', dec11)).toEqual({
      startDate: '2026-10-01',
      endDate: '2026-12-31',
    });
    expect(getDefaultDatesForPeriod('yearly', dec11)).toEqual({
      startDate: '2026-01-01',
      endDate: '2026-12-31',
    });

    const bad = validateBudgetForm({
      budgetType: 'category',
      categoryId: '',
      amount: '100.123',
      startDate: '2026-12-20',
      endDate: '2026-12-10',
    });
    expect(bad.amount).toMatch(/at most 2 decimal/i);
    expect(bad.categoryId).toMatch(/select an expense category/i);
    expect(bad.endDate).toMatch(/earlier than start date/i);

    expect(
      validateBudgetForm({
        budgetType: 'overall',
        categoryId: '',
        amount: '20000.00',
        startDate: '2026-12-01',
        endDate: '2026-12-31',
      })
    ).toEqual({});
  });

  it('renders BudgetCard with status levels, INR currency formatting, and exceeded indicators', () => {
    const healthyBudget = {
      id: 'b-1',
      budget_type: 'category',
      scope_name: 'Food',
      category: { id: 'c-1', name: 'Food', icon: 'utensils', color: '#EA580C' },
      amount: '5000.00',
      spent_amount: '2500.00',
      remaining_amount: '2500.00',
      exceeded_amount: '0.00',
      utilization_pct: '50.00',
      status: 'healthy',
      period: 'monthly',
      start_date: '2026-12-01',
      end_date: '2026-12-31',
      timeframe: 'active',
      is_active: true,
      days_remaining: 20,
      transaction_count: 3,
    };

    const { rerender } = render(<BudgetCard budget={healthyBudget} currency="INR" />);
    expect(screen.getByText('Food')).toBeInTheDocument();
    expect(screen.getByText('Healthy')).toBeInTheDocument();
    expect(screen.getByText('50.00%')).toBeInTheDocument();
    expect(screen.getByText(/₹2,500\.00 remaining/i)).toBeInTheDocument();

    rerender(
      <BudgetCard
        budget={{
          ...healthyBudget,
          spent_amount: '5300.00',
          remaining_amount: '-300.00',
          exceeded_amount: '300.00',
          utilization_pct: '106.00',
          status: 'exceeded',
        }}
        currency="INR"
      />
    );
    expect(screen.getByText('Exceeded')).toBeInTheDocument();
    expect(screen.getByText(/Exceeded by ₹300\.00/i)).toBeInTheDocument();
  });

  it('renders BudgetAlertsPanel with read controls and enable/pause toggle', () => {
    const onToggleEnabled = vi.fn();
    const onMarkRead = vi.fn();
    const onMarkAllRead = vi.fn();

    render(
      <BudgetAlertsPanel
        alertsEnabled
        unreadCount={1}
        alerts={[
          {
            id: 'a-1',
            title: '90% alert: Shopping budget',
            message: 'You have only ₹500.00 remaining in your Shopping budget.',
            alert_level: 'critical',
            is_read: false,
          },
        ]}
        onToggleEnabled={onToggleEnabled}
        onMarkRead={onMarkRead}
        onMarkAllRead={onMarkAllRead}
      />
    );

    expect(screen.getByText('90% alert: Shopping budget')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Alerts Enabled/i }));
    expect(onToggleEnabled).toHaveBeenCalledWith(false);

    fireEvent.click(screen.getByRole('button', { name: /Mark .* as read/i }));
    expect(onMarkRead).toHaveBeenCalledWith('a-1');

    fireEvent.click(screen.getByRole('button', { name: /Mark all read/i }));
    expect(onMarkAllRead).toHaveBeenCalledTimes(1);
  });
});
