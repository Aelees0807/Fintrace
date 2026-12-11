import React, { useEffect, useState } from 'react';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import {
  CATEGORY_COLOR_PALETTE,
  CATEGORY_ICON_OPTIONS,
  CATEGORY_TYPES,
} from '../../utils/constants';
import { CategoryIcon } from '../../utils/categoryIcons';
import { Button, Input, Modal, Select } from '../common';

export function CategoryFormModal({ open, onClose, editingCategory }) {
  const { categories, addCategory, updateCategory } = useFinance();
  const { addToast } = useToast();

  const [name, setName] = useState('');
  const [type, setType] = useState('expense');
  const [icon, setIcon] = useState('coffee');
  const [color, setColor] = useState(CATEGORY_COLOR_PALETTE[0]);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    if (editingCategory) {
      setName(editingCategory.name);
      setType(editingCategory.type);
      setIcon(editingCategory.icon);
      setColor(editingCategory.color);
    } else {
      setName('');
      setType('expense');
      setIcon('coffee');
      setColor(CATEGORY_COLOR_PALETTE[0]);
    }
    setError('');
    setSubmitting(false);
  }, [open, editingCategory]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setError('Category name is required.');
      return;
    }

    const duplicate = categories.some(
      (c) =>
        c.id !== editingCategory?.id &&
        c.name.toLowerCase() === trimmed.toLowerCase() &&
        (c.type === type || c.type === 'both' || type === 'both')
    );

    if (duplicate) {
      setError('A category with this name already exists for this transaction type.');
      return;
    }

    setSubmitting(true);
    try {
      if (editingCategory) {
        await updateCategory(editingCategory.id, { name: trimmed, type, icon, color });
        addToast({
          type: 'success',
          title: 'Category updated',
          message: `"${trimmed}" has been updated.`,
        });
      } else {
        await addCategory({ name: trimmed, type, icon, color });
        addToast({
          type: 'success',
          title: 'Category created',
          message: `"${trimmed}" added to your categories.`,
        });
      }
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to save category.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editingCategory ? 'Edit Custom Category' : 'Add Custom Category'}
      subtitle="Organize income and expenses with clear labels and icons."
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="category-form" variant="primary" disabled={submitting}>
            {submitting ? 'Saving...' : editingCategory ? 'Save Changes' : 'Create Category'}
          </Button>
        </>
      }
    >
      <form
        id="category-form"
        onSubmit={handleSubmit}
        style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
        noValidate
      >
        <Input
          label="Category Name"
          required
          placeholder="e.g., Subscriptions"
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setError('');
          }}
          error={error}
        />

        <Select
          label="Transaction Type"
          required
          value={type}
          onChange={(e) => setType(e.target.value)}
          options={CATEGORY_TYPES}
        />

        <div className="ft-field">
          <span className="ft-label">Icon</span>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(8, 1fr)', gap: 6 }}>
            {CATEGORY_ICON_OPTIONS.map((iconName) => {
              const selected = icon === iconName;
              return (
                <button
                  key={iconName}
                  type="button"
                  onClick={() => setIcon(iconName)}
                  aria-label={`Select ${iconName} icon`}
                  style={{
                    height: 36,
                    borderRadius: 'var(--radius-md)',
                    border: selected ? `2px solid ${color}` : '1px solid var(--border-default)',
                    backgroundColor: selected ? `${color}18` : 'var(--bg-surface)',
                    color: selected ? color : 'var(--text-secondary)',
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'pointer',
                  }}
                >
                  <CategoryIcon name={iconName} size={16} />
                </button>
              );
            })}
          </div>
        </div>

        <div className="ft-field">
          <span className="ft-label">Accent Color</span>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {CATEGORY_COLOR_PALETTE.map((hex) => (
              <button
                key={hex}
                type="button"
                onClick={() => setColor(hex)}
                aria-label={`Select color ${hex}`}
                style={{
                  width: 26,
                  height: 26,
                  borderRadius: 'var(--radius-full)',
                  backgroundColor: hex,
                  border: color === hex ? '3px solid var(--text-primary)' : '2px solid transparent',
                  cursor: 'pointer',
                }}
              />
            ))}
          </div>
        </div>
      </form>
    </Modal>
  );
}
