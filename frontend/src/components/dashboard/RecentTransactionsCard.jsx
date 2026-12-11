import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, ArrowDownLeft, Receipt, AlertCircle } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '../common';
import { getChannelLabel, getPaymentMethodLabel } from '../../utils/constants';
import { formatCurrency, formatDate } from '../../utils/formatters';
import { CategoryIcon } from '../../utils/categoryIcons';

export function RecentTransactionsCard({
  transactions,
  categoryMap,
  currency,
  dateFormat,
  loading = false,
  error = null,
  onRetry,
  onAddTransaction,
}) {
  return (
    <Card
      title="Recent Transactions"
      subtitle="Latest records from your authenticated ledger"
      action={
        <Link to="/transactions">
          <Button variant="ghost" size="sm">
            View all
            <ArrowRight size={14} />
          </Button>
        </Link>
      }
    >
      {error ? (
        <EmptyState
          icon={AlertCircle}
          title="Unable to load recent transactions"
          description={error}
          action={
            onRetry && (
              <Button variant="secondary" size="sm" onClick={onRetry}>
                Retry
              </Button>
            )
          }
        />
      ) : loading && transactions.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '6px 0' }}>
              <Skeleton width="55%" height={18} />
              <Skeleton width="22%" height={18} />
            </div>
          ))}
        </div>
      ) : transactions.length === 0 ? (
        <EmptyState
          icon={Receipt}
          title="No transactions recorded yet"
          description="Add your first income or expense transaction to start tracking your financial moves."
          action={
            <Button variant="primary" size="sm" onClick={onAddTransaction}>
              Add Transaction
            </Button>
          }
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {transactions.map((txn) => {
            const cat = txn.category || categoryMap.get(txn.categoryId) || {
              name: 'Other',
              icon: 'circle-dot',
              color: '#64748B',
            };
            const isIncome = txn.type === 'income';

            return (
              <div
                key={txn.id}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 'var(--space-3)',
                  padding: '10px 4px',
                  borderBottom: '1px solid var(--border-default)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', minWidth: 0 }}>
                  <span
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: 'var(--radius-md)',
                      backgroundColor: `${cat.color}18`,
                      color: cat.color,
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                    }}
                  >
                    <CategoryIcon name={cat.icon} size={17} />
                  </span>
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: 'var(--text-base)',
                        fontWeight: 500,
                        color: 'var(--text-primary)',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {txn.title}
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginTop: 2 }}>
                      <span style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>{cat.name}</span>
                      <span style={{ color: 'var(--border-strong)', fontSize: 10 }}>•</span>
                      <span className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                        {formatDate(txn.date, dateFormat)}
                      </span>
                      <span style={{ color: 'var(--border-strong)', fontSize: 10 }}>•</span>
                      <Badge variant="neutral">{getPaymentMethodLabel(txn.paymentMethod)}</Badge>
                      <Badge variant={txn.channel === 'online' ? 'info' : 'neutral'}>
                        {getChannelLabel(txn.channel)}
                      </Badge>
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                  <span
                    style={{
                      width: 20,
                      height: 20,
                      borderRadius: 'var(--radius-full)',
                      backgroundColor: isIncome ? 'var(--color-success-bg)' : 'var(--color-error-bg)',
                      color: isIncome ? 'var(--color-success)' : 'var(--color-error)',
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                    title={isIncome ? 'Income' : 'Expense'}
                  >
                    {isIncome ? <ArrowDownLeft size={12} /> : <ArrowUpRight size={12} />}
                  </span>
                  <span
                    className="tabular-nums"
                    style={{
                      fontSize: 'var(--text-base)',
                      fontWeight: 600,
                      color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                    }}
                  >
                    {formatCurrency(txn.amount, currency, { showSign: isIncome })}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
