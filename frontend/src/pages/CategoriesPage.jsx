import React, { useMemo, useState } from 'react';
import { Plus, Pencil, Trash2, Lock, Tags } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import { formatCurrency } from '../utils/formatters';
import { CategoryIcon } from '../utils/categoryIcons';
import { Badge, Button, Card, ConfirmDialog, EmptyState, PageHeader } from '../components/common';
import { CategoryFormModal } from '../components/categories/CategoryFormModal';

export function CategoriesPage() {
  const { categories, transactions, preferences, deleteCategory } = useFinance();
  const { addToast } = useToast();

  const [typeTab, setTypeTab] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCategory, setEditingCategory] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const statsMap = useMemo(() => {
    const map = new Map();
    transactions.forEach((t) => {
      if (!map.has(t.categoryId)) {
        map.set(t.categoryId, { count: 0, total: 0 });
      }
      const entry = map.get(t.categoryId);
      entry.count += 1;
      entry.total += Number(t.amount) || 0;
    });
    return map;
  }, [transactions]);

  const filteredCategories = useMemo(() => {
    if (typeTab === 'all') return categories;
    return categories.filter((c) => c.type === typeTab || c.type === 'both');
  }, [categories, typeTab]);

  const customCategories = filteredCategories.filter((c) => !c.isSystem);
  const systemCategories = filteredCategories.filter((c) => c.isSystem);

  const handleConfirmDelete = () => {
    if (!deleteTarget) return;
    const result = deleteCategory(deleteTarget.id);
    if (!result.ok) {
      addToast({
        type: 'error',
        title: 'Cannot delete category',
        message: result.reason,
      });
    } else {
      addToast({
        type: 'success',
        title: 'Category deleted',
        message: `"${deleteTarget.name}" was removed.`,
      });
    }
    setDeleteTarget(null);
  };

  const renderCategoryCard = (cat) => {
    const stat = statsMap.get(cat.id) || { count: 0, total: 0 };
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
                {cat.isSystem && (
                  <Badge variant="neutral">
                    <Lock size={10} /> Default
                  </Badge>
                )}
              </div>
            </div>
          </div>

          {!cat.isSystem && (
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
                onClick={() => setDeleteTarget(cat)}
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
            {stat.count} {stat.count === 1 ? 'transaction' : 'transactions'}
          </span>
          <span className="tabular-nums" style={{ fontWeight: 700, fontSize: 'var(--text-md)', color: 'var(--text-primary)' }}>
            {formatCurrency(stat.total, preferences.currency)}
          </span>
        </div>
      </div>
    );
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Categories"
        description="Default system categories and custom personal categories with live transaction totals."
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

      {/* Custom Categories */}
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
              title="No custom categories in this filter"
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

      {/* Default Categories */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <h2 style={{ fontSize: 'var(--text-lg)', fontWeight: 600 }}>Default System Categories</h2>
          <span style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)' }}>
            {systemCategories.length} defaults (read-only)
          </span>
        </div>
        <div className="grid-categories">{systemCategories.map(renderCategoryCard)}</div>
      </section>

      <CategoryFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        editingCategory={editingCategory}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
        title="Delete Custom Category"
        message={
          deleteTarget
            ? `Delete "${deleteTarget.name}"? Categories with existing transactions cannot be removed.`
            : ''
        }
        confirmLabel="Delete Category"
      />
    </div>
  );
}
