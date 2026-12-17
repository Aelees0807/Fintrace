import { apiRequest } from './api';

export const OTP_PURPOSE_DELETE_ALL_EXPENSES = 'DELETE_ALL_EXPENSES';

export const securityService = {
  getDeletionStatus() {
    return apiRequest('/api/security/deletion-status', {
      method: 'GET',
      auth: true,
    });
  },

  requestOtp(purpose = OTP_PURPOSE_DELETE_ALL_EXPENSES) {
    return apiRequest('/api/security/otp/request', {
      method: 'POST',
      body: { purpose },
      auth: true,
    });
  },

  verifyOtp({ challengeId, otp, purpose = OTP_PURPOSE_DELETE_ALL_EXPENSES }) {
    return apiRequest('/api/security/otp/verify', {
      method: 'POST',
      body: {
        challenge_id: challengeId,
        otp: String(otp || '').trim(),
        purpose,
      },
      auth: true,
    });
  },

  deleteAllExpenses(authorizationId) {
    return apiRequest('/api/transactions/delete-all-expenses', {
      method: 'POST',
      body: { authorization_id: authorizationId },
      auth: true,
    });
  },
};
