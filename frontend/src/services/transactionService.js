import { apiRequest, buildQueryString } from './api';

export function normalizeTransactionFromApi(row) {
  if (!row) return null;
  return {
    id: row.id,
    userId: row.user_id,
    categoryId: row.category_id,
    recurringTransactionId: row.recurring_transaction_id || null,
    category: row.category || null,
    title: row.title,
    description: row.description || '',
    amount: row.amount,
    type: row.transaction_type,
    date: row.transaction_date,
    paymentMethod: row.payment_method,
    channel: row.transaction_channel,
    notes: row.notes || '',
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

export function serializeTransactionPayload(form) {
  return {
    title: form.title,
    amount: String(form.amount),
    transaction_type: form.type,
    category_id: form.categoryId,
    transaction_date: form.date,
    payment_method: form.paymentMethod,
    transaction_channel: form.channel,
    description: form.description || null,
    notes: form.notes || null,
  };
}

export const transactionService = {
  async list(params = {}) {
    const qs = buildQueryString(params);
    const res = await apiRequest(`/api/transactions${qs}`, {
      method: 'GET',
      auth: true,
      includeMeta: true,
    });
    return {
      items: (res.data || []).map(normalizeTransactionFromApi),
      meta: res.meta || { page: 1, per_page: 10, total: 0, total_pages: 1 },
    };
  },

  async getById(id) {
    const row = await apiRequest(`/api/transactions/${id}`, { method: 'GET', auth: true });
    return normalizeTransactionFromApi(row);
  },

  async create(form) {
    const row = await apiRequest('/api/transactions', {
      method: 'POST',
      body: serializeTransactionPayload(form),
      auth: true,
    });
    return normalizeTransactionFromApi(row);
  },

  async update(id, form) {
    const row = await apiRequest(`/api/transactions/${id}`, {
      method: 'PATCH',
      body: serializeTransactionPayload(form),
      auth: true,
    });
    return normalizeTransactionFromApi(row);
  },

  async remove(id) {
    return apiRequest(`/api/transactions/${id}`, {
      method: 'DELETE',
      auth: true,
    });
  },
};
