import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ToastProvider } from '../context/ToastContext';
import { validateReportFilters, validateScheduleForm } from '../services/reportService';
import { ReportScheduleModal } from '../components/reports/ReportScheduleModal';

const mockFinanceState = {
  user: { email: 'aarav@example.com', timezone: 'Asia/Kolkata' },
};

vi.mock('../hooks/useFinance', () => ({
  useFinance: () => mockFinanceState,
}));

describe('Phase 8 Reports & Scheduled Email Reports UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('validates custom report filters and email schedule fields cleanly', () => {
    expect(
      validateReportFilters({
        periodPreset: 'custom',
        startDate: '2026-12-10',
        endDate: '2026-12-01',
        minAmount: '500',
        maxAmount: '100',
      })
    ).toEqual({
      endDate: 'End date cannot be earlier than start date.',
      maxAmount: 'Max amount cannot be less than Min amount.',
    });

    expect(
      validateScheduleForm({
        recipientEmail: 'invalid-email',
        deliveryTime: '',
      })
    ).toEqual({
      recipientEmail: 'Enter a valid recipient email address.',
      deliveryTime: 'Select a preferred delivery time.',
    });
  });

  it('switches cadence fields dynamically in ReportScheduleModal (Weekly / Monthly / Yearly)', () => {
    render(
      <ToastProvider>
        <ReportScheduleModal open schedule={null} onClose={vi.fn()} />
      </ToastProvider>
    );

    // Defaults to monthly -> Day of Month (1–31)
    expect(screen.getByLabelText(/Day of Month/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Timezone/i)).toHaveValue('Asia/Kolkata');

    // Switch to weekly -> Day of Week
    const freqSelect = screen.getByLabelText(/Frequency/i);
    fireEvent.change(freqSelect, { target: { value: 'weekly' } });
    expect(screen.getByLabelText(/Day of Week/i)).toBeInTheDocument();

    // Switch to yearly -> Month + Day
    fireEvent.change(freqSelect, { target: { value: 'yearly' } });
    expect(screen.getByLabelText(/^Month$/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Day \(1–31\)$/i)).toBeInTheDocument();
  });
});
