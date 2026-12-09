-- ============================================================================
-- Migration 004: Row Level Security (RLS) & Privilege Hardening
-- Project: Fintrace
-- Notes:
--   - RLS is mandatory on every user-data table.
--   - All ownership checks rely strictly on auth.uid().
--   - OTP records cannot be directly read or written by frontend roles.
--   - All policies are acyclic (no recursive RLS lookups).
-- ============================================================================

-- Enable RLS on all application tables
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.budgets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.otp_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.report_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.report_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_preferences ENABLE ROW LEVEL SECURITY;

-- Ensure clean least-privilege grants: revoke defaults, block anon, grant minimal verbs to authenticated
GRANT USAGE ON SCHEMA public TO authenticated, service_role;

REVOKE ALL ON public.profiles FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.categories FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.transactions FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.budgets FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.otp_verifications FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.report_preferences FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.report_logs FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.notification_preferences FROM PUBLIC, anon, authenticated;

GRANT SELECT, UPDATE ON public.profiles TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.categories TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.transactions TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.budgets TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.report_preferences TO authenticated;
GRANT SELECT ON public.report_logs TO authenticated;
GRANT SELECT, INSERT, UPDATE ON public.notification_preferences TO authenticated;

GRANT ALL ON TABLE
  public.profiles,
  public.categories,
  public.transactions,
  public.budgets,
  public.otp_verifications,
  public.report_preferences,
  public.report_logs,
  public.notification_preferences
TO service_role;

-- Lock down privileged OTP functions so frontend roles cannot invoke them directly
REVOKE ALL ON FUNCTION public.consume_otp_verification(UUID, TEXT, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.consume_otp_verification(UUID, TEXT, TEXT) TO service_role;

REVOKE ALL ON FUNCTION public.handle_new_user() FROM PUBLIC, anon, authenticated;

-- ----------------------------------------------------------------------------
-- 1. profiles Policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS profiles_select_own ON public.profiles;
CREATE POLICY profiles_select_own
  ON public.profiles
  FOR SELECT
  TO authenticated
  USING (id = auth.uid());

DROP POLICY IF EXISTS profiles_update_own ON public.profiles;
CREATE POLICY profiles_update_own
  ON public.profiles
  FOR UPDATE
  TO authenticated
  USING (id = auth.uid())
  WITH CHECK (id = auth.uid());

-- ----------------------------------------------------------------------------
-- 2. categories Policies
--    Users read global defaults + own custom categories.
--    Users create/update/delete ONLY their own non-default categories.
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS categories_select_default_or_own ON public.categories;
CREATE POLICY categories_select_default_or_own
  ON public.categories
  FOR SELECT
  TO authenticated
  USING (is_default = TRUE OR user_id = auth.uid());

DROP POLICY IF EXISTS categories_insert_own ON public.categories;
CREATE POLICY categories_insert_own
  ON public.categories
  FOR INSERT
  TO authenticated
  WITH CHECK (is_default = FALSE AND user_id = auth.uid());

DROP POLICY IF EXISTS categories_update_own ON public.categories;
CREATE POLICY categories_update_own
  ON public.categories
  FOR UPDATE
  TO authenticated
  USING (is_default = FALSE AND user_id = auth.uid())
  WITH CHECK (is_default = FALSE AND user_id = auth.uid());

DROP POLICY IF EXISTS categories_delete_own ON public.categories;
CREATE POLICY categories_delete_own
  ON public.categories
  FOR DELETE
  TO authenticated
  USING (is_default = FALSE AND user_id = auth.uid());

-- ----------------------------------------------------------------------------
-- 3. transactions Policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS transactions_select_own ON public.transactions;
CREATE POLICY transactions_select_own
  ON public.transactions
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS transactions_insert_own ON public.transactions;
CREATE POLICY transactions_insert_own
  ON public.transactions
  FOR INSERT
  TO authenticated
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1
      FROM public.categories c
      WHERE c.id = category_id
        AND (c.is_default = TRUE OR c.user_id = auth.uid())
        AND (c.type = 'both' OR c.type = transaction_type)
    )
  );

DROP POLICY IF EXISTS transactions_update_own ON public.transactions;
CREATE POLICY transactions_update_own
  ON public.transactions
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1
      FROM public.categories c
      WHERE c.id = category_id
        AND (c.is_default = TRUE OR c.user_id = auth.uid())
        AND (c.type = 'both' OR c.type = transaction_type)
    )
  );

DROP POLICY IF EXISTS transactions_delete_own ON public.transactions;
CREATE POLICY transactions_delete_own
  ON public.transactions
  FOR DELETE
  TO authenticated
  USING (user_id = auth.uid());

-- ----------------------------------------------------------------------------
-- 4. budgets Policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS budgets_select_own ON public.budgets;
CREATE POLICY budgets_select_own
  ON public.budgets
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS budgets_insert_own ON public.budgets;
CREATE POLICY budgets_insert_own
  ON public.budgets
  FOR INSERT
  TO authenticated
  WITH CHECK (
    user_id = auth.uid()
    AND (
      category_id IS NULL
      OR EXISTS (
        SELECT 1 FROM public.categories c
        WHERE c.id = category_id
          AND (c.is_default = TRUE OR c.user_id = auth.uid())
      )
    )
  );

DROP POLICY IF EXISTS budgets_update_own ON public.budgets;
CREATE POLICY budgets_update_own
  ON public.budgets
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (
    user_id = auth.uid()
    AND (
      category_id IS NULL
      OR EXISTS (
        SELECT 1 FROM public.categories c
        WHERE c.id = category_id
          AND (c.is_default = TRUE OR c.user_id = auth.uid())
      )
    )
  );

DROP POLICY IF EXISTS budgets_delete_own ON public.budgets;
CREATE POLICY budgets_delete_own
  ON public.budgets
  FOR DELETE
  TO authenticated
  USING (user_id = auth.uid());

-- ----------------------------------------------------------------------------
-- 5. otp_verifications Policies
--    Explicitly block all direct frontend client access (read & write).
--    Only backend service_role operates on OTP verifications.
-- ----------------------------------------------------------------------------
REVOKE ALL ON public.otp_verifications FROM authenticated;

DROP POLICY IF EXISTS otp_deny_all_client_select ON public.otp_verifications;
CREATE POLICY otp_deny_all_client_select
  ON public.otp_verifications
  FOR SELECT
  TO authenticated
  USING (FALSE);

DROP POLICY IF EXISTS otp_deny_all_client_insert ON public.otp_verifications;
CREATE POLICY otp_deny_all_client_insert
  ON public.otp_verifications
  FOR INSERT
  TO authenticated
  WITH CHECK (FALSE);

DROP POLICY IF EXISTS otp_deny_all_client_update ON public.otp_verifications;
CREATE POLICY otp_deny_all_client_update
  ON public.otp_verifications
  FOR UPDATE
  TO authenticated
  USING (FALSE)
  WITH CHECK (FALSE);

DROP POLICY IF EXISTS otp_deny_all_client_delete ON public.otp_verifications;
CREATE POLICY otp_deny_all_client_delete
  ON public.otp_verifications
  FOR DELETE
  TO authenticated
  USING (FALSE);

-- ----------------------------------------------------------------------------
-- 6. report_preferences Policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS report_preferences_select_own ON public.report_preferences;
CREATE POLICY report_preferences_select_own
  ON public.report_preferences
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS report_preferences_insert_own ON public.report_preferences;
CREATE POLICY report_preferences_insert_own
  ON public.report_preferences
  FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS report_preferences_update_own ON public.report_preferences;
CREATE POLICY report_preferences_update_own
  ON public.report_preferences
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS report_preferences_delete_own ON public.report_preferences;
CREATE POLICY report_preferences_delete_own
  ON public.report_preferences
  FOR DELETE
  TO authenticated
  USING (user_id = auth.uid());

-- ----------------------------------------------------------------------------
-- 7. report_logs Policies
--    Users may read only their own report logs; writes are backend/worker only.
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS report_logs_select_own ON public.report_logs;
CREATE POLICY report_logs_select_own
  ON public.report_logs
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS report_logs_deny_client_insert ON public.report_logs;
CREATE POLICY report_logs_deny_client_insert
  ON public.report_logs
  FOR INSERT
  TO authenticated
  WITH CHECK (FALSE);

DROP POLICY IF EXISTS report_logs_deny_client_update ON public.report_logs;
CREATE POLICY report_logs_deny_client_update
  ON public.report_logs
  FOR UPDATE
  TO authenticated
  USING (FALSE)
  WITH CHECK (FALSE);

DROP POLICY IF EXISTS report_logs_deny_client_delete ON public.report_logs;
CREATE POLICY report_logs_deny_client_delete
  ON public.report_logs
  FOR DELETE
  TO authenticated
  USING (FALSE);

-- ----------------------------------------------------------------------------
-- 8. notification_preferences Policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS notification_preferences_select_own ON public.notification_preferences;
CREATE POLICY notification_preferences_select_own
  ON public.notification_preferences
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS notification_preferences_insert_own ON public.notification_preferences;
CREATE POLICY notification_preferences_insert_own
  ON public.notification_preferences
  FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS notification_preferences_update_own ON public.notification_preferences;
CREATE POLICY notification_preferences_update_own
  ON public.notification_preferences
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());
