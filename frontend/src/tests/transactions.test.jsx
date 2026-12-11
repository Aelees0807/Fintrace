import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ToastProvider } from '../context/ToastContext';
import { TransactionFormModal } from '../components/transactions/TransactionFormModal';

const mockFinanceState = {
  txnModalState: { open: true, transaction: null },
  closeTransactionModal: vi.fn(),
  categories: [
    { id: 'cat-food', name: 'Food', type: 'expense' },
    { id: 'cat-salary', name: 'Salary', type: 'income' },
    { id: 'cat-other', name: 'Other', type: 'both' },
  ],
  addTransaction: vi.fn(),
  updateTransaction: vi.fn(),
};

vi.mock('../hooks/useFinance', () => ({
  useFinance: () => mockFinanceState,
}));

describe('Phase 4 TransactionFormModal & Payment-Channel Auto-Detection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockFinanceState.txnModalState = { open: true, transaction: null };
  });

  it('auto-detects Online/Offline and locks toggle for predefined methods, unlocks for Other', () => {
    render(
      <ToastProvider>
        <TransactionFormModal />
      </ToastProvider>
    );

    const methodSelect = screen.getByLabelText(/payment method/i);
    const onlineBtn = screen.getByRole('button', { name: 'Online' });
    const offlineBtn = screen.getByRole('button', { name: 'Offline' });

    // Default UPI -> Online & locked
    expect(methodSelect).toHaveValue('upi');
    expect(screen.getByText(/Online · Auto-detected/i)).toBeInTheDocument();
    expect(onlineBtn).toBeDisabled();
    expect(offlineBtn).toBeDisabled();

    // Cash -> Offline & locked
    fireEvent.change(methodSelect, { target: { value: 'cash' } });
    expect(screen.getByText(/Offline · Auto-detected/i)).toBeInTheDocument();
    expect(offlineBtn).toBeDisabled();

    // Debit Card, Credit Card, Net Banking, Bank Transfer -> Online & locked
    for (const pm of ['debit_card', 'credit_card', 'net_banking', 'bank_transfer']) {
      fireEvent.change(methodSelect, { target: { value: pm } });
      expect(screen.getByText(/Online · Auto-detected/i)).toBeInTheDocument();
      expect(onlineBtn).toBeDisabled();
    }

    // Other -> Manual selection unlocked
    fireEvent.change(methodSelect, { target: { value: 'other' } });
    expect(screen.getByText(/Manual selection for Other/i)).toBeInTheDocument();
    expect(onlineBtn).not.toBeDisabled();
    expect(offlineBtn).not.toBeDisabled();

    fireEvent.click(offlineBtn);
    expect(offlineBtn.className).toContain('active');
  });

  it('validates required title and decimal amount before submitting', async () => {
    mockFinanceState.addTransaction.mockResolvedValueOnce({ id: 'txn-1' });

    render(
      <ToastProvider>
        <TransactionFormModal />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /add transaction/i }));
    expect(await screen.findByText(/transaction title is required/i)).toBeInTheDocument();
    expect(screen.getByText(/enter a valid amount greater than 0/i)).toBeInTheDocument();
    expect(mockFinanceState.addTransaction).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/title/i), { target: { value: 'Grocery Run' } });
    fireEvent.change(screen.getByLabelText(/amount/i), { target: { value: '350.50' } });
    fireEvent.change(screen.getByLabelText(/payment method/i), { target: { value: 'cash' } });

    fireEvent.click(screen.getByRole('button', { name: /add transaction/i }));

    await waitFor(() => {
      expect(mockFinanceState.addTransaction).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Grocery Run',
          amount: '350.50',
          paymentMethod: 'cash',
          channel: 'offline',
        })
      );
    });
  });
});
