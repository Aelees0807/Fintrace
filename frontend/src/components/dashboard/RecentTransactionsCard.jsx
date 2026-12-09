import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, ArrowDownLeft, Receipt } from 'lucide-react';
import { Badge, Button, Card, EmptyState } from '../common';
import { getChannelLabel, getPaymentMethodLabel } from '../../utils/constants';
import { formatCurrency, formatDate } from '../../utils/formatters';
import { CategoryIcon } from '../../utils/categoryIcons';

export function RecentTransactionsCard({
  transactions,
  categoryMap,
  currency,
  dateFormat,
  onAddTransaction,
}) {
  return (
    <Card
      title="Recent Transactions"
      subtitle="Latest activity across accounts & channels"
      action={
        <Link to="/transactions">
          <Button variant="ghost" size="sm">
            View all
            <ArrowRight size={14} />
          </Button>
        </Link>
      }
    >
      {transactions.length === 0 ? (
        <EmptyState
          icon={Receipt}
          title="No transactions recorded"
          description="Start tracking your income and expenses to see activity here."
          action={
            <Button variant="primary" size="sm" onClick={onAddTransaction}>
              Add Transaction
            </Button>
          }
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {transactions.map((txn) => {
            const cat = categoryMap.get(txn.categoryId) || { name: 'Other', icon: 'circle-dot', color: '#64748B' };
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
