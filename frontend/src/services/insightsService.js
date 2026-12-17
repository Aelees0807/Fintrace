import { apiRequest, buildQueryString } from './api';

function buildParams(filters = {}) {
  return buildQueryString({
    period: filters.period,
    start_date: filters.startDate,
    end_date: filters.endDate,
    include_dismissed: filters.includeDismissed ? 'true' : undefined,
  });
}

export const insightsService = {
  getOverview(filters = {}) {
    return apiRequest(`/api/insights${buildParams(filters)}`, { method: 'GET', auth: true });
  },

  getSpendingPatterns(filters = {}) {
    return apiRequest(`/api/insights/spending-patterns${buildParams(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getAnomalies(filters = {}) {
    return apiRequest(`/api/insights/anomalies${buildParams(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getSavingsAnalysis(filters = {}) {
    return apiRequest(`/api/insights/savings-analysis${buildParams(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getRecommendations(filters = {}) {
    return apiRequest(`/api/insights/recommendations${buildParams(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  getFinancialHealth(filters = {}) {
    return apiRequest(`/api/insights/financial-health${buildParams(filters)}`, {
      method: 'GET',
      auth: true,
    });
  },

  markRead(insightId) {
    return apiRequest(`/api/insights/${insightId}/read`, {
      method: 'PATCH',
      auth: true,
    });
  },

  dismiss(insightId) {
    return apiRequest(`/api/insights/${insightId}/dismiss`, {
      method: 'PATCH',
      auth: true,
    });
  },
};
