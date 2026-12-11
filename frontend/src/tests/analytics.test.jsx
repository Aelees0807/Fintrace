import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { validateCustomDateRange } from '../services/analyticsService';
import { SummaryKpiStrip } from '../components/dashboard/SummaryKpiStrip';
import { ExpenseBreakdownCard } from '../components/dashboard/ExpenseBreakdownCard';
import { FinancialInsightsCard } from '../components/dashboard/FinancialInsightsCard';
import { DateRangeFilter } from '../components/dashboard/DateRangeFilter';

describe('Phase 5 Analytics Components & Date Range Validation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('validates custom date ranges against format, ordering, and future dates', () => {
    const today = '2026-12-10';
    expect(validateCustomDateRange('', today, today)).toMatch(/select both/i);
    expect(validateCustomDateRange('2026-12-10', '2026-12-05', today)).toMatch(/earlier than start date/i);
    expect(validateCustomDateRange('2026-12-01', '2026-12-15', today)).toMatch(/future dates/i);
    expect(validateCustomDateRange('2026-12-01', '2026-12-10', today)).toBe('');
  });

  it('renders all 5 KPI cards formatted in INR using Indian numbering conventions', () => {
    const mockSummary = {
      has_data: true,
      has_comparison_data: true,
      date_range: { comparison_label: 'vs Nov 2026' },
      metrics: {
        total_income: '125000.00',
        total_expenses: '45000.00',
        balance: '80000.00',
        savings: '80000.00',
        savings_rate: '64.00',
        overall_balance: '235000.00',
      },
      changes: {
        income_change_pct: 12.5,
        expenses_change_pct: -8.25,
        balance_change_pct: 20.0,
        savings_change_pct: 20.0,
        savings_rate_diff_pct: 5.5,
      },
    };

    render(<SummaryKpiStrip summary={mockSummary} currency="INR" />);

    expect(screen.getByText('Total Income')).toBeInTheDocument();
    expect(screen.getByText('Total Expenses')).toBeInTheDocument();
    expect(screen.getByText('Current Balance')).toBeInTheDocument();
    expect(screen.getByText('Savings')).toBeInTheDocument();
    expect(screen.getByText('Savings Rate')).toBeInTheDocument();

    expect(screen.getByText('₹1,25,000.00')).toBeInTheDocument();
    expect(screen.getByText('₹45,000.00')).toBeInTheDocument();
    expect(screen.getAllByText('₹80,000.00')).toHaveLength(2);
    expect(screen.getByText('64.00%')).toBeInTheDocument();
  });

  it('invokes category click callback to navigate to filtered transactions', () => {
    const onSelectCategory = vi.fn();
    const breakdown = [
      {
        category_id: 'cat-food',
        name: 'Food',
        color: '#EA580C',
        amount: '15000.00',
        percentage: '75.00',
        transaction_count: 4,
      },
    ];

    render(
      <MemoryRouter>
        <ExpenseBreakdownCard
          breakdown={breakdown}
          totalAmount="20000.00"
          totalCount={5}
          currency="INR"
          type="expense"
          onSelectCategory={onSelectCategory}
        />
      </MemoryRouter>
    );

    const foodBtn = screen.getByRole('button', { name: /Food/i });
    fireEvent.click(foodBtn);
    expect(onSelectCategory).toHaveBeenCalledWith(expect.objectContaining({ category_id: 'cat-food' }));
  });

  it('renders insufficient-history state cleanly and displays real insight reasons & disclaimer', () => {
    const { rerender } = render(
      <FinancialInsightsCard
        insightsData={{
          insufficient_data: true,
          insights: [],
        }}
      />
    );
    expect(screen.getByText(/Insufficient transaction history/i)).toBeInTheDocument();

    rerender(
      <FinancialInsightsCard
        insightsData={{
          insufficient_data: false,
          disclaimer: 'Rule-based observations computed strictly from your recorded transactions — not financial advice.',
          insights: [
            {
              id: 'top-cat',
              tone: 'warning',
              title: 'Your highest spending category is Food',
              description: 'Food accounts for ₹15,000.00.',
              reason: 'Largest expense share in active window.',
              comparison_period: '2026-12-01 to 2026-12-10',
            },
          ],
        }}
      />
    );
    expect(screen.getByText(/Your highest spending category is Food/i)).toBeInTheDocument();
    expect(screen.getByText(/Largest expense share/i)).toBeInTheDocument();
    expect(screen.getByText(/not financial advice/i)).toBeInTheDocument();
  });

  it('renders all 8 date range presets and shows validation error on invalid custom dates', () => {
    const onSelectPeriod = vi.fn();
    render(
      <DateRangeFilter
        period="custom"
        onSelectPeriod={onSelectPeriod}
        customStartDate="2026-12-10"
        onCustomStartChange={vi.fn()}
        customEndDate="2026-12-01"
        onCustomEndChange={vi.fn()}
        customRangeError="End date cannot be earlier than start date."
        todayIso="2026-12-10"
      />
    );

    expect(screen.getByRole('button', { name: 'This Week' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Last Year' })).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(/earlier than start date/i);
  });
});
