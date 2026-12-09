import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Plus,
  Pencil,
  Trash2,
  RotateCcw,
  RefreshCw,
  AlertCircle,
  ArrowLeftRight,
} from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import {
  getChannelLabel,
  getPaymentMethodLabel,
  PAYMENT_METHODS,
  TRANSACTION_CHANNELS,
  TRANSACTION_TYPES,
} from '../utils/constants';
import { formatCurrency, formatDate } from '../utils/formatters';
import { CategoryIcon } from '../utils/categoryIcons';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Input,
  PageHeader,
  Pagination,
  SearchBar,
  Select,
  Skeleton,
} from '../components/common';

const PAGE_SIZE = 8;

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    transactions,
    categories,
    categoryMap,
    preferences,
    openAddTransactionModal,
    openEditTransactionModal,
    deleteTransaction,
  } = useFinance();
  const { addToast } = useToast();

  const [search, setSearch] = useState(() => searchParams.get('q') || '');
  const [typeFilter, setTypeFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [methodFilter, setMethodFilter] = useState('');
  const [channelFilter, setChannelFilter] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [sortBy, setSortBy] = useState('date_desc');
  const [page, setPage] = useState(1);

  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);

  useEffect(() => {
    const q = searchParams.get('q');
    if (q !== null && q !== search) {
      setSearch(q);
      setPage(1);
    }
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  const filteredTransactions = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = transactions.filter((t) => {
      if (typeFilter && t.type !== typeFilter) return false;
      if (categoryFilter && t.categoryId !== categoryFilter) return false;
      if (methodFilter && t.paymentMethod !== methodFilter) return false;
      if (channelFilter && t.channel !== channelFilter) return false;
      if (startDate && t.date < startDate) return false;
      if (endDate && t.date > endDate) return false;
      if (q) {
        const hay = `${t.title} ${t.description || ''} ${t.notes || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      switch (sortBy) {
        case 'date_asc':
          return a.date.localeCompare(b.date) || a.id.localeCompare(b.id);
        case 'amount_desc':
          return b.amount - a.amount;
        case 'amount_asc':
          return a.amount - b.amount;
        case 'date_desc':
        default:
          return b.date.localeCompare(a.date) || b.id.localeCompare(a.id);
      }
    });
  }, [transactions, search, typeFilter, categoryFilter, methodFilter, channelFilter, startDate, endDate, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filteredTransactions.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginatedRows = filteredTransactions.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const filteredTotals = useMemo(() => {
    let income = 0;
    let expense = 0;
    filteredTransactions.forEach((t) => {
      if (t.type === 'income') income += t.amount;
      else expense += t.amount;
    });
    return { income, expense };
  }, [filteredTransactions]);

  const hasActiveFilters = Boolean(
    search || typeFilter || categoryFilter || methodFilter || channelFilter || startDate || endDate
  );

  const resetFilters = () => {
    setSearch('');
    setTypeFilter('');
    setCategoryFilter('');
    setMethodFilter('');
    setChannelFilter('');
    setStartDate('');
    setEndDate('');
    setSortBy('date_desc');
    setPage(1);
    if (searchParams.has('q')) {
      setSearchParams({});
    }
  };

  const handleSimulatedRefresh = () => {
    setHasError(false);
    setIsLoading(true);
    setTimeout(() => {
      setIsLoading(false);
    }, 350);
  };

  const confirmDelete = () => {
    if (!deleteTarget) return;
    deleteTransaction(deleteTarget.id);
    addToast({
      type: 'success',
      title: 'Transaction deleted',
      message: `"${deleteTarget.title}" was removed from the ledger.`,
    });
    setDeleteTarget(null);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <PageHeader
        title="Transactions"
        description="Search, filter, sort, and manage income and expense entries across all channels."
        actions={
          <>
            <Button variant="secondary" onClick={handleSimulatedRefresh} aria-label="Refresh transactions">
              <RefreshCw size={15} />
              Refresh
            </Button>
            <Button variant="primary" onClick={openAddTransactionModal}>
              <Plus size={16} />
              Add Transaction
            </Button>
          </>
        }
      />

      {/* Search & Multi-Criteria Filter Bar */}
      <Card>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 'var(--space-3)' }}>
            <div style={{ gridColumn: 'span 1' }}>
              <label className="ft-label" style={{ display: 'block', marginBottom: 6 }}>
                Search
              </label>
              <SearchBar
                value={search}
                onChange={(val) => {
                  setSearch(val);
                  setPage(1);
                }}
                placeholder="Title, description, notes..."
              />
            </div>

            <Select
              label="Type"
              placeholder="All Types"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
              options={TRANSACTION_TYPES}
            />

            <Select
              label="Category"
              placeholder="All Categories"
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setPage(1);
              }}
              options={categories.map((c) => ({ value: c.id, label: c.name }))}
            />

            <Select
              label="Payment Method"
              placeholder="All Methods"
              value={methodFilter}
              onChange={(e) => {
                setMethodFilter(e.target.value);
                setPage(1);
              }}
              options={PAYMENT_METHODS}
            />

            <Select
              label="Channel"
              placeholder="All Channels"
              value={channelFilter}
              onChange={(e) => {
                setChannelFilter(e.target.value);
                setPage(1);
              }}
              options={TRANSACTION_CHANNELS}
            />
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'flex-end',
              justifyContent: 'space-between',
              gap: 'var(--space-3)',
              flexWrap: 'wrap',
              paddingTop: 'var(--space-2)',
              borderTop: '1px solid var(--border-default)',
            }}
          >
            <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', alignItems: 'flex-end' }}>
              <div style={{ width: 155 }}>
                <Input
                  label="From Date"
                  type="date"
                  value={startDate}
                  onChange={(e) => {
                    setStartDate(e.target.value);
                    setPage(1);
                  }}
                />
              </div>
              <div style={{ width: 155 }}>
                <Input
                  label="To Date"
                  type="date"
                  value={endDate}
                  onChange={(e) => {
                    setEndDate(e.target.value);
                    setPage(1);
                  }}
                />
              </div>
              <div style={{ width: 185 }}>
                <Select
                  label="Sort By"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  options={[
                    { value: 'date_desc', label: 'Date: Newest First' },
                    { value: 'date_asc', label: 'Date: Oldest First' },
                    { value: 'amount_desc', label: 'Amount: High to Low' },
                    { value: 'amount_asc', label: 'Amount: Low to High' },
                  ]}
                />
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', gap: 'var(--space-3)', fontSize: 'var(--text-sm)' }}>
                <span className="tabular-nums" style={{ color: 'var(--color-success)', fontWeight: 600 }}>
                  In: {formatCurrency(filteredTotals.income, preferences.currency)}
                </span>
                <span className="tabular-nums" style={{ color: 'var(--color-error)', fontWeight: 600 }}>
                  Out: {formatCurrency(filteredTotals.expense, preferences.currency)}
                </span>
              </div>
              {hasActiveFilters && (
                <Button variant="ghost" size="sm" onClick={resetFilters}>
                  <RotateCcw size={14} />
                  Clear Filters
                </Button>
              )}
            </div>
          </div>
        </div>
      </Card>

      {/* Transactions List Card */}
      <Card>
        {hasError ? (
          <EmptyState
            icon={AlertCircle}
            title="Unable to load transactions"
            description="A temporary issue prevented displaying the ledger. Retry to reload demonstration data."
            action={
              <Button variant="primary" size="sm" onClick={handleSimulatedRefresh}>
                Retry
              </Button>
            }
          />
        ) : isLoading ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} style={{ display: 'flex', justifyContent: 'space-between', gap: 16, padding: '8px 0' }}>
                <Skeleton width="42%" height={20} />
                <Skeleton width="18%" height={20} />
                <Skeleton width="15%" height={20} />
              </div>
            ))}
          </div>
        ) : paginatedRows.length === 0 ? (
          <EmptyState
            icon={ArrowLeftRight}
            title={hasActiveFilters ? 'No matching transactions' : 'No transactions yet'}
            description={
              hasActiveFilters
                ? 'Try adjusting or clearing your search and filter criteria.'
                : 'Add your first income or expense transaction to start tracing your finances.'
            }
            action={
              hasActiveFilters ? (
                <Button variant="secondary" onClick={resetFilters}>
                  Reset Filters
                </Button>
              ) : (
                <Button variant="primary" onClick={openAddTransactionModal}>
                  Add Transaction
                </Button>
              )
            }
          />
        ) : (
          <>
            {/* Desktop Table */}
            <div className="ft-table-wrap desktop-only">
              <table className="ft-table">
                <thead>
                  <tr>
                    <th>Transaction</th>
                    <th>Category</th>
                    <th>Date</th>
                    <th>Method</th>
                    <th>Channel</th>
                    <th style={{ textAlign: 'right' }}>Amount</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {paginatedRows.map((txn) => {
                    const cat = categoryMap.get(txn.categoryId) || {
                      name: 'Other',
                      icon: 'circle-dot',
                      color: '#64748B',
                    };
                    const isIncome = txn.type === 'income';
                    return (
                      <tr key={txn.id}>
                        <td>
                          <div style={{ fontWeight: 500, color: 'var(--text-primary)' }}>{txn.title}</div>
                          {txn.description && (
                            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 2 }}>
                              {txn.description}
                            </div>
                          )}
                        </td>
                        <td>
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                            <span
                              style={{
                                width: 26,
                                height: 26,
                                borderRadius: 'var(--radius-sm)',
                                backgroundColor: `${cat.color}1A`,
                                color: cat.color,
                                display: 'inline-flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                              }}
                            >
                              <CategoryIcon name={cat.icon} size={14} />
                            </span>
                            <span style={{ fontSize: 'var(--text-sm)' }}>{cat.name}</span>
                          </span>
                        </td>
                        <td className="tabular-nums" style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
                          {formatDate(txn.date, preferences.dateFormat)}
                        </td>
                        <td>
                          <Badge variant="neutral">{getPaymentMethodLabel(txn.paymentMethod)}</Badge>
                        </td>
                        <td>
                          <Badge variant={txn.channel === 'online' ? 'info' : 'neutral'}>
                            {getChannelLabel(txn.channel)}
                          </Badge>
                        </td>
                        <td
                          className="tabular-nums"
                          style={{
                            textAlign: 'right',
                            fontWeight: 600,
                            color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                          }}
                        >
                          {formatCurrency(txn.amount, preferences.currency, { showSign: isIncome })}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <div style={{ display: 'inline-flex', gap: 4 }}>
                            <Button
                              variant="ghost"
                              iconOnly
                              onClick={() => openEditTransactionModal(txn)}
                              aria-label={`Edit ${txn.title}`}
                            >
                              <Pencil size={15} />
                            </Button>
                            <Button
                              variant="ghost"
                              iconOnly
                              onClick={() => setDeleteTarget(txn)}
                              aria-label={`Delete ${txn.title}`}
                              style={{ color: 'var(--color-error)' }}
                            >
                              <Trash2 size={15} />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile Cards */}
            <div className="mobile-only" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
              {paginatedRows.map((txn) => {
                const cat = categoryMap.get(txn.categoryId) || {
                  name: 'Other',
                  icon: 'circle-dot',
                  color: '#64748B',
                };
                const isIncome = txn.type === 'income';
                return (
                  <div
                    key={txn.id}
                    style={{
                      padding: 'var(--space-3)',
                      border: '1px solid var(--border-default)',
                      borderRadius: 'var(--radius-md)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 8,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 'var(--text-base)' }}>{txn.title}</div>
                        <div className="tabular-nums" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                          {cat.name} • {formatDate(txn.date, preferences.dateFormat)}
                        </div>
                      </div>
                      <span
                        className="tabular-nums"
                        style={{
                          fontWeight: 700,
                          color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                        }}
                      >
                        {formatCurrency(txn.amount, preferences.currency, { showSign: isIncome })}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <Badge variant="neutral">{getPaymentMethodLabel(txn.paymentMethod)}</Badge>
                        <Badge variant={txn.channel === 'online' ? 'info' : 'neutral'}>
                          {getChannelLabel(txn.channel)}
                        </Badge>
                      </div>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => openEditTransactionModal(txn)}
                          aria-label={`Edit ${txn.title}`}
                        >
                          <Pencil size={14} />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setDeleteTarget(txn)}
                          aria-label={`Delete ${txn.title}`}
                          style={{ color: 'var(--color-error)' }}
                        >
                          <Trash2 size={14} />
                        </Button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            <Pagination
              page={safePage}
              totalPages={totalPages}
              totalItems={filteredTransactions.length}
              pageSize={PAGE_SIZE}
              onPageChange={setPage}
            />
          </>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={confirmDelete}
        title="Delete Transaction"
        message={
          deleteTarget
            ? `Are you sure you want to delete "${deleteTarget.title}" (${formatCurrency(deleteTarget.amount, preferences.currency)})?`
            : ''
        }
        confirmLabel="Delete"
      />
    </div>
  );
}
