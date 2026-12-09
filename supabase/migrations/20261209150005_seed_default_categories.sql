-- ============================================================================
-- Migration 005: Seed Predefined Global Default Categories
-- Project: Fintrace
-- Notes:
--   - Idempotent seed matching Phase 0/1 default categories.
--   - user_id IS NULL and is_default = TRUE.
--   - Uses ON CONFLICT DO NOTHING on uq_categories_default_name_type.
-- ============================================================================

INSERT INTO public.categories (user_id, name, icon, color, type, is_default)
VALUES
  (NULL, 'Food',           'utensils',       '#EA580C', 'expense', TRUE),
  (NULL, 'Shopping',       'shopping-bag',   '#DB2777', 'expense', TRUE),
  (NULL, 'Transportation', 'car',            '#2563EB', 'expense', TRUE),
  (NULL, 'Healthcare',     'heart-pulse',    '#DC2626', 'expense', TRUE),
  (NULL, 'Education',      'graduation-cap', '#7C3AED', 'expense', TRUE),
  (NULL, 'Entertainment',  'film',           '#9333EA', 'expense', TRUE),
  (NULL, 'Bills',          'receipt',        '#D97706', 'expense', TRUE),
  (NULL, 'Rent',           'home',           '#0D9488', 'expense', TRUE),
  (NULL, 'Travel',         'plane',          '#0284C7', 'expense', TRUE),
  (NULL, 'Salary',         'briefcase',      '#16A34A', 'income',  TRUE),
  (NULL, 'Freelancing',    'laptop',         '#059669', 'income',  TRUE),
  (NULL, 'Investments',    'trending-up',    '#0F766E', 'both',    TRUE),
  (NULL, 'Other',          'circle-dot',     '#64748B', 'both',    TRUE)
ON CONFLICT DO NOTHING;
