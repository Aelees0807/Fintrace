-- ============================================================================
-- Migration 006: Seed Additional Default Income Categories (Business & Gifts)
-- Project: Fintrace (Phase 4 Alignment)
-- Notes:
--   - Matches Phase 4 default income categories list alongside Salary,
--     Freelancing, Investments, and Other.
--   - Idempotent via ON CONFLICT DO NOTHING.
-- ============================================================================

INSERT INTO public.categories (user_id, name, icon, color, type, is_default)
VALUES
  (NULL, 'Business', 'building-2', '#0284C7', 'income', TRUE),
  (NULL, 'Gifts',    'gift',       '#DB2777', 'income', TRUE)
ON CONFLICT DO NOTHING;
