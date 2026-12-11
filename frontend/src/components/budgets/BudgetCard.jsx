import React from 'react';
import { Pencil, Trash2, LineChart, Target } from 'lucide-react';
import { BUDGET_STATUS_META } from '../../services/budgetService';
import { CategoryIcon } from '../../utils/categoryIcons';
import { formatCurrency, formatDate } from '../../utils/formatters';
import { Badge, Button } from '../common';

const PERIOD_LABELS = {
  weekly: 'Weekly',
  monthly: 'Monthly',
  quarterly: 'Quarterly',
  yearly: 'Yearly',
  custom: 'Custom',
};

export function BudgetCard({
  budget,
  currency = 'INR',
  dateFormat = 'DD MMM YYYY',
  onEdit,
  onDelete,
  onViewProgress,
}) {
  const statusMeta = BUDGET_STATUS_META[budget.status] || BUDGET_STATUS_META.healthy;
  const utilNum = Number(budget.utilization_pct || 0);
  const remainingNum = Number(budget.remaining_amount || 0);
  const exceededNum = Number(budget.exceeded_amount || 0);
  const isOverall = budget.budget_type === 'overall';
  const catColor = budget.category?.color || 'var(--color-primary)';

  return (
    <div
      className="ft-card"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--space-4)',
        borderLeft: isOverall ? '4px solid var(--color-primary)' : undefined,
      }}
    >
      {/* Card Top Row */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', minWidth: 0 }}>
          <span
            style={{
              width: 40,
              height: 40,
              borderRadius: 'var(--radius-md)',
              backgroundColor: isOverall ? 'var(--color-primary-soft)' : `${catColor}1A`,
              color: isOverall ? 'var(--color-primary)' : catColor,
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            {isOverall ? (
              <Target size={19} aria-hidden="true" />
            ) : (
              <CategoryIcon name={budget.category?.icon || 'circle-dot'} size={19} />
            )}
          </span>
          <div style={{ minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <h3
                style={{
                  fontSize: 'var(--text-md)',
                  fontWeight: 600,
                  color: 'var(--text-primary)',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {budget.scope_name}
              </h3>
              <Badge variant={statusMeta.variant}>{statusMeta.label}</Badge>
            </div>
            <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 2 }}>
              {PERIOD_LABELS[budget.period] || budget.period} • {formatDate(budget.start_date, dateFormat)} –{' '}
              {formatDate(budget.end_date, dateFormat)}
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 2, flexShrink: 0 }}>
          <Button
            variant="ghost"
            iconOnly
            onClick={() => onViewProgress?.(budget)}
            aria-label={`View progress for ${budget.scope_name}`}
            title="View spending progress"
          >
            <LineChart size={15} />
          </Button>
          <Button
            variant="ghost"
            iconOnly
            onClick={() => onEdit?.(budget)}
            aria-label={`Edit ${budget.scope_name} budget`}
            title="Edit budget"
          >
            <Pencil size={15} />
          </Button>
          <Button
            variant="ghost"
            iconOnly
            onClick={() => onDelete?.(budget)}
            aria-label={`Delete ${budget.scope_name} budget`}
            title="Delete budget"
            style={{ color: 'var(--color-error)' }}
          >
            <Trash2 size={15} />
          </Button>
        </div>
      </div>

      {/* Progress Bar */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontSize: 'var(--text-sm)' }}>
          <span className="tabular-nums" style={{ color: 'var(--text-secondary)' }}>
            Spent:{' '}
            <strong style={{ color: 'var(--text-primary)' }}>
              {formatCurrency(budget.spent_amount, currency)}
            </strong>{' '}
            of {formatCurrency(budget.amount, currency)}
          </span>
          <span
            className="tabular-nums"
            style={{
              fontWeight: 700,
              color: statusMeta.barColor,
            }}
          >
            {budget.utilization_pct}%
          </span>
        </div>

        <div
          role="progressbar"
          aria-valuenow={Math.min(100, Math.round(utilNum))}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`${budget.scope_name} utilization`}
          style={{
            height: 8,
            width: '100%',
            borderRadius: 'var(--radius-full)',
            backgroundColor: 'var(--bg-subtle)',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              width: `${Math.min(100, Math.max(0, utilNum))}%`,
              height: '100%',
              backgroundColor: statusMeta.barColor,
              borderRadius: 'var(--radius-full)',
              transition: 'width 0.3s ease',
            }}
          />
        </div>
      </div>

      {/* Footer Metrics */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          paddingTop: 'var(--space-2)',
          borderTop: '1px solid var(--border-default)',
          fontSize: 'var(--text-xs)',
        }}
      >
        <span className="tabular-nums" style={{ color: 'var(--text-muted)' }}>
          {budget.transaction_count} expense txn{budget.transaction_count === 1 ? '' : 's'}
          {budget.is_active ? ` • ${budget.days_remaining}d left` : ` • ${budget.timeframe}`}
        </span>
        {exceededNum > 0 ? (
          <span className="tabular-nums" style={{ fontWeight: 600, color: 'var(--color-error)' }}>
            Exceeded by {formatCurrency(exceededNum, currency)}
          </span>
        ) : (
          <span className="tabular-nums" style={{ fontWeight: 600, color: 'var(--color-success)' }}>
            {formatCurrency(remainingNum, currency)} remaining
          </span>
        )}
      </div>
    </div>
  );
}
