-- ============================================================================
-- Migration 007: Phase 5 Analytics SQL Aggregation Functions & Covering Index
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Uses SECURITY INVOKER so Supabase RLS (auth.uid()) executes on every query.
--   - All monetary sums return NUMERIC(14,2) — never FLOAT/DOUBLE.
--   - Never accepts a caller-supplied user_id parameter; strictly isolates by auth.uid().
-- ============================================================================

-- Covering composite index for fast range-filtered Index-Only Scans
CREATE INDEX IF NOT EXISTS idx_transactions_analytics_covering
  ON public.transactions (user_id, transaction_date, transaction_type)
  INCLUDE (amount, category_id, payment_method, transaction_channel);

-- ----------------------------------------------------------------------------
-- 1. analytics_totals: Period & overall income/expense aggregates
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.analytics_totals(
  p_start_date DATE DEFAULT NULL,
  p_end_date DATE DEFAULT NULL
)
RETURNS TABLE (
  total_income NUMERIC(14, 2),
  total_expenses NUMERIC(14, 2),
  income_count BIGINT,
  expense_count BIGINT,
  total_count BIGINT
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
  IF p_start_date IS NOT NULL AND p_end_date IS NOT NULL AND p_end_date < p_start_date THEN
    RAISE EXCEPTION 'end_date cannot be earlier than start_date'
      USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  SELECT
    COALESCE(SUM(CASE WHEN t.transaction_type = 'income' THEN t.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS total_income,
    COALESCE(SUM(CASE WHEN t.transaction_type = 'expense' THEN t.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS total_expenses,
    COUNT(*) FILTER (WHERE t.transaction_type = 'income') AS income_count,
    COUNT(*) FILTER (WHERE t.transaction_type = 'expense') AS expense_count,
    COUNT(*) AS total_count
  FROM public.transactions t
  WHERE t.user_id = auth.uid()
    AND (p_start_date IS NULL OR t.transaction_date >= p_start_date)
    AND (p_end_date IS NULL OR t.transaction_date <= p_end_date);
END;
$$;

-- ----------------------------------------------------------------------------
-- 2. analytics_time_series: Bucketed income/expense trends (daily/weekly/monthly/yearly)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.analytics_time_series(
  p_start_date DATE DEFAULT NULL,
  p_end_date DATE DEFAULT NULL,
  p_granularity TEXT DEFAULT 'monthly'
)
RETURNS TABLE (
  bucket_start DATE,
  income NUMERIC(14, 2),
  expenses NUMERIC(14, 2),
  transaction_count BIGINT
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_gran TEXT := COALESCE(LOWER(TRIM(p_granularity)), 'monthly');
BEGIN
  IF p_start_date IS NOT NULL AND p_end_date IS NOT NULL AND p_end_date < p_start_date THEN
    RAISE EXCEPTION 'end_date cannot be earlier than start_date'
      USING ERRCODE = '22023';
  END IF;

  IF v_gran NOT IN ('daily', 'weekly', 'monthly', 'yearly') THEN
    RAISE EXCEPTION 'Invalid granularity: %', v_gran
      USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  WITH bucketed AS (
    SELECT
      CASE v_gran
        WHEN 'daily' THEN t.transaction_date
        WHEN 'weekly' THEN DATE_TRUNC('week', t.transaction_date::TIMESTAMP)::DATE
        WHEN 'yearly' THEN DATE_TRUNC('year', t.transaction_date::TIMESTAMP)::DATE
        ELSE DATE_TRUNC('month', t.transaction_date::TIMESTAMP)::DATE
      END AS bucket_date,
      t.transaction_type,
      t.amount
    FROM public.transactions t
    WHERE t.user_id = auth.uid()
      AND (p_start_date IS NULL OR t.transaction_date >= p_start_date)
      AND (p_end_date IS NULL OR t.transaction_date <= p_end_date)
  )
  SELECT
    b.bucket_date AS bucket_start,
    COALESCE(SUM(CASE WHEN b.transaction_type = 'income' THEN b.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS income,
    COALESCE(SUM(CASE WHEN b.transaction_type = 'expense' THEN b.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS expenses,
    COUNT(*) AS transaction_count
  FROM bucketed b
  GROUP BY b.bucket_date
  ORDER BY b.bucket_date ASC;
END;
$$;

-- ----------------------------------------------------------------------------
-- 3. analytics_category_breakdown: Expense or income grouped by category
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.analytics_category_breakdown(
  p_start_date DATE DEFAULT NULL,
  p_end_date DATE DEFAULT NULL,
  p_type TEXT DEFAULT 'expense'
)
RETURNS TABLE (
  category_id UUID,
  name TEXT,
  icon TEXT,
  color TEXT,
  type TEXT,
  total_amount NUMERIC(14, 2),
  transaction_count BIGINT
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_type TEXT := COALESCE(LOWER(TRIM(p_type)), 'expense');
BEGIN
  IF p_start_date IS NOT NULL AND p_end_date IS NOT NULL AND p_end_date < p_start_date THEN
    RAISE EXCEPTION 'end_date cannot be earlier than start_date'
      USING ERRCODE = '22023';
  END IF;

  IF v_type NOT IN ('income', 'expense') THEN
    RAISE EXCEPTION 'Invalid transaction type: %', v_type
      USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  SELECT
    t.category_id,
    COALESCE(c.name, 'Other') AS name,
    COALESCE(c.icon, 'circle-dot') AS icon,
    COALESCE(c.color, '#64748B') AS color,
    COALESCE(c.type, v_type) AS type,
    COALESCE(SUM(t.amount), 0.00)::NUMERIC(14, 2) AS total_amount,
    COUNT(*) AS transaction_count
  FROM public.transactions t
  LEFT JOIN public.categories c ON c.id = t.category_id
  WHERE t.user_id = auth.uid()
    AND t.transaction_type = v_type
    AND (p_start_date IS NULL OR t.transaction_date >= p_start_date)
    AND (p_end_date IS NULL OR t.transaction_date <= p_end_date)
  GROUP BY t.category_id, c.name, c.icon, c.color, c.type
  ORDER BY SUM(t.amount) DESC, COALESCE(c.name, 'Other') ASC;
END;
$$;

-- ----------------------------------------------------------------------------
-- 4. analytics_payment_method_breakdown: Aggregates across all payment methods
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.analytics_payment_method_breakdown(
  p_start_date DATE DEFAULT NULL,
  p_end_date DATE DEFAULT NULL
)
RETURNS TABLE (
  payment_method TEXT,
  income NUMERIC(14, 2),
  expenses NUMERIC(14, 2),
  total_volume NUMERIC(14, 2),
  income_count BIGINT,
  expense_count BIGINT,
  transaction_count BIGINT
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
  IF p_start_date IS NOT NULL AND p_end_date IS NOT NULL AND p_end_date < p_start_date THEN
    RAISE EXCEPTION 'end_date cannot be earlier than start_date'
      USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  SELECT
    t.payment_method,
    COALESCE(SUM(CASE WHEN t.transaction_type = 'income' THEN t.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS income,
    COALESCE(SUM(CASE WHEN t.transaction_type = 'expense' THEN t.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS expenses,
    COALESCE(SUM(t.amount), 0.00)::NUMERIC(14, 2) AS total_volume,
    COUNT(*) FILTER (WHERE t.transaction_type = 'income') AS income_count,
    COUNT(*) FILTER (WHERE t.transaction_type = 'expense') AS expense_count,
    COUNT(*) AS transaction_count
  FROM public.transactions t
  WHERE t.user_id = auth.uid()
    AND (p_start_date IS NULL OR t.transaction_date >= p_start_date)
    AND (p_end_date IS NULL OR t.transaction_date <= p_end_date)
  GROUP BY t.payment_method
  ORDER BY SUM(t.amount) DESC, t.payment_method ASC;
END;
$$;

-- ----------------------------------------------------------------------------
-- 5. analytics_channel_breakdown: Online vs Offline transaction_channel aggregates
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.analytics_channel_breakdown(
  p_start_date DATE DEFAULT NULL,
  p_end_date DATE DEFAULT NULL
)
RETURNS TABLE (
  transaction_channel TEXT,
  income NUMERIC(14, 2),
  expenses NUMERIC(14, 2),
  total_volume NUMERIC(14, 2),
  income_count BIGINT,
  expense_count BIGINT,
  transaction_count BIGINT
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
  IF p_start_date IS NOT NULL AND p_end_date IS NOT NULL AND p_end_date < p_start_date THEN
    RAISE EXCEPTION 'end_date cannot be earlier than start_date'
      USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  SELECT
    t.transaction_channel,
    COALESCE(SUM(CASE WHEN t.transaction_type = 'income' THEN t.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS income,
    COALESCE(SUM(CASE WHEN t.transaction_type = 'expense' THEN t.amount ELSE 0 END), 0.00)::NUMERIC(14, 2) AS expenses,
    COALESCE(SUM(t.amount), 0.00)::NUMERIC(14, 2) AS total_volume,
    COUNT(*) FILTER (WHERE t.transaction_type = 'income') AS income_count,
    COUNT(*) FILTER (WHERE t.transaction_type = 'expense') AS expense_count,
    COUNT(*) AS transaction_count
  FROM public.transactions t
  WHERE t.user_id = auth.uid()
    AND (p_start_date IS NULL OR t.transaction_date >= p_start_date)
    AND (p_end_date IS NULL OR t.transaction_date <= p_end_date)
  GROUP BY t.transaction_channel
  ORDER BY t.transaction_channel ASC;
END;
$$;

-- Grant execution strictly to authenticated users and service_role (block PUBLIC/anon)
REVOKE ALL ON FUNCTION public.analytics_totals(DATE, DATE) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.analytics_totals(DATE, DATE) TO authenticated, service_role;

REVOKE ALL ON FUNCTION public.analytics_time_series(DATE, DATE, TEXT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.analytics_time_series(DATE, DATE, TEXT) TO authenticated, service_role;

REVOKE ALL ON FUNCTION public.analytics_category_breakdown(DATE, DATE, TEXT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.analytics_category_breakdown(DATE, DATE, TEXT) TO authenticated, service_role;

REVOKE ALL ON FUNCTION public.analytics_payment_method_breakdown(DATE, DATE) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.analytics_payment_method_breakdown(DATE, DATE) TO authenticated, service_role;

REVOKE ALL ON FUNCTION public.analytics_channel_breakdown(DATE, DATE) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.analytics_channel_breakdown(DATE, DATE) TO authenticated, service_role;
