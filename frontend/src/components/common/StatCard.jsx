import React from 'react';
import { TrendingUp, TrendingDown } from 'lucide-react';

export function StatCard({
  label,
  value,
  icon: Icon,
  changePct,
  changeLabel = 'vs last month',
  footerText = '',
  invertTrendColor = false,
  accentTone = 'primary',
}) {
  const hasTrend = typeof changePct === 'number' && Number.isFinite(changePct);
  const isUp = changePct >= 0;

  // For expenses, an increase is semantically negative (red) and a decrease is positive (green)
  const isPositiveOutcome = invertTrendColor ? !isUp : isUp;

  const toneColors = {
    primary: { bg: 'var(--color-primary-soft)', color: 'var(--color-primary)' },
    success: { bg: 'var(--color-success-bg)', color: 'var(--color-success)' },
    error: { bg: 'var(--color-error-bg)', color: 'var(--color-error)' },
    neutral: { bg: 'var(--bg-subtle)', color: 'var(--text-primary)' },
  }[accentTone] || { bg: 'var(--color-primary-soft)', color: 'var(--color-primary)' };

  return (
    <div className="ft-card" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
        <span style={{ fontSize: 'var(--text-sm)', fontWeight: 500, color: 'var(--text-secondary)' }}>
          {label}
        </span>
        {Icon && (
          <span
            style={{
              width: 34,
              height: 34,
              borderRadius: 'var(--radius-md)',
              backgroundColor: toneColors.bg,
              color: toneColors.color,
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Icon size={17} aria-hidden="true" />
          </span>
        )}
      </div>

      <div
        className="tabular-nums"
        style={{
          fontSize: 'var(--text-2xl)',
          fontWeight: 700,
          letterSpacing: '-0.025em',
          color: 'var(--text-primary)',
          lineHeight: 1.2,
        }}
      >
        {value}
      </div>

      {hasTrend ? (
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 'var(--text-xs)', flexWrap: 'wrap' }}>
          <span
            className="tabular-nums"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 3,
              fontWeight: 600,
              color: isPositiveOutcome ? 'var(--color-success)' : 'var(--color-error)',
              backgroundColor: isPositiveOutcome ? 'var(--color-success-bg)' : 'var(--color-error-bg)',
              padding: '2px 7px',
              borderRadius: 'var(--radius-full)',
            }}
          >
            {isUp ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
            {isUp ? '+' : ''}
            {changePct}%
          </span>
          <span style={{ color: 'var(--text-muted)' }}>{changeLabel}</span>
        </div>
      ) : footerText ? (
        <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
          {footerText}
        </div>
      ) : null}
    </div>
  );
}
