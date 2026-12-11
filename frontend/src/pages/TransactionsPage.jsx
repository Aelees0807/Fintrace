import React, { useCallback, useEffect, useMemo, useState } from 'react';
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
import { transactionService } from '../services/transactionService';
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

const PAGE_SIZE = 10;

const SORT_MAP = {
  date_desc: { sort_by: 'transaction_date', sort_order: 'desc' },
  date_asc: { sort_by: 'transaction_date', sort_order: 'asc' },
  amount_desc: { sort_by: 'amount', sort_order: 'desc' },
  amount_asc: { sort_by: 'amount', sort_order: 'asc' },
};

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    categories,
    categoryMap,
    dataVersion,
    preferences,
    openAddTransactionModal,
    openEditTransactionModal,
    deleteTransaction,
  } = useFinance();
  const { addToast } = useToast();

  const [search, setSearch] = useState(() => searchParams.get('q') || '');
  const [debouncedSearch, setDebouncedSearch] = useState(() => searchParams.get('q') || '');
  const [typeFilter, setTypeFilter] = useState(
    () => searchParams.get('transaction_type') || searchParams.get('type') || ''
  );
  const [categoryFilter, setCategoryFilter] = useState(() => searchParams.get('category_id') || '');
  const [methodFilter, setMethodFilter] = useState(() => searchParams.get('payment_method') || '');
  const [channelFilter, setChannelFilter] = useState(
    () => searchParams.get('transaction_channel') || searchParams.get('channel') || ''
  );
  const [startDate, setStartDate] = useState(() => searchParams.get('start_date') || '');
  const [endDate, setEndDate] = useState(() => searchParams.get('end_date') || '');
  const [sortBy, setSortBy] = useState('date_desc');
  const [page, setPage] = useState(1);

  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState({ page: 1, per_page: PAGE_SIZE, total: 0, total_pages: 1 });
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const q = searchParams.get('q');
    const cat = searchParams.get('category_id');
    const tType = searchParams.get('transaction_type') || searchParams.get('type');
    const pm = searchParams.get('payment_method');
    const ch = searchParams.get('transaction_channel') || searchParams.get('channel');
    const sDate = searchParams.get('start_date');
    const eDate = searchParams.get('end_date');

    if (q !== null && q !== search) {
      setSearch(q);
      setDebouncedSearch(q);
      setPage(1);
    }
    if (cat !== null && cat !== categoryFilter) {
      setCategoryFilter(cat);
      setPage(1);
    }
    if (tType !== null && tType !== typeFilter) {
      setTypeFilter(tType);
      setPage(1);
    }
    if (pm !== null && pm !== methodFilter) {
      setMethodFilter(pm);
      setPage(1);
    }
    if (ch !== null && ch !== channelFilter) {
      setChannelFilter(ch);
      setPage(1);
    }
    if (sDate !== null && sDate !== startDate) {
      setStartDate(sDate);
      setPage(1);
    }
    if (eDate !== null && eDate !== endDate) {
      setEndDate(eDate);
      setPage(1);
    }
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const fetchTransactions = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg('');
    const sortCfg = SORT_MAP[sortBy] || SORT_MAP.date_desc;

    try {
      const res = await transactionService.list({
        page,
        per_page: PAGE_SIZE,
        q: debouncedSearch,
        transaction_type: typeFilter,
        category_id: categoryFilter,
        payment_method: methodFilter,
        transaction_channel: channelFilter,
        start_date: startDate,
        end_date: endDate,
        sort_by: sortCfg.sort_by,
        sort_order: sortCfg.sort_order,
      });
      setRows(res.items);
      setMeta(res.meta);
    } catch (err) {
      setErrorMsg(err.message || 'Unable to load transactions.');
    } finally {
      setIsLoading(false);
    }
  }, [
    page,
    debouncedSearch,
    typeFilter,
    categoryFilter,
    methodFilter,
    channelFilter,
    startDate,
    endDate,
    sortBy,
  ]);

  useEffect(() => {
    fetchTransactions();
  }, [fetchTransactions, dataVersion]);

  const pageTotals = useMemo(() => {
    let income = 0;
    let expense = 0;
    rows.forEach((t) => {
      const amt = Number(t.amount) || 0;
      if (t.type === 'income') income += amt;
      else expense += amt;
    });
    return { income, expense };
  }, [rows]);

  const hasActiveFilters = Boolean(
    search || typeFilter || categoryFilter || methodFilter || channelFilter || startDate || endDate
  );

  const resetFilters = () => {
    setSearch('');
    setDebouncedSearch('');
    setTypeFilter('');
    setCategoryFilter('');
    setMethodFilter('');
    setChannelFilter('');
    setStartDate('');
    setEndDate('');
    setSortBy('date_desc');
    setPage(1);
    if (Array.from(searchParams.keys()).length > 0) {
      setSearchParams({});
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteTransaction(deleteTarget.id);
      addToast({
        type: 'success',
        title: 'Transaction deleted',
        message: `"${deleteTarget.title}" was removed.`,
      });
      setDeleteTarget(null);
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Delete failed',
        message: err.message || 'Could not delete transaction.',
      });
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <PageHeader
        title="Transactions"
        description="Search, filter, sort, and manage your income and expense records."
        actions={
          <>
            <Button variant="secondary" onClick={fetchTransactions} aria-label="Refresh transactions">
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
            <div>
              <label className="ft-label" style={{ display: 'block', marginBottom: 6 }}>
                Search
              </label>
              <SearchBar
                value={search}
                onChange={(val) => {
                  setSearch(val);
                  setPage(1);
                }}
                onSubmit={(val) => {
                  setDebouncedSearch(val);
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
                  onChange={(e) => {
                    setSortBy(e.target.value);
                    setPage(1);
                  }}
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
                  Page In: {formatCurrency(pageTotals.income, preferences.currency)}
                </span>
                <span className="tabular-nums" style={{ color: 'var(--color-error)', fontWeight: 600 }}>
                  Page Out: {formatCurrency(pageTotals.expense, preferences.currency)}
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

      {/* Transactions Table / Cards */}
      <Card>
        {errorMsg ? (
          <EmptyState
            icon={AlertCircle}
            title="Unable to load transactions"
            description={errorMsg}
            action={
              <Button variant="primary" size="sm" onClick={fetchTransactions}>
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
        ) : rows.length === 0 ? (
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
                  {rows.map((txn) => {
                    const cat = txn.category || categoryMap.get(txn.categoryId) || {
                      name: 'Other',
                      icon: 'circle-dot',
                      color: '#64748B',
                    };
                    const isIncome = txn.type === 'income';
                    return (
                      <tr key={txn.id}>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                            <span style={{ fontWeight: 500, color: 'var(--text-primary)' }}>{txn.title}</span>
                            {txn.recurringTransactionId && <Badge variant="primary">Recurring</Badge>}
                          </div>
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
              {rows.map((txn) => {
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
              page={meta.page}
              totalPages={meta.total_pages}
              totalItems={meta.total}
              pageSize={meta.per_page}
              onPageChange={setPage}
            />
          </>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => !deleting && setDeleteTarget(null)}
        onConfirm={confirmDelete}
        title="Delete Transaction"
        message={
          deleteTarget
            ? `Are you sure you want to permanently delete "${deleteTarget.title}" (${formatCurrency(deleteTarget.amount, preferences.currency)})?`
            : ''
        }
        confirmLabel={deleting ? 'Deleting...' : 'Delete'}
      />
    </div>
  );
}
