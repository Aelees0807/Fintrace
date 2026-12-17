import React from 'react';
import { Badge } from '../common';

const PRIORITY_META = {
  informational: { label: 'Info', variant: 'info' },
  success: { label: 'Success', variant: 'success' },
  warning: { label: 'Warning', variant: 'warning' },
  critical: { label: 'Critical', variant: 'error' },
};

const CATEGORY_LABELS = {
  transactions: 'Transaction',
  budgets: 'Budget',
  reminders: 'Reminder',
  reports: 'Report',
  security: 'Security',
};

export function NotificationBadge({ priority = 'informational', category }) {
  const pMeta = PRIORITY_META[priority] || PRIORITY_META.informational;
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
      <Badge variant={pMeta.variant}>{pMeta.label}</Badge>
      {category && (
        <Badge variant="neutral">{CATEGORY_LABELS[category] || category}</Badge>
      )}
    </span>
  );
}
