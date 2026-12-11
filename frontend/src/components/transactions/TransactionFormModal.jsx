import React, { useEffect, useMemo, useState } from 'react';
import { Lock } from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import {
  getChannelDetectionLabel,
  getDefaultChannelForPaymentMethod,
  isChannelLockedForMethod,
  PAYMENT_METHODS,
  TRANSACTION_CHANNELS,
} from '../../utils/constants';
import { getTodayISO } from '../../utils/formatters';
import { Badge, Button, Input, Modal, Select } from '../common';

const EMPTY_FORM = {
  type: 'expense',
  title: '',
  amount: '',
  categoryId: '',
  date: getTodayISO(),
  paymentMethod: 'upi',
  channel: 'online',
  description: '',
  notes: '',
};

export function TransactionFormModal() {
  const {
    txnModalState,
    closeTransactionModal,
    categories,
    categoriesLoading,
    categoriesError,
    refreshCategories,
    addTransaction,
    updateTransaction,
  } = useFinance();
  const { addToast } = useToast();

  const isEditing = Boolean(txnModalState.transaction);
  const [form, setForm] = useState(EMPTY_FORM);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const availableCategories = useMemo(() => {
    return categories.filter((c) => c.type === 'both' || c.type === form.type);
  }, [categories, form.type]);

  useEffect(() => {
    if (!txnModalState.open) return;
    if (categories.length === 0 && !categoriesLoading) {
      refreshCategories();
    }
    if (txnModalState.transaction) {
      const t = txnModalState.transaction;
      const locked = isChannelLockedForMethod(t.paymentMethod);
      setForm({
        type: t.type,
        title: t.title,
        amount: String(t.amount),
        categoryId: t.categoryId,
        date: t.date,
        paymentMethod: t.paymentMethod,
        channel: locked ? getDefaultChannelForPaymentMethod(t.paymentMethod) : t.channel,
        description: t.description || '',
        notes: t.notes || '',
      });
    } else {
      const defaultCat = categories.find((c) => c.type === 'expense' || c.type === 'both');
      setForm({
        ...EMPTY_FORM,
        date: getTodayISO(),
        categoryId: defaultCat?.id || '',
      });
    }
    setErrors({});
    setSubmitting(false);
  }, [txnModalState, categories]);

  const handleTypeChange = (nextType) => {
    const validCats = categories.filter((c) => c.type === 'both' || c.type === nextType);
    const keepCurrent = validCats.some((c) => c.id === form.categoryId);
    setForm((prev) => ({
      ...prev,
      type: nextType,
      categoryId: keepCurrent ? prev.categoryId : validCats[0]?.id || '',
    }));
    setErrors((prev) => ({ ...prev, categoryId: undefined }));
  };

  const handlePaymentMethodChange = (nextMethod) => {
    const derived = getDefaultChannelForPaymentMethod(nextMethod);
    setForm((prev) => ({
      ...prev,
      paymentMethod: nextMethod,
      channel: nextMethod === 'other' ? prev.channel || 'online' : derived,
    }));
    setErrors((prev) => ({ ...prev, paymentMethod: undefined, channel: undefined }));
  };

  const channelLocked = isChannelLockedForMethod(form.paymentMethod);
  const channelIndicator = getChannelDetectionLabel(form.paymentMethod, form.channel);

  const validate = () => {
    const nextErrors = {};
    if (!form.title.trim()) nextErrors.title = 'Transaction title is required.';

    const rawAmt = String(form.amount).trim();
    const numAmt = Number(rawAmt);
    if (!rawAmt || !Number.isFinite(numAmt) || numAmt <= 0) {
      nextErrors.amount = 'Enter a valid amount greater than 0.';
    } else if (!/^\d+(\.\d{1,2})?$/.test(rawAmt)) {
      nextErrors.amount = 'Amount can have at most two decimal places.';
    }

    if (!form.categoryId) nextErrors.categoryId = 'Select a category.';
    if (!form.date) nextErrors.date = 'Select a transaction date.';
    if (!form.paymentMethod) nextErrors.paymentMethod = 'Select a payment method.';
    if (!form.channel) nextErrors.channel = 'Select a transaction channel.';
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;

    const payload = {
      type: form.type,
      title: form.title.trim(),
      amount: Number(form.amount).toFixed(2),
      categoryId: form.categoryId,
      date: form.date,
      paymentMethod: form.paymentMethod,
      channel: channelLocked ? getDefaultChannelForPaymentMethod(form.paymentMethod) : form.channel,
      description: form.description.trim(),
      notes: form.notes.trim(),
    };

    setSubmitting(true);
    try {
      if (isEditing) {
        await updateTransaction(txnModalState.transaction.id, payload);
        addToast({
          type: 'success',
          title: 'Transaction updated',
          message: `"${payload.title}" has been saved.`,
        });
      } else {
        await addTransaction(payload);
        addToast({
          type: 'success',
          title: 'Transaction recorded',
          message: `"${payload.title}" has been added to your ledger.`,
        });
      }
      closeTransactionModal();
    } catch (err) {
      if (err?.details && typeof err.details === 'object') {
        const mapped = {};
        if (err.details.title) mapped.title = err.details.title[0];
        if (err.details.amount) mapped.amount = err.details.amount[0];
        if (err.details.category_id) mapped.categoryId = err.details.category_id[0];
        if (err.details.transaction_date) mapped.date = err.details.transaction_date[0];
        if (err.details.payment_method) mapped.paymentMethod = err.details.payment_method[0];
        if (err.details.transaction_channel) mapped.channel = err.details.transaction_channel[0];
        setErrors((prev) => ({ ...prev, ...mapped }));
      }
      addToast({
        type: 'error',
        title: isEditing ? 'Update failed' : 'Unable to save transaction',
        message: err.message || 'Please review your inputs and try again.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={txnModalState.open}
      onClose={closeTransactionModal}
      title={isEditing ? 'Edit Transaction' : 'Add Transaction'}
      subtitle="Transaction channel auto-detects from payment method (manual for Other)."
      footer={
        <>
          <Button variant="secondary" onClick={closeTransactionModal} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="transaction-form" variant="primary" disabled={submitting}>
            {submitting ? 'Saving...' : isEditing ? 'Save Changes' : 'Add Transaction'}
          </Button>
        </>
      }
    >
      <form
        id="transaction-form"
        onSubmit={handleSubmit}
        style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
        noValidate
      >
        <div className="ft-field">
          <span className="ft-label">
            Transaction Type<span className="ft-required">*</span>
          </span>
          <div className="ft-segmented" role="group" aria-label="Transaction Type">
            <button
              type="button"
              className={`ft-segmented-btn ${form.type === 'expense' ? 'active' : ''}`}
              onClick={() => handleTypeChange('expense')}
            >
              Expense
            </button>
            <button
              type="button"
              className={`ft-segmented-btn ${form.type === 'income' ? 'active' : ''}`}
              onClick={() => handleTypeChange('income')}
            >
              Income
            </button>
          </div>
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Title"
            required
            placeholder="e.g., Fresh Basket Supermarket"
            value={form.title}
            onChange={(e) => {
              setForm((p) => ({ ...p, title: e.target.value }));
              setErrors((p) => ({ ...p, title: undefined }));
            }}
            error={errors.title}
          />
          <Input
            label="Amount"
            required
            type="number"
            min="0.01"
            step="0.01"
            placeholder="0.00"
            prefix="₹"
            value={form.amount}
            onChange={(e) => {
              setForm((p) => ({ ...p, amount: e.target.value }));
              setErrors((p) => ({ ...p, amount: undefined }));
            }}
            error={errors.amount}
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <div className="ft-field">
            <Select
              label="Category"
              required
              value={form.categoryId}
              onChange={(e) => {
                setForm((p) => ({ ...p, categoryId: e.target.value }));
                setErrors((p) => ({ ...p, categoryId: undefined }));
              }}
              options={availableCategories.map((c) => ({ value: c.id, label: c.name }))}
              placeholder={
                categoriesLoading
                  ? 'Loading categories...'
                  : availableCategories.length === 0
                  ? 'No categories loaded'
                  : 'Select category'
              }
              error={errors.categoryId || categoriesError}
            />
            {!categoriesLoading && availableCategories.length === 0 && (
              <button
                type="button"
                onClick={refreshCategories}
                style={{
                  alignSelf: 'flex-start',
                  border: 'none',
                  background: 'transparent',
                  color: 'var(--color-primary)',
                  fontSize: 'var(--text-xs)',
                  fontWeight: 600,
                  cursor: 'pointer',
                  padding: 0,
                }}
              >
                Retry loading categories
              </button>
            )}
          </div>
          <Input
            label="Date"
            required
            type="date"
            value={form.date}
            onChange={(e) => {
              setForm((p) => ({ ...p, date: e.target.value }));
              setErrors((p) => ({ ...p, date: undefined }));
            }}
            error={errors.date}
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Select
            label="Payment Method"
            required
            value={form.paymentMethod}
            onChange={(e) => handlePaymentMethodChange(e.target.value)}
            options={PAYMENT_METHODS}
            error={errors.paymentMethod}
          />
          <div className="ft-field">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
              <span className="ft-label">
                Transaction Channel<span className="ft-required">*</span>
              </span>
              <Badge variant={form.channel === 'online' ? 'info' : 'neutral'}>
                {channelLocked && <Lock size={10} />}
                {channelIndicator}
              </Badge>
            </div>
            <div
              className="ft-segmented"
              role="group"
              aria-label="Transaction Channel"
              style={{ height: 38, opacity: channelLocked ? 0.8 : 1 }}
            >
              {TRANSACTION_CHANNELS.map((ch) => (
                <button
                  key={ch.value}
                  type="button"
                  disabled={channelLocked}
                  style={{
                    flex: 1,
                    cursor: channelLocked ? 'not-allowed' : 'pointer',
                  }}
                  className={`ft-segmented-btn ${form.channel === ch.value ? 'active' : ''}`}
                  onClick={() => {
                    if (!channelLocked) {
                      setForm((p) => ({ ...p, channel: ch.value }));
                    }
                  }}
                >
                  {ch.label}
                </button>
              ))}
            </div>
            {errors.channel && <span className="ft-error-text">{errors.channel}</span>}
          </div>
        </div>

        <Input
          label="Description"
          placeholder="Short merchant or payment context"
          value={form.description}
          onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
        />

        <div className="ft-field">
          <label htmlFor="txn-notes" className="ft-label">
            Optional Notes
          </label>
          <textarea
            id="txn-notes"
            className="ft-textarea"
            placeholder="Additional memo, receipt reference, or split details..."
            value={form.notes}
            onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
          />
        </div>
      </form>
    </Modal>
  );
}
