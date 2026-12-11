import { apiRequest, buildQueryString } from './api';

export const BUDGET_PERIOD_OPTIONS = [
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'quarterly', label: 'Quarterly' },
  { value: 'yearly', label: 'Yearly' },
  { value: 'custom', label: 'Custom Date Range' },
];

export const BUDGET_STATUS_META = {
  healthy: {
    label: 'Healthy',
    variant: 'success',
    barColor: '#0F766E',
    thresholdHint: 'Below 70%',
  },
  warning: {
    label: 'Warning',
    variant: 'warning',
    barColor: '#D97706',
    thresholdHint: '70%–89%',
  },
  critical: {
    label: 'Critical',
    variant: 'warning',
    barColor: '#EA580C',
    thresholdHint: '90%–99%',
  },
  exceeded: {
    label: 'Exceeded',
    variant: 'error',
    barColor: '#DC2626',
    thresholdHint: '100% or above',
  },
};

function toIsoLocal(dt) {
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, '0');
  const d = String(dt.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function getDefaultDatesForPeriod(period, referenceDate = new Date()) {
  const y = referenceDate.getFullYear();
  const m = referenceDate.getMonth();

  if (period === 'weekly') {
    const day = referenceDate.getDay();
    const diffToMon = day === 0 ? -6 : 1 - day;
    const monday = new Date(y, m, referenceDate.getDate() + diffToMon);
    const sunday = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6);
    return { startDate: toIsoLocal(monday), endDate: toIsoLocal(sunday) };
  }

  if (period === 'quarterly') {
    const qStartMonth = Math.floor(m / 3) * 3;
    const qStart = new Date(y, qStartMonth, 1);
    const qEnd = new Date(y, qStartMonth + 3, 0);
    return { startDate: toIsoLocal(qStart), endDate: toIsoLocal(qEnd) };
  }

  if (period === 'yearly') {
    return { startDate: `${y}-01-01`, endDate: `${y}-12-31` };
  }

  // Monthly & custom fallback
  const mStart = new Date(y, m, 1);
  const mEnd = new Date(y, m + 1, 0);
  return { startDate: toIsoLocal(mStart), endDate: toIsoLocal(mEnd) };
}

export function validateBudgetForm(form) {
  const errors = {};
  const rawAmt = String(form.amount ?? '').trim();
  if (!rawAmt || !/^\d+(\.\d{1,2})?$/.test(rawAmt) || Number(rawAmt) <= 0) {
    errors.amount = 'Enter a positive amount with at most 2 decimal places.';
  } else if (Number(rawAmt) > 999999999999.99) {
    errors.amount = 'Budget amount exceeds maximum allowed value.';
  }

  if (form.budgetType === 'category' && !form.categoryId) {
    errors.categoryId = 'Select an expense category for this budget.';
  }

  if (!form.startDate) {
    errors.startDate = 'Start date is required.';
  }
  if (!form.endDate) {
    errors.endDate = 'End date is required.';
  }
  if (form.startDate && form.endDate && form.endDate < form.startDate) {
    errors.endDate = 'End date cannot be earlier than start date.';
  }

  return errors;
}

export function serializeBudgetPayload(form) {
  return {
    budget_type: form.budgetType,
    category_id: form.budgetType === 'overall' ? null : form.categoryId,
    amount: String(form.amount).trim(),
    period: form.period,
    start_date: form.startDate,
    end_date: form.endDate,
  };
}

export const budgetService = {
  async list(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/budgets${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      items: res.data || [],
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1 },
    };
  },

  getById(id) {
    return apiRequest(`/api/budgets/${id}`, { method: 'GET', auth: true });
  },

  create(form) {
    return apiRequest('/api/budgets', {
      method: 'POST',
      body: serializeBudgetPayload(form),
      auth: true,
    });
  },

  update(id, form) {
    return apiRequest(`/api/budgets/${id}`, {
      method: 'PATCH',
      body: serializeBudgetPayload(form),
      auth: true,
    });
  },

  remove(id) {
    return apiRequest(`/api/budgets/${id}`, { method: 'DELETE', auth: true });
  },

  getSummary(params = {}) {
    const qs = buildQueryString(params);
    return apiRequest(`/api/budgets/summary${qs}`, { method: 'GET', auth: true });
  },

  getProgress(id) {
    return apiRequest(`/api/budgets/${id}/progress`, { method: 'GET', auth: true });
  },

  async listAlerts(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/budgets/alerts${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      alerts: res.data?.alerts || [],
      unreadCount: res.data?.unread_count ?? 0,
      budgetAlertsEnabled: res.data?.budget_alerts_enabled ?? true,
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1 },
    };
  },

  markAlertRead(alertId) {
    return apiRequest(`/api/budgets/alerts/${alertId}/read`, { method: 'PATCH', auth: true });
  },

  markAllAlertsRead() {
    return apiRequest('/api/budgets/alerts/read-all', { method: 'POST', auth: true });
  },

  updateAlertPreferences(enabled) {
    return apiRequest('/api/budgets/alerts/preferences', {
      method: 'PATCH',
      body: { budget_alerts_enabled: Boolean(enabled) },
      auth: true,
    });
  },
};
