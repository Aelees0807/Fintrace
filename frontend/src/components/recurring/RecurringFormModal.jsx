import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle, Lock } from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import {
  CUSTOM_RECURRENCE_UNITS,
  GENERATION_MODES,
  RECURRENCE_FREQUENCIES,
  recurringTransactionService,
  REMINDER_DAY_OPTIONS,
  validateRecurringForm,
} from '../../services/recurringTransactionService';
import {
  CURRENCY_OPTIONS,
  getChannelDetectionLabel,
  getDefaultChannelForPaymentMethod,
  isChannelLockedForMethod,
  PAYMENT_METHODS,
  TRANSACTION_CHANNELS,
} from '../../utils/constants';
import { getTodayISO } from '../../utils/formatters';
import { Badge, Button, Input, Modal, Select } from '../common';

export function RecurringFormModal({ open, schedule = null, onClose, onSaved }) {
  const {
    categories,
    categoriesLoading,
    refreshCategories,
    preferences,
    bumpDataVersionAndRefresh,
  } = useFinance();
  const { addToast } = useToast();

  const isEditing = Boolean(schedule?.id);
  const currencySymbol =
    CURRENCY_OPTIONS.find((c) => c.value === preferences.currency)?.symbol || '₹';

  const [form, setForm] = useState({
    type: 'expense',
    title: '',
    amount: '',
    categoryId: '',
    paymentMethod: 'upi',
    channel: 'online',
    description: '',
    notes: '',
    frequency: 'monthly',
    interval: 1,
    unit: 'months',
    startDate: getTodayISO(),
    endDate: '',
    generationMode: 'auto',
    reminderDaysBefore: '1',
    applyScope: 'future_only',
  });
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const availableCategories = useMemo(
    () => categories.filter((c) => c.type === 'both' || c.type === form.type),
    [categories, form.type]
  );

  useEffect(() => {
    if (!open) return;
    setErrors({});
    setServerError('');
    if (categories.length === 0 && !categoriesLoading) {
      refreshCategories();
    }

    if (schedule) {
      const locked = isChannelLockedForMethod(schedule.payment_method);
      setForm({
        type: schedule.transaction_type,
        title: schedule.title,
        amount: String(schedule.amount),
        categoryId: schedule.category_id,
        paymentMethod: schedule.payment_method,
        channel: locked
          ? getDefaultChannelForPaymentMethod(schedule.payment_method)
          : schedule.transaction_channel,
        description: schedule.description || '',
        notes: schedule.notes || '',
        frequency: schedule.recurrence_frequency,
        interval: schedule.recurrence_interval || 1,
        unit: schedule.recurrence_unit || 'months',
        startDate: schedule.start_date,
        endDate: schedule.end_date || '',
        generationMode: schedule.generation_mode || 'auto',
        reminderDaysBefore:
          schedule.reminder_days_before === null || schedule.reminder_days_before === undefined
            ? ''
            : String(schedule.reminder_days_before),
        applyScope: 'future_only',
      });
    } else {
      const defaultCat = categories.find((c) => c.type === 'expense' || c.type === 'both');
      setForm({
        type: 'expense',
        title: '',
        amount: '',
        categoryId: defaultCat?.id || '',
        paymentMethod: 'upi',
        channel: 'online',
        description: '',
        notes: '',
        frequency: 'monthly',
        interval: 1,
        unit: 'months',
        startDate: getTodayISO(),
        endDate: '',
        generationMode: 'auto',
        reminderDaysBefore: '1',
        applyScope: 'future_only',
      });
    }
  }, [open, schedule]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (open && !isEditing && !form.categoryId && availableCategories.length > 0) {
      setForm((prev) => ({ ...prev, categoryId: availableCategories[0].id }));
    }
  }, [open, isEditing, form.categoryId, availableCategories]);

  const handleTypeChange = (nextType) => {
    const valid = categories.filter((c) => c.type === 'both' || c.type === nextType);
    const keep = valid.some((c) => c.id === form.categoryId);
    setForm((prev) => ({
      ...prev,
      type: nextType,
      categoryId: keep ? prev.categoryId : valid[0]?.id || '',
    }));
  };

  const handleMethodChange = (nextMethod) => {
    const derived = getDefaultChannelForPaymentMethod(nextMethod);
    setForm((prev) => ({
      ...prev,
      paymentMethod: nextMethod,
      channel: nextMethod === 'other' ? prev.channel || 'online' : derived,
    }));
  };

  const channelLocked = isChannelLockedForMethod(form.paymentMethod);
  const channelIndicator = getChannelDetectionLabel(form.paymentMethod, form.channel);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError('');
    const vErrors = validateRecurringForm(form);
    if (Object.keys(vErrors).length > 0) {
      setErrors(vErrors);
      return;
    }

    setSubmitting(true);
    try {
      const saved = isEditing
        ? await recurringTransactionService.update(schedule.id, form)
        : await recurringTransactionService.create(form);
      await bumpDataVersionAndRefresh();
      addToast({
        type: 'success',
        title: isEditing ? 'Schedule updated' : 'Recurring schedule created',
        message: `"${saved.title}" scheduled (${saved.recurrence_frequency}).`,
      });
      onSaved?.(saved);
      onClose?.();
    } catch (err) {
      setServerError(err.message || 'Unable to save recurring schedule.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={() => !submitting && onClose?.()}
      size="lg"
      title={isEditing ? 'Edit Recurring Schedule' : 'Add Recurring Transaction'}
      subtitle="Automate salaries, bills, EMIs, and subscriptions with month-end safe scheduling."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="ft-recurring-form" variant="primary" disabled={submitting}>
            {submitting ? 'Saving...' : isEditing ? 'Save Changes' : 'Create Schedule'}
          </Button>
        </>
      }
    >
      <form
        id="ft-recurring-form"
        onSubmit={handleSubmit}
        style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
        noValidate
      >
        {serverError && (
          <div
            role="alert"
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: 8,
              padding: '10px 12px',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-error-bg)',
              color: 'var(--color-error)',
              fontSize: 'var(--text-sm)',
            }}
          >
            <AlertCircle size={16} style={{ marginTop: 2, flexShrink: 0 }} />
            <span>{serverError}</span>
          </div>
        )}

        {/* Transaction Type */}
        <div className="ft-field">
          <span className="ft-label">
            Transaction Type <span className="ft-required">*</span>
          </span>
          <div className="ft-segmented" role="group" aria-label="Recurring Transaction Type">
            {[
              { value: 'expense', label: 'Recurring Expense' },
              { value: 'income', label: 'Recurring Income' },
            ].map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`ft-segmented-btn ${form.type === opt.value ? 'active' : ''}`}
                onClick={() => handleTypeChange(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Title"
            required
            placeholder="e.g., House Rent, Monthly Salary, Netflix"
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
            prefix={currencySymbol}
            placeholder="0.00"
            value={form.amount}
            onChange={(e) => {
              setForm((p) => ({ ...p, amount: e.target.value }));
              setErrors((p) => ({ ...p, amount: undefined }));
            }}
            error={errors.amount}
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Select
            label="Category"
            required
            placeholder={categoriesLoading ? 'Loading categories...' : 'Select category'}
            value={form.categoryId}
            onChange={(e) => {
              setForm((p) => ({ ...p, categoryId: e.target.value }));
              setErrors((p) => ({ ...p, categoryId: undefined }));
            }}
            options={availableCategories.map((c) => ({ value: c.id, label: c.name }))}
            error={errors.categoryId}
          />
          <Select
            label="Frequency"
            required
            value={form.frequency}
            onChange={(e) => setForm((p) => ({ ...p, frequency: e.target.value }))}
            options={RECURRENCE_FREQUENCIES}
          />
        </div>

        {form.frequency === 'custom' && (
          <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
            <Input
              label="Repeat Every"
              required
              type="number"
              min="1"
              max="365"
              value={form.interval}
              onChange={(e) => {
                setForm((p) => ({ ...p, interval: e.target.value }));
                setErrors((p) => ({ ...p, interval: undefined }));
              }}
              error={errors.interval}
            />
            <Select
              label="Interval Unit"
              required
              value={form.unit}
              onChange={(e) => setForm((p) => ({ ...p, unit: e.target.value }))}
              options={CUSTOM_RECURRENCE_UNITS}
            />
          </div>
        )}

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Select
            label="Payment Method"
            required
            value={form.paymentMethod}
            onChange={(e) => handleMethodChange(e.target.value)}
            options={PAYMENT_METHODS}
          />
          <div className="ft-field">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
              <span className="ft-label">
                Transaction Channel <span className="ft-required">*</span>
              </span>
              <Badge variant={channelLocked ? 'neutral' : 'info'}>
                {channelLocked && <Lock size={11} aria-hidden="true" />}
                {channelIndicator}
              </Badge>
            </div>
            <div className="ft-segmented" role="group" aria-label="Recurring Transaction Channel">
              {TRANSACTION_CHANNELS.map((ch) => (
                <button
                  key={ch.value}
                  type="button"
                  disabled={channelLocked}
                  className={`ft-segmented-btn ${form.channel === ch.value ? 'active' : ''}`}
                  onClick={() => !channelLocked && setForm((p) => ({ ...p, channel: ch.value }))}
                >
                  {ch.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Start Date"
            required
            type="date"
            value={form.startDate}
            onChange={(e) => {
              setForm((p) => ({ ...p, startDate: e.target.value }));
              setErrors((p) => ({ ...p, startDate: undefined, endDate: undefined }));
            }}
            error={errors.startDate}
          />
          <Input
            label="End Date (Optional)"
            type="date"
            value={form.endDate}
            onChange={(e) => {
              setForm((p) => ({ ...p, endDate: e.target.value }));
              setErrors((p) => ({ ...p, endDate: undefined }));
            }}
            error={errors.endDate}
            helperText="Leave blank to repeat indefinitely."
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Select
            label="Generation Mode"
            required
            value={form.generationMode}
            onChange={(e) => setForm((p) => ({ ...p, generationMode: e.target.value }))}
            options={GENERATION_MODES}
            helperText="Auto generates transactions when due; Manual creates a pending confirmation first."
          />
          <Select
            label="In-App Reminder"
            value={form.reminderDaysBefore}
            onChange={(e) => setForm((p) => ({ ...p, reminderDaysBefore: e.target.value }))}
            options={REMINDER_DAY_OPTIONS}
          />
        </div>

        <Input
          label="Description"
          placeholder="Merchant, landlord, subscription plan, or note..."
          value={form.description}
          onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
        />

        {isEditing && (
          <Select
            label="Edit Scope"
            value={form.applyScope}
            onChange={(e) => setForm((p) => ({ ...p, applyScope: e.target.value }))}
            options={[
              { value: 'future_only', label: 'Apply to future occurrences only (recommended)' },
              { value: 'schedule_only', label: 'Update schedule configuration (historical ledger preserved)' },
            ]}
            helperText="Previously generated transactions in your ledger are never altered automatically."
          />
        )}
      </form>
    </Modal>
  );
}
