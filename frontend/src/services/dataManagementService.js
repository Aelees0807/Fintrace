import { ApiError, apiRequest, getValidAccessToken } from './api';

function resolveBackendOrigin(rawUrl) {
  const cleaned = (rawUrl || 'http://localhost:5000').trim().replace(/\/+$/, '');
  return cleaned.replace(/\/api(\/v1)?$/, '');
}

const API_ORIGIN = resolveBackendOrigin(import.meta.env.VITE_API_BASE_URL);
export const MAX_BACKUP_FILE_BYTES = 5 * 1024 * 1024;

async function downloadAuthenticatedFile(path, fallbackFileName) {
  let token = await getValidAccessToken(false);
  let resp = await fetch(`${API_ORIGIN}${path}`, {
    method: 'GET',
    headers: { Authorization: `Bearer ${token}` },
  });

  if (resp.status === 401) {
    token = await getValidAccessToken(true);
    resp = await fetch(`${API_ORIGIN}${path}`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}` },
    });
  }

  if (!resp.ok) {
    let message = `Download failed (${resp.status}).`;
    try {
      const errPayload = await resp.json();
      message = errPayload?.error?.message || message;
    } catch {
      // ignore non-JSON binary error bodies
    }
    throw new ApiError(message, { status: resp.status });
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
}

export async function parseAndValidateBackupFile(file) {
  if (!file) {
    throw new Error('Please choose a Fintrace JSON backup file.');
  }
  const name = String(file.name || '').toLowerCase();
  if (!name.endsWith('.json')) {
    throw new Error('Invalid file type. Only .json Fintrace backup files are supported.');
  }
  if (file.size > MAX_BACKUP_FILE_BYTES) {
    throw new Error('Backup file exceeds the maximum 5 MB upload limit.');
  }

  const rawText = await file.text();
  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch {
    throw new Error('Selected file does not contain valid JSON.');
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('Backup JSON must be an object.');
  }
  return parsed;
}

export const dataManagementService = {
  exportPersonalData(format = 'json') {
    const ext = format === 'excel' ? 'xlsx' : format;
    return downloadAuthenticatedFile(
      `/api/data-management/export?format=${encodeURIComponent(format)}`,
      `fintrace-personal-data.${ext}`
    );
  },

  downloadBackup() {
    return downloadAuthenticatedFile('/api/data-management/backup', 'fintrace-backup.json');
  },

  previewRestore(backup, conflictMode = 'skip') {
    return apiRequest('/api/data-management/restore/preview', {
      method: 'POST',
      body: {
        backup,
        conflict_mode: conflictMode,
      },
      auth: true,
    });
  },

  executeRestore(backup, { conflictMode = 'skip', confirm = true } = {}) {
    return apiRequest('/api/data-management/restore', {
      method: 'POST',
      body: {
        backup,
        conflict_mode: conflictMode,
        confirm: Boolean(confirm),
      },
      auth: true,
    });
  },
};
