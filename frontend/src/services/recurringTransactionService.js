import { apiRequest, buildQueryString } from './api';
import { getDefaultChannelForPaymentMethod, isChannelLockedForMethod } from '../utils/constants';

export const RECURRENCE_FREQUENCIES = [
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'biweekly', label: 'Biweekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'quarterly', label: 'Quarterly' },
  { value: 'half_yearly', label: 'Half-Yearly' },
  { value: 'yearly', label: 'Yearly' },
  { value: 'custom', label: 'Custom Interval' },
];

export const CUSTOM_RECURRENCE_UNITS = [
  { value: 'days', label: 'Day(s)' },
  { value: 'weeks', label: 'Week(s)' },
  { value: 'months', label: 'Month(s)' },
  { value: 'years', label: 'Year(s)' },
];

export const GENERATION_MODES = [
  { value: 'auto', label: 'Automatic' },
  { value: 'manual', label: 'Manual Confirmation' },
];

export const REMINDER_DAY_OPTIONS = [
  { value: '', label: 'No Reminder' },
  { value: '0', label: 'On the due date' },
  { value: '1', label: '1 day before' },
  { value: '3', label: '3 days before' },
  { value: '7', label: '7 days before' },
];

export function getFrequencyLabel(frequency, interval = 1, unit = 'months') {
  if (frequency === 'custom') {
    const u = unit || 'months';
    const singular = u.endsWith('s') ? u.slice(0, -1) : u;
    return `Every ${interval} ${Number(interval) === 1 ? singular : u}`;
  }
  return RECURRENCE_FREQUENCIES.find((f) => f.value === frequency)?.label || frequency;
}

export function validateRecurringForm(form) {
  const errors = {};
  if (!String(form.title || '').trim()) {
    errors.title = 'Title is required.';
  }
  const rawAmt = String(form.amount ?? '').trim();
  if (!rawAmt || !/^\d+(\.\d{1,2})?$/.test(rawAmt) || Number(rawAmt) <= 0) {
    errors.amount = 'Enter a valid amount greater than 0 (max 2 decimal places).';
  }
  if (!form.categoryId) {
    errors.categoryId = 'Select a category.';
  }
  if (!form.paymentMethod) {
    errors.paymentMethod = 'Select a payment method.';
  }
  if (!form.startDate) {
    errors.startDate = 'Start date is required.';
  }
  if (form.startDate && form.endDate && form.endDate < form.startDate) {
    errors.endDate = 'End date cannot be earlier than start date.';
  }
  if (form.frequency === 'custom') {
    const iv = Number(form.interval);
    if (!Number.isInteger(iv) || iv < 1 || iv > 365) {
      errors.interval = 'Interval must be an integer between 1 and 365.';
    }
  }
  return errors;
}

export function serializeRecurringPayload(form, { isEditing = false } = {}) {
  const locked = isChannelLockedForMethod(form.paymentMethod);
  const channel = locked
    ? getDefaultChannelForPaymentMethod(form.paymentMethod)
    : form.channel || 'online';

  const payload = {
    title: String(form.title || '').trim(),
    amount: String(form.amount).trim(),
    transaction_type: form.type,
    category_id: form.categoryId,
    payment_method: form.paymentMethod,
    transaction_channel: channel,
    description: form.description?.trim() || null,
    notes: form.notes?.trim() || null,
    recurrence_frequency: form.frequency,
    recurrence_interval: form.frequency === 'custom' ? Number(form.interval || 1) : 1,
    recurrence_unit: form.frequency === 'custom' ? form.unit || 'months' : 'months',
    start_date: form.startDate,
    end_date: form.endDate ? form.endDate : null,
    generation_mode: form.generationMode || 'auto',
    reminder_days_before:
      form.reminderDaysBefore === '' || form.reminderDaysBefore === null || form.reminderDaysBefore === undefined
        ? null
        : Number(form.reminderDaysBefore),
  };
  if (isEditing && form.applyScope) {
    payload.apply_scope = form.applyScope;
  }
  return payload;
}

export const recurringTransactionService = {
  async list(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/recurring-transactions${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      items: res.data || [],
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1, summary: {} },
    };
  },

  getById(id) {
    return apiRequest(`/api/recurring-transactions/${id}`, { method: 'GET', auth: true });
  },

  create(form) {
    return apiRequest('/api/recurring-transactions', {
      method: 'POST',
      body: serializeRecurringPayload(form, { isEditing: false }),
      auth: true,
    });
  },

  update(id, form) {
    return apiRequest(`/api/recurring-transactions/${id}`, {
      method: 'PATCH',
      body: serializeRecurringPayload(form, { isEditing: true }),
      auth: true,
    });
  },

  remove(id) {
    return apiRequest(`/api/recurring-transactions/${id}`, { method: 'DELETE', auth: true });
  },

  pause(id) {
    return apiRequest(`/api/recurring-transactions/${id}/pause`, { method: 'POST', auth: true });
  },

  resume(id) {
    return apiRequest(`/api/recurring-transactions/${id}/resume`, { method: 'POST', auth: true });
  },

  cancel(id) {
    return apiRequest(`/api/recurring-transactions/${id}/cancel`, { method: 'POST', auth: true });
  },

  async listOccurrences(id, params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/recurring-transactions/${id}/occurrences${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      items: res.data || [],
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1 },
    };
  },

  getUpcoming(params = {}) {
    const qs = buildQueryString(params);
    return apiRequest(`/api/recurring-transactions/upcoming${qs}`, { method: 'GET', auth: true });
  },

  confirm(id, payload = {}) {
    return apiRequest(`/api/recurring-transactions/${id}/confirm`, {
      method: 'POST',
      body: payload,
      auth: true,
    });
  },

  skip(id, payload = {}) {
    return apiRequest(`/api/recurring-transactions/${id}/skip`, {
      method: 'POST',
      body: payload,
      auth: true,
    });
  },

  postpone(id, payload) {
    return apiRequest(`/api/recurring-transactions/${id}/postpone`, {
      method: 'POST',
      body: payload,
      auth: true,
    });
  },

  getCalendar(params = {}) {
    const qs = buildQueryString(params);
    return apiRequest(`/api/recurring-transactions/calendar${qs}`, { method: 'GET', auth: true });
  },

  async listReminders(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/recurring-transactions/reminders${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      reminders: res.data?.reminders || [],
      unreadCount: res.data?.unread_count ?? 0,
      recurringRemindersEnabled: res.data?.recurring_reminders_enabled ?? true,
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1 },
    };
  },

  markReminderRead(id) {
    return apiRequest(`/api/recurring-transactions/reminders/${id}/read`, { method: 'PATCH', auth: true });
  },

  markAllRemindersRead() {
    return apiRequest('/api/recurring-transactions/reminders/read-all', { method: 'POST', auth: true });
  },

  updateReminderPreferences(enabled) {
    return apiRequest('/api/recurring-transactions/reminders/preferences', {
      method: 'PATCH',
      body: { recurring_reminders_enabled: Boolean(enabled) },
      auth: true,
    });
  },
};
