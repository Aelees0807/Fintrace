import { apiRequest, buildQueryString } from './api';
import { getTodayISO } from '../utils/formatters';

export const DATE_RANGE_PRESETS = [
  { value: 'this_week', label: 'This Week' },
  { value: 'this_month', label: 'This Month' },
  { value: 'last_month', label: 'Last Month' },
  { value: 'last_3_months', label: 'Last 3 Months' },
  { value: 'last_6_months', label: 'Last 6 Months' },
  { value: 'this_year', label: 'This Year' },
  { value: 'last_year', label: 'Last Year' },
  { value: 'custom', label: 'Custom Range' },
];

export const GRANULARITY_OPTIONS = [
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'yearly', label: 'Yearly' },
];

export function validateCustomDateRange(startDate, endDate, todayIso = getTodayISO()) {
  if (!startDate || !endDate) {
    return 'Select both start and end dates.';
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(startDate) || !/^\d{4}-\d{2}-\d{2}$/.test(endDate)) {
    return 'Dates must use YYYY-MM-DD format.';
  }
  if (endDate < startDate) {
    return 'End date cannot be earlier than start date.';
  }
  if (startDate > todayIso || endDate > todayIso) {
    return 'Future dates cannot be included in analytics ranges.';
  }
  return '';
}

export function buildAnalyticsQuery(filters = {}) {
  const { period = 'this_month', startDate = '', endDate = '', groupBy, type } = filters;
  const params = {};
  if (period === 'custom') {
    params.period = 'custom';
    params.start_date = startDate;
    params.end_date = endDate;
  } else if (period) {
    params.period = period;
  }
  if (groupBy) {
    params.group_by = groupBy;
  }
  if (type) {
    params.type = type;
  }
  return buildQueryString(params);
}

export const analyticsService = {
  getSummary(filters = {}) {
    return apiRequest(`/api/analytics/summary${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getIncomeExpenseTrend(filters = {}) {
    return apiRequest(`/api/analytics/income-expense-trend${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getCategoryBreakdown(filters = {}) {
    return apiRequest(`/api/analytics/category-breakdown${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getIncomeCategoryBreakdown(filters = {}) {
    return apiRequest(
      `/api/analytics/income-category-breakdown${buildAnalyticsQuery({
        period: filters.period,
        startDate: filters.startDate,
        endDate: filters.endDate,
      })}`,
      {
        method: 'GET',
        auth: true,
      }
    );
  },

  getPaymentMethodBreakdown(filters = {}) {
    return apiRequest(`/api/analytics/payment-method-breakdown${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getChannelBreakdown(filters = {}) {
    return apiRequest(`/api/analytics/channel-breakdown${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getSavingsTrend(filters = {}) {
    return apiRequest(`/api/analytics/savings-trend${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getInsights(filters = {}) {
    return apiRequest(`/api/analytics/insights${buildAnalyticsQuery(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },
};
