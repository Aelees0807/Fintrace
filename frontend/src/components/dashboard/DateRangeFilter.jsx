import React from 'react';
import { Calendar, AlertCircle } from 'lucide-react';
import { DATE_RANGE_PRESETS } from '../../services/analyticsService';
import { formatDate } from '../../utils/formatters';
import { Badge, Card, Input } from '../common';

export function DateRangeFilter({
  period,
  onSelectPeriod,
  customStartDate,
  onCustomStartChange,
  customEndDate,
  onCustomEndChange,
  customRangeError,
  todayIso,
  resolvedDateRange,
  dateFormat = 'DD MMM YYYY',
  extraRight = null,
}) {
  const activeRangeText = resolvedDateRange
    ? `${formatDate(resolvedDateRange.start_date, dateFormat)} – ${formatDate(
        resolvedDateRange.end_date,
        dateFormat
      )}`
    : null;

  return (
    <Card>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 'var(--space-3)',
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <Calendar size={16} style={{ color: 'var(--color-primary)' }} aria-hidden="true" />
            <span style={{ fontSize: 'var(--text-sm)', fontWeight: 600, color: 'var(--text-primary)' }}>
              Date Range
            </span>
            {activeRangeText && (
              <Badge variant="primary" className="tabular-nums">
                {activeRangeText}
              </Badge>
            )}
          </div>

          {extraRight}
        </div>

        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }} role="group" aria-label="Date range presets">
          {DATE_RANGE_PRESETS.map((preset) => {
            const active = period === preset.value;
            return (
              <button
                key={preset.value}
                type="button"
                onClick={() => onSelectPeriod(preset.value)}
                className={`ft-btn ft-btn-sm ${active ? 'ft-btn-primary' : 'ft-btn-secondary'}`}
                aria-pressed={active}
              >
                {preset.label}
              </button>
            );
          })}
        </div>

        {period === 'custom' && (
          <div
            style={{
              display: 'flex',
              alignItems: 'flex-end',
              gap: 'var(--space-3)',
              flexWrap: 'wrap',
              paddingTop: 'var(--space-2)',
              borderTop: '1px solid var(--border-default)',
            }}
          >
            <div style={{ width: 170 }}>
              <Input
                label="From Date"
                type="date"
                value={customStartDate}
                max={todayIso}
                onChange={(e) => onCustomStartChange(e.target.value)}
              />
            </div>
            <div style={{ width: 170 }}>
              <Input
                label="To Date"
                type="date"
                value={customEndDate}
                max={todayIso}
                onChange={(e) => onCustomEndChange(e.target.value)}
              />
            </div>
            {customRangeError && (
              <div
                role="alert"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  fontSize: 'var(--text-xs)',
                  color: 'var(--color-error)',
                  paddingBottom: 8,
                }}
              >
                <AlertCircle size={14} aria-hidden="true" />
                <span>{customRangeError}</span>
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
