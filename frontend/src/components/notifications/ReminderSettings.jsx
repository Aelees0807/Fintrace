import React from 'react';
import { REMINDER_TIMING_OPTIONS } from '../../services/notificationPreferenceService';

export function ReminderSettings({ selectedDays = [0, 1, 3], onChange }) {
  const activeSet = new Set((selectedDays || []).map((d) => Number(d)));

  const toggleDay = (dayVal) => {
    const next = new Set(activeSet);
    if (next.has(dayVal)) {
      next.delete(dayVal);
    } else {
      next.add(dayVal);
    }
    onChange?.(Array.from(next).sort((a, b) => a - b));
  };

  return (
    <div className="ft-field">
      <span className="ft-label">Recurring Payment &amp; Income Reminder Timing</span>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
          gap: 'var(--space-2)',
          marginTop: 4,
        }}
      >
        {REMINDER_TIMING_OPTIONS.map((opt) => {
          const checked = activeSet.has(opt.value);
          return (
            <label
              key={opt.value}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                padding: '10px 12px',
                borderRadius: 'var(--radius-md)',
                border: `1px solid ${checked ? 'var(--color-primary)' : 'var(--border-default)'}`,
                backgroundColor: checked ? 'var(--color-primary-soft)' : 'var(--bg-surface)',
                cursor: 'pointer',
                fontSize: 'var(--text-sm)',
                fontWeight: checked ? 600 : 500,
              }}
            >
              <input
                type="checkbox"
                checked={checked}
                onChange={() => toggleDay(opt.value)}
              />
              <span>{opt.label}</span>
            </label>
          );
        })}
      </div>
      <span className="ft-helper-text">
        Applied across active recurring schedules unless overridden per schedule. Evaluates in your configured timezone.
      </span>
    </div>
  );
}
