-- ============================================================================
-- Migration 008: Phase 6 Budget Periods, Overlap Enforcement, Alerts & Analytics RPCs
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Extends existing public.budgets table cleanly without duplicating tables.
--   - Adds 'quarterly' to chk_budgets_period.
--   - Enforces category type ('expense' / 'both') and non-overlapping periods via trigger.
--   - Adds public.budget_alerts with strict RLS and unique (budget_id, threshold_pct, period_start, period_end).
--   - Adds budget_alerts_enabled toggle to public.notification_preferences.
--   - Adds SECURITY INVOKER SQL RPCs for live spending calculation from public.transactions.
-- ============================================================================

-- 1. Extend public.budgets period check to include 'quarterly'
ALTER TABLE public.budgets
  DROP CONSTRAINT IF EXISTS chk_budgets_period;

ALTER TABLE public.budgets
  ADD CONSTRAINT chk_budgets_period
  CHECK (period IN ('weekly', 'monthly', 'quarterly', 'yearly', 'custom'));

-- 2. Add budget_alerts_enabled flag to public.notification_preferences
ALTER TABLE public.notification_preferences
  ADD COLUMN IF NOT EXISTS budget_alerts_enabled BOOLEAN NOT NULL DEFAULT TRUE;

-- 3. Budget category compatibility & overlapping period validation trigger
CREATE OR REPLACE FUNCTION public.validate_budget_integrity()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
  v_cat RECORD;
  v_conflict_id UUID;
BEGIN
  IF NEW.end_date < NEW.start_date THEN
    RAISE EXCEPTION 'Budget end_date cannot be earlier than start_date.'
      USING ERRCODE = '22023';
  END IF;

  -- Serialize concurrent writes for the same user + scope to prevent race overlaps
  PERFORM pg_advisory_xact_lock(
    hashtext(NEW.user_id::TEXT || ':' || COALESCE(NEW.category_id::TEXT, 'overall'))
  );

  IF NEW.category_id IS NOT NULL THEN
    SELECT id, user_id, type, is_default
    INTO v_cat
    FROM public.categories
    WHERE id = NEW.category_id;

    IF NOT FOUND THEN
      RAISE EXCEPTION 'Category % does not exist.', NEW.category_id
        USING ERRCODE = '23503';
    END IF;

    IF NOT (v_cat.is_default = TRUE OR v_cat.user_id = NEW.user_id) THEN
      RAISE EXCEPTION 'Category % does not belong to user %.', NEW.category_id, NEW.user_id
        USING ERRCODE = '42501';
    END IF;

    IF v_cat.type NOT IN ('expense', 'both') THEN
      RAISE EXCEPTION 'Budget category must be an expense category (found type %).', v_cat.type
        USING ERRCODE = '23514';
    END IF;
  END IF;

  SELECT b.id
  INTO v_conflict_id
  FROM public.budgets b
  WHERE b.user_id = NEW.user_id
    AND b.id <> COALESCE(NEW.id, '00000000-0000-0000-0000-000000000000'::UUID)
    AND (
      (NEW.category_id IS NULL AND b.category_id IS NULL)
      OR
      (NEW.category_id IS NOT NULL AND b.category_id = NEW.category_id)
    )
    AND b.start_date <= NEW.end_date
    AND b.end_date >= NEW.start_date
  LIMIT 1;

  IF FOUND THEN
    RAISE EXCEPTION 'An active budget already exists for this scope and overlapping date range.'
      USING ERRCODE = '23505';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_budgets_validate_integrity ON public.budgets;
CREATE TRIGGER trg_budgets_validate_integrity
  BEFORE INSERT OR UPDATE OF user_id, category_id, start_date, end_date
  ON public.budgets
  FOR EACH ROW EXECUTE FUNCTION public.validate_budget_integrity();

-- 4. Create public.budget_alerts table for deduplicated in-app threshold notifications
CREATE TABLE IF NOT EXISTS public.budget_alerts (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  budget_id         UUID NOT NULL REFERENCES public.budgets(id) ON DELETE CASCADE,
  category_id       UUID REFERENCES public.categories(id) ON DELETE SET NULL,
  threshold_pct     SMALLINT NOT NULL,
  alert_level       TEXT NOT NULL,
  utilization_pct   NUMERIC(7, 2) NOT NULL,
  budget_amount     NUMERIC(14, 2) NOT NULL,
  spent_amount      NUMERIC(14, 2) NOT NULL,
  remaining_amount  NUMERIC(14, 2) NOT NULL,
  title             TEXT NOT NULL,
  message           TEXT NOT NULL,
  period_start      DATE NOT NULL,
  period_end        DATE NOT NULL,
  is_read           BOOLEAN NOT NULL DEFAULT FALSE,
  read_at           TIMESTAMPTZ,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_budget_alerts_threshold CHECK (threshold_pct IN (70, 90, 100)),
  CONSTRAINT chk_budget_alerts_level CHECK (alert_level IN ('warning', 'critical', 'exceeded')),
  CONSTRAINT uq_budget_alerts_unique_threshold UNIQUE (budget_id, threshold_pct, period_start, period_end)
);

CREATE INDEX IF NOT EXISTS idx_budget_alerts_user_created
  ON public.budget_alerts (user_id, is_read, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_budget_alerts_budget_id
  ON public.budget_alerts (budget_id);

DROP TRIGGER IF EXISTS trg_budget_alerts_updated_at ON public.budget_alerts;
CREATE TRIGGER trg_budget_alerts_updated_at
  BEFORE UPDATE ON public.budget_alerts
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Enable RLS & least-privilege grants on public.budget_alerts
ALTER TABLE public.budget_alerts ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.budget_alerts FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.budget_alerts TO authenticated;
GRANT ALL ON TABLE public.budget_alerts TO service_role;

DROP POLICY IF EXISTS budget_alerts_select_own ON public.budget_alerts;
CREATE POLICY budget_alerts_select_own
  ON public.budget_alerts
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS budget_alerts_insert_own ON public.budget_alerts;
CREATE POLICY budget_alerts_insert_own
  ON public.budget_alerts
  FOR INSERT
  TO authenticated
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1 FROM public.budgets b
      WHERE b.id = budget_id AND b.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS budget_alerts_update_own ON public.budget_alerts;
CREATE POLICY budget_alerts_update_own
  ON public.budget_alerts
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS budget_alerts_delete_own ON public.budget_alerts;
CREATE POLICY budget_alerts_delete_own
  ON public.budget_alerts
  FOR DELETE
  TO authenticated
  USING (user_id = auth.uid());

-- 5. SECURITY INVOKER SQL RPC to compute budgets with live expense totals (single source of truth)
CREATE OR REPLACE FUNCTION public.budgets_with_spending(
  p_period TEXT DEFAULT NULL,
  p_category_id UUID DEFAULT NULL,
  p_start_date DATE DEFAULT NULL,
  p_end_date DATE DEFAULT NULL
)
RETURNS TABLE (
  id UUID,
  user_id UUID,
  category_id UUID,
  category_name TEXT,
  category_icon TEXT,
  category_color TEXT,
  amount NUMERIC(14, 2),
  period TEXT,
  start_date DATE,
  end_date DATE,
  spent_amount NUMERIC(14, 2),
  transaction_count BIGINT,
  created_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
  RETURN QUERY
  SELECT
    b.id,
    b.user_id,
    b.category_id,
    c.name AS category_name,
    c.icon AS category_icon,
    c.color AS category_color,
    b.amount,
    b.period,
    b.start_date,
    b.end_date,
    COALESCE(SUM(t.amount), 0.00)::NUMERIC(14, 2) AS spent_amount,
    COUNT(t.id) AS transaction_count,
    b.created_at,
    b.updated_at
  FROM public.budgets b
  LEFT JOIN public.categories c ON c.id = b.category_id
  LEFT JOIN public.transactions t
    ON t.user_id = b.user_id
    AND t.transaction_type = 'expense'
    AND t.transaction_date >= b.start_date
    AND t.transaction_date <= b.end_date
    AND (b.category_id IS NULL OR t.category_id = b.category_id)
  WHERE b.user_id = auth.uid()
    AND (p_period IS NULL OR b.period = p_period)
    AND (p_category_id IS NULL OR b.category_id = p_category_id)
    AND (p_start_date IS NULL OR b.end_date >= p_start_date)
    AND (p_end_date IS NULL OR b.start_date <= p_end_date)
  GROUP BY
    b.id, b.user_id, b.category_id, c.name, c.icon, c.color,
    b.amount, b.period, b.start_date, b.end_date, b.created_at, b.updated_at
  ORDER BY (b.category_id IS NULL) DESC, b.start_date DESC, COALESCE(c.name, 'Overall Budget') ASC;
END;
$$;

REVOKE ALL ON FUNCTION public.budgets_with_spending(TEXT, UUID, DATE, DATE) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.budgets_with_spending(TEXT, UUID, DATE, DATE) TO authenticated, service_role;
