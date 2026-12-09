import { CURRENCY_OPTIONS } from './constants.js';

/**
 * Formats numeric amount using the user's selected currency and locale.
 * Defaults to Indian numbering system (en-IN) for INR.
 */
export function formatCurrency(amount, currencyCode = 'INR', options = {}) {
  const num = Number(amount);
  if (!Number.isFinite(num)) return '₹0.00';

  const config = CURRENCY_OPTIONS.find((c) => c.value === currencyCode) || CURRENCY_OPTIONS[0];
  const { compact = false, showSign = false, decimals = 2 } = options;

  const formatted = new Intl.NumberFormat(config.locale, {
    style: 'currency',
    currency: config.value,
    notation: compact ? 'compact' : 'standard',
    minimumFractionDigits: compact ? 0 : decimals,
    maximumFractionDigits: compact ? 1 : decimals,
  }).format(Math.abs(num));

  if (num < 0) return `-${formatted}`;
  if (showSign && num > 0) return `+${formatted}`;
  return formatted;
}

const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/**
 * Formats an ISO YYYY-MM-DD date string according to user preference.
 */
export function formatDate(isoDate, format = 'DD MMM YYYY') {
  if (!isoDate) return '—';
  const [y, m, d] = isoDate.split('-');
  if (!y || !m || !d) return isoDate;

  const monthIdx = parseInt(m, 10) - 1;
  const monthShort = MONTHS_SHORT[monthIdx] || m;

  switch (format) {
    case 'DD/MM/YYYY':
      return `${d}/${m}/${y}`;
    case 'MM/DD/YYYY':
      return `${m}/${d}/${y}`;
    case 'YYYY-MM-DD':
      return `${y}-${m}-${d}`;
    case 'DD MMM YYYY':
    default:
      return `${d} ${monthShort} ${y}`;
  }
}

export function formatMonthLabel(ym) {
  if (!ym || !ym.includes('-')) return ym;
  const [y, m] = ym.split('-');
  const idx = parseInt(m, 10) - 1;
  return `${MONTHS_SHORT[idx] || m} ${y}`;
}

export function getTodayISO() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function escapeCsvCell(value) {
  const str = value == null ? '' : String(value);
  // Prevent CSV spreadsheet formula injection (=, +, -, @, tab, CR)
  const sanitized = /^[=+\-@\t\r]/.test(str) ? `'${str}` : str;
  if (/[",\n\r]/.test(sanitized)) {
    return `"${sanitized.replace(/"/g, '""')}"`;
  }
  return sanitized;
}
