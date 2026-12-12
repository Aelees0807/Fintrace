import { apiRequest, ApiError, buildQueryString, getValidAccessToken } from './api';

function resolveBackendOrigin(rawUrl) {
  const cleaned = (rawUrl || 'http://localhost:5000').trim().replace(/\/+$/, '');
  return cleaned.replace(/\/api(\/v1)?$/, '');
}

const API_ORIGIN = resolveBackendOrigin(import.meta.env.VITE_API_BASE_URL);

export const REPORT_TYPES = [
  { value: 'complete', label: 'Complete Financial Report', desc: 'Income, expenses, savings, categories, payment methods, budgets & recurring.' },
  { value: 'expense', label: 'Expense Report', desc: 'Detailed spending ledger, category breakdown, highest & average expense.' },
  { value: 'income', label: 'Income Report', desc: 'Earnings history, income sources breakdown, highest & average income.' },
  { value: 'budget', label: 'Budget Performance Report', desc: 'Allocated caps, actual spend, utilization %, and exceeded limits.' },
  { value: 'recurring', label: 'Recurring Transaction Report', desc: 'Active schedules, upcoming bills, generated, skipped & failed items.' },
];

export const REPORT_PERIOD_PRESETS = [
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'quarterly', label: 'Quarterly' },
  { value: 'half_yearly', label: 'Half-Yearly' },
  { value: 'yearly', label: 'Yearly' },
  { value: 'custom', label: 'Custom Range' },
];

export const REPORT_EXPORT_FORMATS = [
  { value: 'pdf', label: 'PDF Statement (.pdf)' },
  { value: 'excel', label: 'Excel Workbook (.xlsx)' },
  { value: 'csv', label: 'CSV Spreadsheet (.csv)' },
];

export const SCHEDULE_FREQUENCIES = [
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'yearly', label: 'Yearly' },
];

export const WEEKDAY_OPTIONS = [
  { value: 1, label: 'Monday' },
  { value: 2, label: 'Tuesday' },
  { value: 3, label: 'Wednesday' },
  { value: 4, label: 'Thursday' },
  { value: 5, label: 'Friday' },
  { value: 6, label: 'Saturday' },
  { value: 7, label: 'Sunday' },
];

export const MONTH_OPTIONS = [
  { value: 1, label: 'January' },
  { value: 2, label: 'February' },
  { value: 3, label: 'March' },
  { value: 4, label: 'April' },
  { value: 5, label: 'May' },
  { value: 6, label: 'June' },
  { value: 7, label: 'July' },
  { value: 8, label: 'August' },
  { value: 9, label: 'September' },
  { value: 10, label: 'October' },
  { value: 11, label: 'November' },
  { value: 12, label: 'December' },
];

export const COVERAGE_PERIOD_OPTIONS = [
  { value: 'previous_period', label: 'Previous Completed Period (e.g., Last Month)' },
  { value: 'current_to_date', label: 'Current Period To Date' },
];

export const TIMEZONE_OPTIONS = [
  { value: 'Asia/Kolkata', label: 'Asia/Kolkata (IST, UTC+05:30)' },
  { value: 'UTC', label: 'UTC' },
  { value: 'Asia/Singapore', label: 'Asia/Singapore (SGT)' },
  { value: 'Asia/Dubai', label: 'Asia/Dubai (GST)' },
  { value: 'Europe/London', label: 'Europe/London (GMT/BST)' },
  { value: 'America/New_York', label: 'America/New_York (EST/EDT)' },
  { value: 'America/Los_Angeles', label: 'America/Los_Angeles (PST/PDT)' },
  { value: 'Australia/Sydney', label: 'Australia/Sydney (AEST)' },
];

export function validateReportFilters(filters) {
  const errors = {};
  if (filters.periodPreset === 'custom') {
    if (!filters.startDate) errors.startDate = 'Start date is required.';
    if (!filters.endDate) errors.endDate = 'End date is required.';
    if (filters.startDate && filters.endDate && filters.endDate < filters.startDate) {
      errors.endDate = 'End date cannot be earlier than start date.';
    }
  }
  if (filters.minAmount !== '' && filters.minAmount !== null && filters.minAmount !== undefined) {
    if (!/^\d+(\.\d{1,2})?$/.test(String(filters.minAmount).trim())) {
      errors.minAmount = 'Enter a valid non-negative amount.';
    }
  }
  if (filters.maxAmount !== '' && filters.maxAmount !== null && filters.maxAmount !== undefined) {
    if (!/^\d+(\.\d{1,2})?$/.test(String(filters.maxAmount).trim())) {
      errors.maxAmount = 'Enter a valid non-negative amount.';
    }
  }
  if (
    !errors.minAmount &&
    !errors.maxAmount &&
    filters.minAmount !== '' &&
    filters.maxAmount !== '' &&
    Number(filters.maxAmount) < Number(filters.minAmount)
  ) {
    errors.maxAmount = 'Max amount cannot be less than Min amount.';
  }
  return errors;
}

export function validateScheduleForm(form) {
  const errors = {};
  const email = String(form.recipientEmail || '').trim();
  if (!email || !/^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(email)) {
    errors.recipientEmail = 'Enter a valid recipient email address.';
  }
  if (!form.deliveryTime) {
    errors.deliveryTime = 'Select a preferred delivery time.';
  }
  return errors;
}

export const reportService = {
  async list(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/reports${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      items: res.data || [],
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1 },
    };
  },

  generate(filters) {
    const body = {
      report_type: filters.reportType || 'complete',
      export_format: filters.exportFormat || 'pdf',
      period_preset: filters.periodPreset || 'monthly',
      start_date: filters.periodPreset === 'custom' ? filters.startDate : null,
      end_date: filters.periodPreset === 'custom' ? filters.endDate : null,
      transaction_type: filters.transactionType || null,
      category_id: filters.categoryId || null,
      payment_method: filters.paymentMethod || null,
      transaction_channel: filters.transactionChannel || null,
      min_amount: filters.minAmount !== '' && filters.minAmount != null ? String(filters.minAmount).trim() : null,
      max_amount: filters.maxAmount !== '' && filters.maxAmount != null ? String(filters.maxAmount).trim() : null,
    };
    return apiRequest('/api/reports/generate', {
      method: 'POST',
      body,
      auth: true,
    });
  },

  getById(reportId) {
    return apiRequest(`/api/reports/${reportId}`, { method: 'GET', auth: true });
  },

  async download(reportId, fallbackFileName = 'fintrace-report') {
    let token = await getValidAccessToken(false);
    let resp = await fetch(`${API_ORIGIN}/api/reports/${reportId}/download`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (resp.status === 401) {
      token = await getValidAccessToken(true);
      resp = await fetch(`${API_ORIGIN}/api/reports/${reportId}/download`, {
        method: 'GET',
        headers: { Authorization: `Bearer ${token}` },
      });
    }
    if (!resp.ok) {
      let msg = `Download failed (${resp.status}).`;
      try {
        const errPayload = await resp.json();
        msg = errPayload?.error?.message || msg;
      } catch {
        // ignore JSON parse failure on binary stream
      }
      throw new ApiError(msg, { status: resp.status });
    }

    const blob = await resp.blob();
    const disp = resp.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename="?([^"]+)"?/i);
    const fileName = match?.[1] || fallbackFileName;

    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    return fileName;
  },

  listSchedules() {
    return apiRequest('/api/reports/preferences', { method: 'GET', auth: true });
  },

  createSchedule(form) {
    return apiRequest('/api/reports/preferences', {
      method: 'POST',
      body: {
        report_type: form.reportType,
        frequency: form.frequency,
        weekday: form.frequency === 'weekly' ? Number(form.weekday) : null,
        day_of_month: form.frequency !== 'weekly' ? Number(form.dayOfMonth) : null,
        month_of_year: form.frequency === 'yearly' ? Number(form.monthOfYear) : null,
        delivery_time: form.deliveryTime.length === 5 ? `${form.deliveryTime}:00` : form.deliveryTime,
        timezone: form.timezone,
        recipient_email: String(form.recipientEmail).trim(),
        export_format: form.exportFormat,
        is_enabled: Boolean(form.isEnabled),
        coverage_period: form.coveragePeriod,
      },
      auth: true,
    });
  },

  updateSchedule(id, form) {
    return apiRequest(`/api/reports/preferences/${id}`, {
      method: 'PATCH',
      body: {
        report_type: form.reportType,
        frequency: form.frequency,
        weekday: form.frequency === 'weekly' ? Number(form.weekday) : null,
        day_of_month: form.frequency !== 'weekly' ? Number(form.dayOfMonth) : null,
        month_of_year: form.frequency === 'yearly' ? Number(form.monthOfYear) : null,
        delivery_time: form.deliveryTime.length === 5 ? `${form.deliveryTime}:00` : form.deliveryTime,
        timezone: form.timezone,
        recipient_email: String(form.recipientEmail).trim(),
        export_format: form.exportFormat,
        is_enabled: Boolean(form.isEnabled),
        coverage_period: form.coveragePeriod,
      },
      auth: true,
    });
  },

  deleteSchedule(id) {
    return apiRequest(`/api/reports/preferences/${id}`, { method: 'DELETE', auth: true });
  },

  sendTestSchedule(id) {
    return apiRequest(`/api/reports/preferences/${id}/send-test`, { method: 'POST', auth: true });
  },

  async listHistory(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/reports/history${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      items: res.data || [],
      meta: res.meta || { page: 1, per_page: 20, total: 0, total_pages: 1 },
    };
  },
};
