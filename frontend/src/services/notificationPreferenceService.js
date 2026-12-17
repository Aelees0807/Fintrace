import { apiRequest } from './api';

export const REMINDER_TIMING_OPTIONS = [
  { value: 0, label: 'On due date' },
  { value: 1, label: '1 day before' },
  { value: 3, label: '3 days before' },
  { value: 7, label: '7 days before' },
];

export const LANGUAGE_OPTIONS = [
  { value: 'en', label: 'English' },
  { value: 'hi', label: 'Hindi (हिन्दी)' },
  { value: 'gu', label: 'Gujarati (ગુજરાતી)' },
  { value: 'ta', label: 'Tamil (தமிழ்)' },
  { value: 'mr', label: 'Marathi (मराठी)' },
];

export const RETENTION_OPTIONS = [
  { value: 30, label: '30 days' },
  { value: 60, label: '60 days' },
  { value: 90, label: '90 days (Default)' },
  { value: 180, label: '180 days' },
  { value: 365, label: '365 days' },
];

export const notificationPreferenceService = {
  get() {
    return apiRequest('/api/notifications/preferences', {
      method: 'GET',
      auth: true,
    });
  },

  update(payload) {
    return apiRequest('/api/notifications/preferences', {
      method: 'PATCH',
      body: payload,
      auth: true,
    });
  },

  sendTest(channel = 'both', category = 'budgets') {
    return apiRequest('/api/notifications/test', {
      method: 'POST',
      body: { channel, category },
      auth: true,
    });
  },
};
