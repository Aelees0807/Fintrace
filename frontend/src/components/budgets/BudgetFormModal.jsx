import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle } from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import {
  BUDGET_PERIOD_OPTIONS,
  budgetService,
  getDefaultDatesForPeriod,
  validateBudgetForm,
} from '../../services/budgetService';
import { CURRENCY_OPTIONS } from '../../utils/constants';
import { Button, Input, Modal, Select } from '../common';

export function BudgetFormModal({ open, budget = null, onClose, onSaved }) {
  const {
    categories,
    categoriesLoading,
    refreshCategories,
    preferences,
    bumpDataVersionAndRefresh,
  } = useFinance();
  const { addToast } = useToast();

  const isEditing = Boolean(budget?.id);
  const currencySymbol =
    CURRENCY_OPTIONS.find((c) => c.value === preferences.currency)?.symbol || '₹';

  const expenseCategories = useMemo(
    () => categories.filter((c) => c.type === 'expense' || c.type === 'both'),
    [categories]
  );

  const [form, setForm] = useState({
    budgetType: 'category',
    categoryId: '',
    amount: '',
    period: 'monthly',
    startDate: '',
    endDate: '',
  });
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setErrors({});
    setServerError('');

    if (categories.length === 0 && !categoriesLoading) {
      refreshCategories();
    }

    if (budget) {
      setForm({
        budgetType: budget.budget_type || (budget.category_id ? 'category' : 'overall'),
        categoryId: budget.category_id || '',
        amount: String(budget.amount || ''),
        period: budget.period || 'monthly',
        startDate: budget.start_date || '',
        endDate: budget.end_date || '',
      });
    } else {
      const defaults = getDefaultDatesForPeriod('monthly');
      setForm({
        budgetType: 'category',
        categoryId: expenseCategories[0]?.id || '',
        amount: '',
        period: 'monthly',
        startDate: defaults.startDate,
        endDate: defaults.endDate,
      });
    }
  }, [open, budget]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (open && !isEditing && form.budgetType === 'category' && !form.categoryId && expenseCategories.length > 0) {
      setForm((prev) => ({ ...prev, categoryId: expenseCategories[0].id }));
    }
  }, [open, isEditing, form.budgetType, form.categoryId, expenseCategories]);

  const handlePeriodChange = (nextPeriod) => {
    const dates = getDefaultDatesForPeriod(nextPeriod);
    setForm((prev) => ({
      ...prev,
      period: nextPeriod,
      startDate: nextPeriod === 'custom' && prev.startDate ? prev.startDate : dates.startDate,
      endDate: nextPeriod === 'custom' && prev.endDate ? prev.endDate : dates.endDate,
    }));
    setErrors((prev) => ({ ...prev, startDate: undefined, endDate: undefined }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError('');

    const validationErrors = validateBudgetForm(form);
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    setSubmitting(true);
    try {
      const saved = isEditing
        ? await budgetService.update(budget.id, form)
        : await budgetService.create(form);

      await bumpDataVersionAndRefresh();
      addToast({
        type: 'success',
        title: isEditing ? 'Budget updated' : 'Budget created',
        message: `${saved.scope_name} limit (${currencySymbol}${saved.amount}) saved.`,
      });
      onSaved?.(saved);
      onClose?.();
    } catch (err) {
      setServerError(err.message || 'Could not save budget.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={() => !submitting && onClose?.()}
      title={isEditing ? 'Edit Budget' : 'Create Budget'}
      subtitle="Spending is computed automatically from your expense transactions."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="ft-budget-form" variant="primary" disabled={submitting}>
            {submitting ? 'Saving...' : isEditing ? 'Save Changes' : 'Create Budget'}
          </Button>
        </>
      }
    >
      <form id="ft-budget-form" onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }} noValidate>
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

        {/* Budget Type */}
        <div className="ft-field">
          <span className="ft-label">
            Budget Scope <span className="ft-required">*</span>
          </span>
          <div className="ft-segmented" role="group" aria-label="Budget Scope">
            {[
              { value: 'category', label: 'Category Budget' },
              { value: 'overall', label: 'Overall Spending Limit' },
            ].map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`ft-segmented-btn ${form.budgetType === opt.value ? 'active' : ''}`}
                onClick={() => {
                  setForm((prev) => ({
                    ...prev,
                    budgetType: opt.value,
                    categoryId: opt.value === 'overall' ? '' : prev.categoryId || expenseCategories[0]?.id || '',
                  }));
                  setErrors((prev) => ({ ...prev, categoryId: undefined }));
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* Category (for Category Budget) */}
        {form.budgetType === 'category' && (
          <Select
            label="Expense Category"
            required
            placeholder={categoriesLoading ? 'Loading categories...' : 'Select expense category'}
            value={form.categoryId}
            onChange={(e) => {
              setForm((prev) => ({ ...prev, categoryId: e.target.value }));
              setErrors((prev) => ({ ...prev, categoryId: undefined }));
            }}
            options={expenseCategories.map((c) => ({ value: c.id, label: c.name }))}
            error={errors.categoryId}
            helperText="Only expense-compatible categories can be assigned spending limits."
          />
        )}

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Spending Limit"
            required
            type="number"
            min="0.01"
            step="0.01"
            prefix={currencySymbol}
            placeholder="5000.00"
            value={form.amount}
            onChange={(e) => {
              setForm((prev) => ({ ...prev, amount: e.target.value }));
              setErrors((prev) => ({ ...prev, amount: undefined }));
            }}
            error={errors.amount}
          />

          <Select
            label="Budget Period"
            required
            value={form.period}
            onChange={(e) => handlePeriodChange(e.target.value)}
            options={BUDGET_PERIOD_OPTIONS}
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Start Date"
            required
            type="date"
            value={form.startDate}
            onChange={(e) => {
              setForm((prev) => ({ ...prev, startDate: e.target.value }));
              setErrors((prev) => ({ ...prev, startDate: undefined, endDate: undefined }));
            }}
            error={errors.startDate}
          />
          <Input
            label="End Date"
            required
            type="date"
            value={form.endDate}
            onChange={(e) => {
              setForm((prev) => ({ ...prev, endDate: e.target.value }));
              setErrors((prev) => ({ ...prev, endDate: undefined }));
            }}
            error={errors.endDate}
          />
        </div>
      </form>
    </Modal>
  );
}
