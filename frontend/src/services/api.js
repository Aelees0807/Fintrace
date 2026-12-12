import { supabase } from './supabaseClient';

function resolveBackendOrigin(rawUrl) {
  const cleaned = (rawUrl || 'http://localhost:5000').trim().replace(/\/+$/, '');
  return cleaned.replace(/\/api(\/v1)?$/, '');
}

const API_ORIGIN = resolveBackendOrigin(import.meta.env.VITE_API_BASE_URL);

export class ApiError extends Error {
  constructor(message, { status = 500, code = 'API_ERROR', details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function buildQueryString(params = {}) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      sp.set(key, String(value).trim());
    }
  });
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

export async function getValidAccessToken(forceRefresh = false) {
  if (!supabase) {
    throw new ApiError('Supabase client is not configured.', {
      status: 500,
      code: 'SUPABASE_NOT_CONFIGURED',
    });
  }

  if (forceRefresh) {
    const { data, error } = await supabase.auth.refreshSession();
    if (error || !data?.session?.access_token) {
      throw new ApiError('Your authentication session has expired. Please sign in again.', {
        status: 401,
        code: 'SESSION_EXPIRED',
      });
    }
    return data.session.access_token;
  }

  const { data, error } = await supabase.auth.getSession();
  if (error || !data?.session?.access_token) {
    throw new ApiError('Your authentication session has expired. Please sign in again.', {
      status: 401,
      code: 'SESSION_MISSING',
    });
  }
  return data.session.access_token;
}

async function performFetch(path, { method, body, token }) {
  const headers = {
    'Content-Type': 'application/json',
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  try {
    return await fetch(`${API_ORIGIN}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError('Unable to connect to Fintrace backend server. Please verify it is running.', {
      status: 0,
      code: 'NETWORK_ERROR',
    });
  }
}

export async function apiRequest(
  path,
  { method = 'GET', body, auth = true, includeMeta = false } = {}
) {
  let token = auth ? await getValidAccessToken(false) : null;
  let response = await performFetch(path, { method, body, token });

  // Retry once on 401 by refreshing the Supabase session cleanly
  if (auth && response.status === 401) {
    token = await getValidAccessToken(true);
    response = await performFetch(path, { method, body, token });
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok || (payload && payload.success === false)) {
    const errObj = payload?.error || {};
    throw new ApiError(errObj.message || `Request failed with status ${response.status}.`, {
      status: response.status,
      code: errObj.code || 'HTTP_ERROR',
      details: errObj.details || null,
    });
  }

  if (includeMeta) {
    return {
      data: payload?.data ?? [],
      meta: payload?.meta ?? null,
    };
  }
  return payload?.data ?? payload;
}

export const healthApi = {
  check: () => apiRequest('/api/health', { auth: false }),
};

export const usersApi = {
  getMe: () => apiRequest('/api/users/me', { method: 'GET', auth: true }),
  updateMe: (updates) => apiRequest('/api/users/me', { method: 'PATCH', body: updates, auth: true }),
};
