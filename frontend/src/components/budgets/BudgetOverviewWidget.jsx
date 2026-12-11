import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Target, Plus } from 'lucide-react';
import { BUDGET_STATUS_META, budgetService } from '../../services/budgetService';
import { formatCurrency } from '../../utils/formatters';
import { Badge, Button, Card, EmptyState, Skeleton } from '../common';

export function BudgetOverviewWidget({ dataVersion = 0, currency = 'INR' }) {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setUnavailable(false);

    budgetService
      .getSummary({ timeframe: 'active' })
      .then((res) => {
        if (!cancelled) setSummary(res);
      })
      .catch(() => {
        if (!cancelled) setUnavailable(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [dataVersion]);

  if (unavailable) return null;

  const utilNum = Number(summary?.utilization_percentage || 0);
  const statusMeta = BUDGET_STATUS_META[summary?.overall_status] || BUDGET_STATUS_META.healthy;

  return (
    <Card
      title="Budget Overview"
      subtitle="Active spending limits & utilization"
      action={
        <Link to="/budgets">
          <Button variant="ghost" size="sm">
            Manage Budgets
            <ArrowRight size={14} />
          </Button>
        </Link>
      }
    >
      {loading && !summary ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Skeleton width="60%" height={20} />
          <Skeleton width="100%" height={12} />
          <Skeleton width="80%" height={18} />
        </div>
      ) : !summary || summary.active_budgets_count === 0 ? (
        <EmptyState
          icon={Target}
          title="No active budgets configured"
          description="Set an overall monthly cap or category spending limits to monitor expenses automatically."
          action={
            <Link to="/budgets">
              <Button variant="primary" size="sm">
                <Plus size={14} /> Create Budget
              </Button>
            </Link>
          }
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 'var(--space-3)' }}>
            <div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Total Budget</div>
              <div className="tabular-nums" style={{ fontSize: 'var(--text-lg)', fontWeight: 700 }}>
                {formatCurrency(summary.total_budget, currency)}
              </div>
            </div>
            <div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Total Spent</div>
              <div className="tabular-nums" style={{ fontSize: 'var(--text-lg)', fontWeight: 700 }}>
                {formatCurrency(summary.total_spent, currency)}
              </div>
            </div>
            <div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Remaining</div>
              <div
                className="tabular-nums"
                style={{
                  fontSize: 'var(--text-lg)',
                  fontWeight: 700,
                  color: Number(summary.remaining_amount) < 0 ? 'var(--color-error)' : 'var(--color-success)',
                }}
              >
                {formatCurrency(summary.remaining_amount, currency)}
              </div>
            </div>
            <div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Active / Exceeded</div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 4 }}>
                <Badge variant="neutral" className="tabular-nums">
                  {summary.active_budgets_count} active
                </Badge>
                {summary.exceeded_budgets_count > 0 && (
                  <Badge variant="error" className="tabular-nums">
                    {summary.exceeded_budgets_count} exceeded
                  </Badge>
                )}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--text-xs)' }}>
              <span style={{ color: 'var(--text-secondary)' }}>Overall Budget Utilization</span>
              <span className="tabular-nums" style={{ fontWeight: 700, color: statusMeta.barColor }}>
                {summary.utilization_percentage}% ({statusMeta.label})
              </span>
            </div>
            <div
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
                }}
              />
            </div>
          </div>
        </div>
      )}
    </Card>
  );
}
