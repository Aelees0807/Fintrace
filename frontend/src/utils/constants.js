// Centralized application constants aligned with Phase 0 schema & API spec

export const PAYMENT_METHODS = [
  { value: 'upi', label: 'UPI' },
  { value: 'cash', label: 'Cash' },
  { value: 'debit_card', label: 'Debit Card' },
  { value: 'credit_card', label: 'Credit Card' },
  { value: 'net_banking', label: 'Net Banking' },
  { value: 'bank_transfer', label: 'Bank Transfer' },
  { value: 'other', label: 'Other' },
];

export const DEFAULT_CHANNEL_BY_PAYMENT_METHOD = {
  upi: 'online',
  cash: 'offline',
  debit_card: 'online',
  credit_card: 'online',
  net_banking: 'online',
  bank_transfer: 'online',
  other: null,
};

export function isChannelLockedForMethod(method) {
  return DEFAULT_CHANNEL_BY_PAYMENT_METHOD[method] !== null && DEFAULT_CHANNEL_BY_PAYMENT_METHOD[method] !== undefined;
}

export function getDefaultChannelForPaymentMethod(method) {
  return DEFAULT_CHANNEL_BY_PAYMENT_METHOD[method] || 'online';
}

export function getChannelDetectionLabel(method, channel) {
  if (!isChannelLockedForMethod(method)) {
    return 'Manual selection for Other';
  }
  return channel === 'offline' ? 'Offline · Auto-detected' : 'Online · Auto-detected';
}

export const TRANSACTION_CHANNELS = [
  { value: 'online', label: 'Online' },
  { value: 'offline', label: 'Offline' },
];

export const TRANSACTION_TYPES = [
  { value: 'expense', label: 'Expense' },
  { value: 'income', label: 'Income' },
];

export const CATEGORY_TYPES = [
  { value: 'expense', label: 'Expense' },
  { value: 'income', label: 'Income' },
  { value: 'both', label: 'Both' },
];

export const CURRENCY_OPTIONS = [
  { value: 'INR', label: 'INR (₹) — Indian Rupee', symbol: '₹', locale: 'en-IN' },
  { value: 'USD', label: 'USD ($) — US Dollar', symbol: '$', locale: 'en-US' },
  { value: 'EUR', label: 'EUR (€) — Euro', symbol: '€', locale: 'en-IE' },
  { value: 'GBP', label: 'GBP (£) — British Pound', symbol: '£', locale: 'en-GB' },
];

export const DATE_FORMAT_OPTIONS = [
  { value: 'DD MMM YYYY', label: '09 Dec 2026 (DD MMM YYYY)' },
  { value: 'DD/MM/YYYY', label: '09/12/2026 (DD/MM/YYYY)' },
  { value: 'MM/DD/YYYY', label: '12/09/2026 (MM/DD/YYYY)' },
  { value: 'YYYY-MM-DD', label: '2026-12-09 (ISO YYYY-MM-DD)' },
];

export const REPORT_FREQUENCIES = [
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'yearly', label: 'Yearly' },
];

export const REPORT_FORMATS = [
  { value: 'pdf', label: 'PDF Statement (.pdf)' },
  { value: 'excel', label: 'Excel Workbook (.xlsx)' },
  { value: 'csv', label: 'CSV Spreadsheet (.csv)' },
  { value: 'html_summary', label: 'Email HTML Summary Only' },
];

export const CATEGORY_COLOR_PALETTE = [
  '#0F766E',
  '#EA580C',
  '#2563EB',
  '#DB2777',
  '#DC2626',
  '#7C3AED',
  '#D97706',
  '#0D9488',
  '#0284C7',
  '#16A34A',
  '#059669',
  '#64748B',
];

export const CATEGORY_ICON_OPTIONS = [
  'utensils',
  'shopping-bag',
  'car',
  'heart-pulse',
  'graduation-cap',
  'film',
  'receipt',
  'home',
  'plane',
  'briefcase',
  'building-2',
  'laptop',
  'trending-up',
  'circle-dot',
  'coffee',
  'gift',
  'shield',
];

export function getPaymentMethodLabel(value) {
  return PAYMENT_METHODS.find((m) => m.value === value)?.label || value;
}

export function getChannelLabel(value) {
  return TRANSACTION_CHANNELS.find((c) => c.value === value)?.label || value;
}
