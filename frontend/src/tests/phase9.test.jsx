import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ToastProvider } from '../context/ToastContext';
import { DeleteAllExpensesModal } from '../components/security/DeleteAllExpensesModal';
import { parseAndValidateBackupFile } from '../services/dataManagementService';
import { securityService } from '../services/securityService';
import { SettingsPage } from '../pages/SettingsPage';

const bumpMock = vi.fn().mockResolvedValue(undefined);

const mockFinanceState = {
  user: {
    id: '11111111-1111-4111-8111-111111111111',
    name: 'Aelees Bhuva',
    email: 'aelees07@gmail.com',
    avatarUrl: '',
    initials: 'AB',
    timezone: 'Asia/Kolkata',
  },
  preferences: { currency: 'INR', dateFormat: 'DD MMM YYYY', theme: 'light' },
  transactions: [
    { id: 't1', type: 'expense', amount: 450 },
    { id: 't2', type: 'income', amount: 95000 },
  ],
  updateUserProfile: vi.fn(),
  updatePreferences: vi.fn(),
  bumpDataVersionAndRefresh: bumpMock,
};

const mockAuthState = {
  requestPasswordReset: vi.fn(),
};

vi.mock('../hooks/useFinance', () => ({
  useFinance: () => mockFinanceState,
}));

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => mockAuthState,
}));

describe('Phase 9 OTP Expense Deletion & Data Management UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage?.clear?.();
    window.sessionStorage?.clear?.();
  });

  it('enforces exact DELETE -> 6-digit OTP -> final confirm -> success message without storing OTP secrets', async () => {
    const requestOtpSpy = vi.spyOn(securityService, 'requestOtp').mockResolvedValueOnce({
      challenge_id: 'ch-1111',
      masked_email: 'ael***@gmail.com',
      expires_in_seconds: 300,
      resend_cooldown_seconds: 60,
      attempts_remaining: 5,
      resends_remaining: 3,
    });
    const verifyOtpSpy = vi
      .spyOn(securityService, 'verifyOtp')
      .mockRejectedValueOnce({
        message: 'Invalid verification code. 4 attempt(s) remaining.',
        details: { attempts_remaining: 4 },
      })
      .mockResolvedValueOnce({
        verified: true,
        authorization_id: 'ch-1111.server-issued-auth-secret',
        expires_in_seconds: 300,
      });
    const deleteAllSpy = vi.spyOn(securityService, 'deleteAllExpenses').mockResolvedValueOnce({
      deleted: true,
      deleted_expenses_count: 12,
      preserved_income_count: 4,
      message: 'All expense transactions have been successfully deleted.',
    });
    const onSuccess = vi.fn().mockResolvedValue(undefined);

    render(
      <DeleteAllExpensesModal
        open
        onClose={vi.fn()}
        userEmail="aelees07@gmail.com"
        expenseCount={12}
        incomeCount={4}
        onSuccess={onSuccess}
      />
    );

    const sendBtn = screen.getByRole('button', { name: /Send Verification Code/i });
    expect(sendBtn).toBeDisabled();

    // Lowercase "delete" must not unlock Step 2
    const deleteInput = screen.getByPlaceholderText('DELETE');
    fireEvent.change(deleteInput, { target: { value: 'delete' } });
    expect(sendBtn).toBeDisabled();

    fireEvent.change(deleteInput, { target: { value: 'DELETE' } });
    expect(sendBtn).toBeEnabled();
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(screen.getByText('ael***@gmail.com')).toBeInTheDocument();
    });
    expect(requestOtpSpy).toHaveBeenCalledWith('DELETE_ALL_EXPENSES');

    // Paste 6 digits & simulate first failed attempt
    const digit1 = screen.getByLabelText(/OTP digit 1 of 6/i);
    fireEvent.paste(digit1, {
      clipboardData: { getData: () => '123456' },
    });

    const verifyBtn = screen.getByRole('button', { name: /Verify 6-Digit OTP/i });
    expect(verifyBtn).toBeEnabled();
    fireEvent.click(verifyBtn);

    await waitFor(() => {
      expect(screen.getByText(/4 attempt\(s\) remaining/i)).toBeInTheDocument();
    });

    // Second attempt succeeds -> advances to final confirmation
    fireEvent.click(verifyBtn);
    await waitFor(() => {
      expect(screen.getByText(/OTP Verified — Ready for Final Confirmation/i)).toBeInTheDocument();
    });
    expect(verifyOtpSpy).toHaveBeenCalledTimes(2);

    // Execute final deletion
    const finalBtn = screen.getByRole('button', { name: /Permanently Delete All Expenses/i });
    fireEvent.click(finalBtn);

    await waitFor(() => {
      expect(screen.getByText('All expense transactions have been successfully deleted.')).toBeInTheDocument();
    });
    expect(deleteAllSpy).toHaveBeenCalledWith('ch-1111.server-issued-auth-secret');
    expect(onSuccess).toHaveBeenCalledTimes(1);

    // Ensure no OTP/authorization secrets leaked to browser storage
    expect(window.localStorage?.length || 0).toBe(0);
    expect(window.sessionStorage?.length || 0).toBe(0);
  });

  it('rejects invalid backup extensions and renders Settings -> Data Management controls', async () => {
    await expect(
      parseAndValidateBackupFile({ name: 'ledger.csv', size: 100, text: async () => '{}' })
    ).rejects.toThrow(/Only \.json Fintrace backup files/i);

    vi.spyOn(securityService, 'getDeletionStatus').mockResolvedValueOnce({
      masked_email: 'ael***@gmail.com',
      counts: { expenses: 7, income: 3, budgets: 2, recurring_schedules: 1 },
      cooldown_remaining_seconds: 0,
      resends_remaining: 3,
      last_deletion: null,
    });

    render(
      <MemoryRouter initialEntries={['/settings?tab=data']}>
        <ToastProvider>
          <SettingsPage />
        </ToastProvider>
      </MemoryRouter>
    );

    expect(screen.getByText(/Personal Financial Data Export/i)).toBeInTheDocument();
    expect(screen.getByText(/Full Financial Backup/i)).toBeInTheDocument();
    expect(screen.getByText(/Restore from Backup/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/Permanently deletes all/i)).toBeInTheDocument();
    });
  });
});
