import React, { useEffect, useState } from 'react';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import { recurringTransactionService } from '../../services/recurringTransactionService';
import { CURRENCY_OPTIONS } from '../../utils/constants';
import { Button, Input, Modal, Select } from '../common';

export function OccurrenceConfirmModal({ open, item, onClose, onCompleted }) {
  const { categories, preferences, bumpDataVersionAndRefresh } = useFinance();
  const { addToast } = useToast();
  const currencySymbol =
    CURRENCY_OPTIONS.find((c) => c.value === preferences.currency)?.symbol || '₹';

  const [mode, setMode] = useState('confirm');
  const [title, setTitle] = useState('');
  const [amount, setAmount] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [txnDate, setTxnDate] = useState('');
  const [postponeDate, setPostponeDate] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open || !item) return;
    setMode('confirm');
    setTitle(item.title || '');
    setAmount(String(item.amount || ''));
    setCategoryId(item.category?.id || '');
    setTxnDate(item.due_date || '');
    setPostponeDate('');
  }, [open, item]);

  const compatibleCats = categories.filter(
    (c) => c.type === 'both' || c.type === (item?.transaction_type || 'expense')
  );

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!item) return;
    setSubmitting(true);
    try {
      if (mode === 'postpone') {
        await recurringTransactionService.postpone(item.recurring_transaction_id, {
          scheduled_date: item.due_date,
          new_due_date: postponeDate,
        });
        addToast({
          type: 'info',
          title: 'Occurrence postponed',
          message: `"${item.title}" moved to ${postponeDate}.`,
        });
      } else {
        await recurringTransactionService.confirm(item.recurring_transaction_id, {
          scheduled_date: item.due_date,
          title: title.trim() || undefined,
          amount: String(amount).trim() || undefined,
          category_id: categoryId || undefined,
          transaction_date: txnDate || undefined,
        });
        addToast({
          type: 'success',
          title: 'Transaction confirmed & created',
          message: `"${title}" (${currencySymbol}${amount}) added to ledger.`,
        });
      }
      await bumpDataVersionAndRefresh();
      onCompleted?.();
      onClose?.();
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Action failed',
        message: err.message || 'Could not process recurring occurrence.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={() => !submitting && onClose?.()}
      title="Confirm or Postpone Occurrence"
      subtitle="Edit values before generating the ledger transaction, or postpone this due date."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="ft-confirm-occ-form" variant="primary" disabled={submitting}>
            {submitting
              ? 'Processing...'
              : mode === 'postpone'
              ? 'Postpone Due Date'
              : 'Confirm & Create Transaction'}
          </Button>
        </>
      }
    >
      <form
        id="ft-confirm-occ-form"
        onSubmit={handleSubmit}
        style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
      >
        <div className="ft-segmented" role="group" aria-label="Occurrence Action">
          <button
            type="button"
            className={`ft-segmented-btn ${mode === 'confirm' ? 'active' : ''}`}
            onClick={() => setMode('confirm')}
          >
            Confirm & Create
          </button>
          <button
            type="button"
            className={`ft-segmented-btn ${mode === 'postpone' ? 'active' : ''}`}
            onClick={() => setMode('postpone')}
          >
            Postpone Due Date
          </button>
        </div>

        {mode === 'confirm' ? (
          <>
            <Input
              label="Transaction Title"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
              <Input
                label="Amount"
                required
                type="number"
                min="0.01"
                step="0.01"
                prefix={currencySymbol}
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
              <Input
                label="Transaction Date"
                required
                type="date"
                value={txnDate}
                onChange={(e) => setTxnDate(e.target.value)}
              />
            </div>
            <Select
              label="Category"
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              options={compatibleCats.map((c) => ({ value: c.id, label: c.name }))}
            />
          </>
        ) : (
          <Input
            label="New Due Date"
            required
            type="date"
            value={postponeDate}
            min={item?.due_date}
            onChange={(e) => setPostponeDate(e.target.value)}
            helperText="Postpones the current occurrence without creating a transaction."
          />
        )}
      </form>
    </Modal>
  );
}
