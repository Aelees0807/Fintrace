import { apiRequest, buildQueryString } from './api';

export function normalizeCategoryFromApi(row) {
  if (!row) return null;
  return {
    id: row.id,
    userId: row.user_id,
    name: row.name,
    icon: row.icon || 'circle-dot',
    color: row.color || '#64748B',
    type: row.type,
    isDefault: Boolean(row.is_default),
    isSystem: Boolean(row.is_default),
    transactionCount: Number(row.transaction_count ?? 0),
    totalAmount: row.total_amount ?? '0.00',
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

export const categoryService = {
  async list(params = {}) {
    const qs = buildQueryString(params);
    const rows = await apiRequest(`/api/categories${qs}`, { method: 'GET', auth: true });
    return (rows || []).map(normalizeCategoryFromApi);
  },

  async create(payload) {
    const row = await apiRequest('/api/categories', {
      method: 'POST',
      body: {
        name: payload.name,
        type: payload.type,
        icon: payload.icon,
        color: payload.color,
      },
      auth: true,
    });
    return normalizeCategoryFromApi(row);
  },

  async update(id, payload) {
    const row = await apiRequest(`/api/categories/${id}`, {
      method: 'PATCH',
      body: {
        name: payload.name,
        type: payload.type,
        icon: payload.icon,
        color: payload.color,
      },
      auth: true,
    });
    return normalizeCategoryFromApi(row);
  },

  async remove(id, reassignTo = null) {
    const qs = reassignTo ? buildQueryString({ reassign_to: reassignTo }) : '';
    return apiRequest(`/api/categories/${id}${qs}`, {
      method: 'DELETE',
      auth: true,
    });
  },
};
