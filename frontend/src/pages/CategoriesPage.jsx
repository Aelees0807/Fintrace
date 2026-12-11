import React, { useMemo, useState } from 'react';
import { Plus, Pencil, Trash2, Lock, Tags, AlertCircle, AlertTriangle } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import { formatCurrency } from '../utils/formatters';
import { CategoryIcon } from '../utils/categoryIcons';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Modal,
  PageHeader,
  Select,
  Skeleton,
} from '../components/common';
import { CategoryFormModal } from '../components/categories/CategoryFormModal';

export function CategoriesPage() {
  const {
    categories,
    categoriesLoading,
    categoriesError,
    refreshCategories,
    preferences,
    deleteCategory,
  } = useFinance();
  const { addToast } = useToast();

  const [typeTab, setTypeTab] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCategory, setEditingCategory] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [reassignTo, setReassignTo] = useState('');
  const [deleting, setDeleting] = useState(false);

  const filteredCategories = useMemo(() => {
    if (typeTab === 'all') return categories;
    return categories.filter((c) => c.type === typeTab || c.type === 'both');
  }, [categories, typeTab]);

  const customCategories = filteredCategories.filter((c) => !c.isDefault);
  const defaultCategories = filteredCategories.filter((c) => c.isDefault);

  const compatibleReassignTargets = useMemo(() => {
    if (!deleteTarget) return [];
    return categories.filter(
      (c) =>
        c.id !== deleteTarget.id &&
        (c.type === 'both' || deleteTarget.type === c.type || (deleteTarget.type === 'both' && c.type === 'both'))
    );
  }, [categories, deleteTarget]);

  const openDeleteFlow = (cat) => {
    setDeleteTarget(cat);
    const firstCompatible = categories.find(
      (c) =>
        c.id !== cat.id &&
        (c.type === 'both' || cat.type === c.type || (cat.type === 'both' && c.type === 'both'))
    );
    setReassignTo(firstCompatible?.id || '');
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    const needsReassign = deleteTarget.transactionCount > 0;
    if (needsReassign && !reassignTo) {
      addToast({
        type: 'error',
        title: 'Select a target category',
        message: 'Choose a compatible category to move existing transactions to.',
      });
      return;
    }

    setDeleting(true);
    try {
      await deleteCategory(deleteTarget.id, needsReassign ? reassignTo : null);
      addToast({
        type: 'success',
        title: 'Category deleted',
        message: needsReassign
          ? `Moved ${deleteTarget.transactionCount} transaction(s) and deleted "${deleteTarget.name}".`
          : `"${deleteTarget.name}" was removed.`,
      });
      setDeleteTarget(null);
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Cannot delete category',
        message: err.message || 'Failed to delete category.',
      });
    } finally {
      setDeleting(false);
    }
  };

  const renderCategoryCard = (cat) => {
    const typeVariant = cat.type === 'income' ? 'success' : cat.type === 'expense' ? 'error' : 'primary';

    return (
      <div
        key={cat.id}
        className="ft-card"
        style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
      >
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
            <span
              style={{
                width: 40,
                height: 40,
                borderRadius: 'var(--radius-md)',
                backgroundColor: `${cat.color}18`,
                color: cat.color,
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <CategoryIcon name={cat.icon} size={19} />
            </span>
            <div>
              <div style={{ fontWeight: 600, fontSize: 'var(--text-md)', color: 'var(--text-primary)' }}>
                {cat.name}
              </div>
              <div style={{ display: 'flex', gap: 6, marginTop: 4 }}>
                <Badge variant={typeVariant}>
                  {cat.type === 'both' ? 'Income & Expense' : cat.type === 'income' ? 'Income' : 'Expense'}
                </Badge>
                {cat.isDefault && (
                  <Badge variant="neutral">
                    <Lock size={10} /> Default
                  </Badge>
                )}
              </div>
            </div>
          </div>

          {!cat.isDefault && (
            <div style={{ display: 'flex', gap: 2 }}>
              <Button
                variant="ghost"
                iconOnly
                onClick={() => {
                  setEditingCategory(cat);
                  setModalOpen(true);
                }}
                aria-label={`Edit ${cat.name}`}
              >
                <Pencil size={15} />
              </Button>
              <Button
                variant="ghost"
                iconOnly
                onClick={() => openDeleteFlow(cat)}
                aria-label={`Delete ${cat.name}`}
                style={{ color: 'var(--color-error)' }}
              >
                <Trash2 size={15} />
              </Button>
            </div>
          )}
        </div>

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'baseline',
            paddingTop: 'var(--space-3)',
            borderTop: '1px solid var(--border-default)',
          }}
        >
          <span className="tabular-nums" style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
            {cat.transactionCount} {cat.transactionCount === 1 ? 'transaction' : 'transactions'}
          </span>
          <span className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-md)', color: 'var(--text-primary)' }}>
            {formatCurrency(cat.totalAmount, preferences.currency)}
          </span>
        </div>
      </div>
    );
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Categories"
        description="Global default categories and custom personal categories backed by PostgreSQL."
        actions={
          <>
            <div className="ft-segmented" role="group" aria-label="Filter categories by type">
              {[
                { value: 'all', label: 'All' },
                { value: 'expense', label: 'Expenses' },
                { value: 'income', label: 'Income' },
              ].map((t) => (
                <button
                  key={t.value}
                  type="button"
                  className={`ft-segmented-btn ${typeTab === t.value ? 'active' : ''}`}
                  onClick={() => setTypeTab(t.value)}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <Button
              variant="primary"
              onClick={() => {
                setEditingCategory(null);
                setModalOpen(true);
              }}
            >
              <Plus size={16} />
              Add Category
            </Button>
          </>
        }
      />

      {categoriesError ? (
        <Card>
          <EmptyState
            icon={AlertCircle}
            title="Unable to load categories"
            description={categoriesError}
            action={
              <Button variant="primary" size="sm" onClick={refreshCategories}>
                Retry
              </Button>
            }
          />
        </Card>
      ) : categoriesLoading && categories.length === 0 ? (
        <div className="grid-categories">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="ft-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <Skeleton width="60%" height={20} />
              <Skeleton width="40%" height={16} />
            </div>
          ))}
        </div>
      ) : (
        <>
          <section style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <h2 style={{ fontSize: 'var(--text-lg)', fontWeight: 600 }}>Custom Categories</h2>
              <span style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)' }}>
                {customCategories.length} custom
              </span>
            </div>
            {customCategories.length === 0 ? (
              <Card>
                <EmptyState
                  icon={Tags}
                  title="No custom categories yet"
                  description="Create a custom category to organize niche expenses or income streams."
                  action={
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setEditingCategory(null);
                        setModalOpen(true);
                      }}
                    >
                      Create Category
                    </Button>
                  }
                />
              </Card>
            ) : (
              <div className="grid-categories">{customCategories.map(renderCategoryCard)}</div>
            )}
          </section>

          <section style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <h2 style={{ fontSize: 'var(--text-lg)', fontWeight: 600 }}>Default System Categories</h2>
              <span style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)' }}>
                {defaultCategories.length} defaults (read-only)
              </span>
            </div>
            <div className="grid-categories">{defaultCategories.map(renderCategoryCard)}</div>
          </section>
        </>
      )}

      <CategoryFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        editingCategory={editingCategory}
      />

      {deleteTarget && deleteTarget.transactionCount === 0 && (
        <ConfirmDialog
          open
          onClose={() => !deleting && setDeleteTarget(null)}
          onConfirm={handleConfirmDelete}
          title="Delete Custom Category"
          message={`Delete "${deleteTarget.name}"? This category has no linked transactions.`}
          confirmLabel={deleting ? 'Deleting...' : 'Delete Category'}
        />
      )}

      {deleteTarget && deleteTarget.transactionCount > 0 && (
        <Modal
          open
          onClose={() => !deleting && setDeleteTarget(null)}
          title="Reassign Transactions Before Deleting"
          size="sm"
          footer={
            <>
              <Button variant="secondary" onClick={() => setDeleteTarget(null)} disabled={deleting}>
                Cancel
              </Button>
              <Button variant="danger" onClick={handleConfirmDelete} disabled={deleting || !reassignTo}>
                {deleting ? 'Reassigning & Deleting...' : 'Reassign & Delete'}
              </Button>
            </>
          }
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
            <div
              style={{
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--color-warning-bg)',
                border: '1px solid var(--color-warning-border)',
                display: 'flex',
                gap: 10,
                alignItems: 'flex-start',
              }}
            >
              <AlertTriangle size={18} style={{ color: 'var(--color-warning)', flexShrink: 0, marginTop: 2 }} />
              <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
                <strong>"{deleteTarget.name}"</strong> is currently used by{' '}
                <strong>{deleteTarget.transactionCount}</strong> transaction(s). Your transaction history will be preserved by moving those records to another category.
              </div>
            </div>

            <Select
              label="Move Transactions To"
              required
              value={reassignTo}
              onChange={(e) => setReassignTo(e.target.value)}
              options={compatibleReassignTargets.map((c) => ({ value: c.id, label: c.name }))}
              placeholder="Select target category"
            />
          </div>
        </Modal>
      )}
    </div>
  );
}
