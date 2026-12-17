-- ============================================================================
-- Migration 011: Phase 9 Secure OTP Verification, Atomic Expense Deletion & Backup Restore
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Extends existing public.otp_verifications table cleanly (no duplicate OTP table).
--   - Keeps RLS strictly denying all direct client reads/writes on otp_verifications.
--   - Adds atomic PostgreSQL RPCs for OTP verification, single-use authorization
--     consumption + expense-only deletion, and transactional backup restoration.
-- ============================================================================

-- 1. Extend public.otp_verifications with resend tracking, verification state & auth token binding
ALTER TABLE public.otp_verifications
  ADD COLUMN IF NOT EXISTS resend_count SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS last_sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS invalidated_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS authorization_token_hash CHAR(64),
  ADD COLUMN IF NOT EXISTS authorization_expires_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS deleted_expense_count INTEGER;

ALTER TABLE public.otp_verifications
  DROP CONSTRAINT IF EXISTS chk_otp_purpose;

ALTER TABLE public.otp_verifications
  ADD CONSTRAINT chk_otp_purpose
  CHECK (purpose IN ('DELETE_ALL_EXPENSES', 'delete_all_expenses'));

ALTER TABLE public.otp_verifications
  DROP CONSTRAINT IF EXISTS chk_otp_resend_nonneg;

ALTER TABLE public.otp_verifications
  ADD CONSTRAINT chk_otp_resend_nonneg
  CHECK (resend_count >= 0);

ALTER TABLE public.otp_verifications
  DROP CONSTRAINT IF EXISTS chk_otp_auth_hash_hex;

ALTER TABLE public.otp_verifications
  ADD CONSTRAINT chk_otp_auth_hash_hex
  CHECK (authorization_token_hash IS NULL OR authorization_token_hash ~ '^[0-9A-Fa-f]{64}$');

CREATE INDEX IF NOT EXISTS idx_otp_active_challenges
  ON public.otp_verifications (user_id, purpose, created_at DESC)
  WHERE consumed_at IS NULL AND invalidated_at IS NULL;

-- Ensure direct client access remains completely revoked and RLS enforced
ALTER TABLE public.otp_verifications ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.otp_verifications FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.otp_verifications TO service_role;

-- 2. Atomic single-use OTP verification RPC (row-locked with FOR UPDATE)
CREATE OR REPLACE FUNCTION public.verify_otp_challenge_atomic(
  p_challenge_id UUID,
  p_user_id UUID,
  p_purpose TEXT,
  p_otp_hash TEXT,
  p_auth_token_hash TEXT,
  p_auth_ttl_seconds INTEGER DEFAULT 300
)
RETURNS TABLE (
  verified BOOLEAN,
  reason TEXT,
  attempts_used SMALLINT,
  max_attempts SMALLINT,
  authorization_expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_row RECORD;
  v_auth_exp TIMESTAMPTZ;
  v_next_attempts SMALLINT;
BEGIN
  SELECT
    o.id,
    o.user_id,
    o.purpose,
    o.otp_hash,
    o.attempts,
    o.max_attempts,
    o.expires_at,
    o.verified_at,
    o.consumed_at,
    o.invalidated_at
  INTO v_row
  FROM public.otp_verifications o
  WHERE o.id = p_challenge_id
    AND o.user_id = p_user_id
    AND o.purpose = p_purpose
  FOR UPDATE;

  IF NOT FOUND THEN
    RETURN QUERY SELECT FALSE, 'OTP_NOT_FOUND', 0::SMALLINT, 5::SMALLINT, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_row.consumed_at IS NOT NULL THEN
    RETURN QUERY SELECT FALSE, 'OTP_ALREADY_CONSUMED', v_row.attempts, v_row.max_attempts, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_row.invalidated_at IS NOT NULL THEN
    RETURN QUERY SELECT FALSE, 'OTP_INVALIDATED', v_row.attempts, v_row.max_attempts, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_row.verified_at IS NOT NULL THEN
    RETURN QUERY SELECT FALSE, 'OTP_ALREADY_VERIFIED', v_row.attempts, v_row.max_attempts, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_row.expires_at <= NOW() THEN
    UPDATE public.otp_verifications
    SET invalidated_at = NOW()
    WHERE id = v_row.id;

    RETURN QUERY SELECT FALSE, 'OTP_EXPIRED', v_row.attempts, v_row.max_attempts, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_row.attempts >= v_row.max_attempts THEN
    UPDATE public.otp_verifications
    SET invalidated_at = NOW()
    WHERE id = v_row.id;

    RETURN QUERY SELECT FALSE, 'MAX_ATTEMPTS_EXCEEDED', v_row.attempts, v_row.max_attempts, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF LOWER(v_row.otp_hash) <> LOWER(p_otp_hash) THEN
    v_next_attempts := v_row.attempts + 1;
    UPDATE public.otp_verifications
    SET
      attempts = v_next_attempts,
      invalidated_at = CASE WHEN v_next_attempts >= v_row.max_attempts THEN NOW() ELSE NULL END
    WHERE id = v_row.id;

    RETURN QUERY SELECT
      FALSE,
      CASE WHEN v_next_attempts >= v_row.max_attempts THEN 'MAX_ATTEMPTS_EXCEEDED' ELSE 'INVALID_OTP' END,
      v_next_attempts,
      v_row.max_attempts,
      NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  v_auth_exp := NOW() + make_interval(secs => GREATEST(60, COALESCE(p_auth_ttl_seconds, 300)));

  UPDATE public.otp_verifications
  SET
    verified_at = NOW(),
    authorization_token_hash = LOWER(p_auth_token_hash),
    authorization_expires_at = v_auth_exp
  WHERE id = v_row.id;

  RETURN QUERY SELECT TRUE, 'VERIFIED', v_row.attempts, v_row.max_attempts, v_auth_exp;
END;
$$;

REVOKE ALL ON FUNCTION public.verify_otp_challenge_atomic(UUID, UUID, TEXT, TEXT, TEXT, INTEGER) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.verify_otp_challenge_atomic(UUID, UUID, TEXT, TEXT, TEXT, INTEGER) TO service_role;

-- 3. Atomic authorization consumption + expense-only deletion RPC
CREATE OR REPLACE FUNCTION public.execute_delete_all_expenses_atomic(
  p_user_id UUID,
  p_challenge_id UUID,
  p_auth_token_hash TEXT,
  p_purpose TEXT DEFAULT 'DELETE_ALL_EXPENSES'
)
RETURNS TABLE (
  deleted BOOLEAN,
  reason TEXT,
  deleted_expenses_count INTEGER,
  preserved_income_count INTEGER,
  executed_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_auth RECORD;
  v_deleted_count INTEGER := 0;
  v_income_count INTEGER := 0;
  v_now TIMESTAMPTZ := NOW();
BEGIN
  SELECT
    o.id,
    o.user_id,
    o.purpose,
    o.verified_at,
    o.consumed_at,
    o.invalidated_at,
    o.authorization_token_hash,
    o.authorization_expires_at
  INTO v_auth
  FROM public.otp_verifications o
  WHERE o.id = p_challenge_id
    AND o.user_id = p_user_id
    AND o.purpose = p_purpose
  FOR UPDATE;

  IF NOT FOUND THEN
    RETURN QUERY SELECT FALSE, 'INVALID_AUTHORIZATION', 0, 0, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_auth.consumed_at IS NOT NULL THEN
    RETURN QUERY SELECT FALSE, 'AUTHORIZATION_ALREADY_CONSUMED', 0, 0, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_auth.invalidated_at IS NOT NULL THEN
    RETURN QUERY SELECT FALSE, 'AUTHORIZATION_INVALIDATED', 0, 0, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_auth.verified_at IS NULL OR v_auth.authorization_token_hash IS NULL THEN
    RETURN QUERY SELECT FALSE, 'OTP_NOT_VERIFIED', 0, 0, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF LOWER(v_auth.authorization_token_hash) <> LOWER(p_auth_token_hash) THEN
    RETURN QUERY SELECT FALSE, 'INVALID_AUTHORIZATION', 0, 0, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  IF v_auth.authorization_expires_at IS NULL OR v_auth.authorization_expires_at <= v_now THEN
    UPDATE public.otp_verifications
    SET invalidated_at = v_now
    WHERE id = v_auth.id;

    RETURN QUERY SELECT FALSE, 'AUTHORIZATION_EXPIRED', 0, 0, NULL::TIMESTAMPTZ;
    RETURN;
  END IF;

  -- Mark authorization consumed atomically inside the same transaction as deletion
  UPDATE public.otp_verifications
  SET consumed_at = v_now
  WHERE id = v_auth.id;

  -- Delete ONLY authenticated user's expense transactions.
  -- Income transactions, categories, budgets, recurring schedules, profiles & settings are untouched.
  DELETE FROM public.transactions
  WHERE user_id = p_user_id
    AND transaction_type = 'expense';

  GET DIAGNOSTICS v_deleted_count = ROW_COUNT;

  SELECT COUNT(*)::INTEGER
  INTO v_income_count
  FROM public.transactions
  WHERE user_id = p_user_id
    AND transaction_type = 'income';

  UPDATE public.otp_verifications
  SET deleted_expense_count = v_deleted_count
  WHERE id = v_auth.id;

  RETURN QUERY SELECT TRUE, 'DELETED', v_deleted_count, v_income_count, v_now;
END;
$$;

REVOKE ALL ON FUNCTION public.execute_delete_all_expenses_atomic(UUID, UUID, TEXT, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.execute_delete_all_expenses_atomic(UUID, UUID, TEXT, TEXT) TO service_role;

-- 4. Transactional backup restore RPC (rolls back all writes cleanly on any failure)
CREATE OR REPLACE FUNCTION public.restore_fintrace_backup_atomic(
  p_user_id UUID,
  p_categories JSONB DEFAULT '[]'::JSONB,
  p_budgets JSONB DEFAULT '[]'::JSONB,
  p_recurring JSONB DEFAULT '[]'::JSONB,
  p_transactions JSONB DEFAULT '[]'::JSONB,
  p_report_preferences JSONB DEFAULT '[]'::JSONB,
  p_conflict_mode TEXT DEFAULT 'skip'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_cat JSONB;
  v_bud JSONB;
  v_rec JSONB;
  v_txn JSONB;
  v_pref JSONB;

  v_cat_map JSONB := '{}'::JSONB;
  v_rec_map JSONB := '{}'::JSONB;

  v_old_cat_id TEXT;
  v_target_cat_id UUID;
  v_old_rec_id TEXT;
  v_target_rec_id UUID;
  v_new_id UUID;
  v_existing_id UUID;

  v_cat_inserted INTEGER := 0;
  v_cat_skipped INTEGER := 0;
  v_bud_inserted INTEGER := 0;
  v_bud_skipped INTEGER := 0;
  v_rec_inserted INTEGER := 0;
  v_rec_skipped INTEGER := 0;
  v_txn_inserted INTEGER := 0;
  v_txn_skipped INTEGER := 0;
  v_pref_inserted INTEGER := 0;
  v_pref_skipped INTEGER := 0;
BEGIN
  IF p_conflict_mode NOT IN ('skip', 'error') THEN
    RAISE EXCEPTION 'Invalid conflict_mode %.', p_conflict_mode USING ERRCODE = '22023';
  END IF;

  -- A. Categories (resolve default or existing user categories, insert missing custom categories)
  FOR v_cat IN SELECT value FROM jsonb_array_elements(COALESCE(p_categories, '[]'::JSONB))
  LOOP
    v_old_cat_id := v_cat->>'id';
    v_existing_id := NULL;

    SELECT c.id INTO v_existing_id
    FROM public.categories c
    WHERE (c.is_default = TRUE OR c.user_id = p_user_id)
      AND LOWER(trim(c.name)) = LOWER(trim(v_cat->>'name'))
      AND c.type = (v_cat->>'type')
    ORDER BY c.is_default DESC
    LIMIT 1;

    IF v_existing_id IS NOT NULL THEN
      v_cat_skipped := v_cat_skipped + 1;
      IF v_old_cat_id IS NOT NULL THEN
        v_cat_map := jsonb_set(v_cat_map, ARRAY[v_old_cat_id], to_jsonb(v_existing_id::TEXT));
      END IF;
    ELSIF COALESCE((v_cat->>'is_default')::BOOLEAN, FALSE) = FALSE THEN
      INSERT INTO public.categories (user_id, name, icon, color, type, is_default)
      VALUES (
        p_user_id,
        trim(v_cat->>'name'),
        COALESCE(NULLIF(v_cat->>'icon', ''), 'tag'),
        COALESCE(NULLIF(v_cat->>'color', ''), '#0F766E'),
        v_cat->>'type',
        FALSE
      )
      RETURNING id INTO v_new_id;

      v_cat_inserted := v_cat_inserted + 1;
      IF v_old_cat_id IS NOT NULL THEN
        v_cat_map := jsonb_set(v_cat_map, ARRAY[v_old_cat_id], to_jsonb(v_new_id::TEXT));
      END IF;
    ELSE
      RAISE EXCEPTION 'Default category % (%) missing in database.', v_cat->>'name', v_cat->>'type'
        USING ERRCODE = '23503';
    END IF;
  END LOOP;

  -- B. Budgets
  FOR v_bud IN SELECT value FROM jsonb_array_elements(COALESCE(p_budgets, '[]'::JSONB))
  LOOP
    v_old_cat_id := v_bud->>'category_id';
    v_target_cat_id := NULL;
    IF v_old_cat_id IS NOT NULL AND v_old_cat_id <> '' THEN
      v_target_cat_id := COALESCE((v_cat_map->>v_old_cat_id)::UUID, v_old_cat_id::UUID);
    END IF;

    v_existing_id := NULL;
    SELECT b.id INTO v_existing_id
    FROM public.budgets b
    WHERE b.user_id = p_user_id
      AND (
        (v_target_cat_id IS NULL AND b.category_id IS NULL)
        OR (v_target_cat_id IS NOT NULL AND b.category_id = v_target_cat_id)
      )
      AND b.start_date <= (v_bud->>'end_date')::DATE
      AND b.end_date >= (v_bud->>'start_date')::DATE
    LIMIT 1;

    IF v_existing_id IS NOT NULL THEN
      IF p_conflict_mode = 'error' THEN
        RAISE EXCEPTION 'Duplicate or overlapping budget conflict detected.' USING ERRCODE = '23505';
      END IF;
      v_bud_skipped := v_bud_skipped + 1;
    ELSE
      INSERT INTO public.budgets (user_id, category_id, amount, period, start_date, end_date)
      VALUES (
        p_user_id,
        v_target_cat_id,
        (v_bud->>'amount')::NUMERIC(14, 2),
        v_bud->>'period',
        (v_bud->>'start_date')::DATE,
        (v_bud->>'end_date')::DATE
      );
      v_bud_inserted := v_bud_inserted + 1;
    END IF;
  END LOOP;

  -- C. Recurring Schedules
  FOR v_rec IN SELECT value FROM jsonb_array_elements(COALESCE(p_recurring, '[]'::JSONB))
  LOOP
    v_old_rec_id := v_rec->>'id';
    v_old_cat_id := v_rec->>'category_id';
    v_target_cat_id := COALESCE((v_cat_map->>v_old_cat_id)::UUID, v_old_cat_id::UUID);

    v_existing_id := NULL;
    SELECT r.id INTO v_existing_id
    FROM public.recurring_transactions r
    WHERE r.user_id = p_user_id
      AND LOWER(trim(r.title)) = LOWER(trim(v_rec->>'title'))
      AND r.amount = (v_rec->>'amount')::NUMERIC(14, 2)
      AND r.transaction_type = (v_rec->>'transaction_type')
      AND r.recurrence_frequency = (v_rec->>'recurrence_frequency')
      AND r.start_date = (v_rec->>'start_date')::DATE
    LIMIT 1;

    IF v_existing_id IS NOT NULL THEN
      IF p_conflict_mode = 'error' THEN
        RAISE EXCEPTION 'Duplicate recurring schedule conflict detected.' USING ERRCODE = '23505';
      END IF;
      v_rec_skipped := v_rec_skipped + 1;
      IF v_old_rec_id IS NOT NULL THEN
        v_rec_map := jsonb_set(v_rec_map, ARRAY[v_old_rec_id], to_jsonb(v_existing_id::TEXT));
      END IF;
    ELSE
      INSERT INTO public.recurring_transactions (
        user_id, title, description, notes, amount, transaction_type, category_id,
        payment_method, transaction_channel, recurrence_frequency, recurrence_interval,
        recurrence_unit, start_date, end_date, next_due_date, last_generated_date,
        generation_mode, reminder_days_before, status, timezone
      )
      VALUES (
        p_user_id,
        trim(v_rec->>'title'),
        NULLIF(v_rec->>'description', ''),
        NULLIF(v_rec->>'notes', ''),
        (v_rec->>'amount')::NUMERIC(14, 2),
        v_rec->>'transaction_type',
        v_target_cat_id,
        v_rec->>'payment_method',
        v_rec->>'transaction_channel',
        v_rec->>'recurrence_frequency',
        COALESCE((v_rec->>'recurrence_interval')::INTEGER, 1),
        COALESCE(NULLIF(v_rec->>'recurrence_unit', ''), 'months'),
        (v_rec->>'start_date')::DATE,
        NULLIF(v_rec->>'end_date', '')::DATE,
        NULLIF(v_rec->>'next_due_date', '')::DATE,
        NULLIF(v_rec->>'last_generated_date', '')::DATE,
        COALESCE(NULLIF(v_rec->>'generation_mode', ''), 'auto'),
        NULLIF(v_rec->>'reminder_days_before', '')::SMALLINT,
        COALESCE(NULLIF(v_rec->>'status', ''), 'active'),
        COALESCE(NULLIF(v_rec->>'timezone', ''), 'Asia/Kolkata')
      )
      RETURNING id INTO v_new_id;

      v_rec_inserted := v_rec_inserted + 1;
      IF v_old_rec_id IS NOT NULL THEN
        v_rec_map := jsonb_set(v_rec_map, ARRAY[v_old_rec_id], to_jsonb(v_new_id::TEXT));
      END IF;
    END IF;
  END LOOP;

  -- D. Transactions
  FOR v_txn IN SELECT value FROM jsonb_array_elements(COALESCE(p_transactions, '[]'::JSONB))
  LOOP
    v_old_cat_id := v_txn->>'category_id';
    v_target_cat_id := COALESCE((v_cat_map->>v_old_cat_id)::UUID, v_old_cat_id::UUID);

    v_old_rec_id := v_txn->>'recurring_transaction_id';
    v_target_rec_id := NULL;
    IF v_old_rec_id IS NOT NULL AND v_old_rec_id <> '' THEN
      v_target_rec_id := (v_rec_map->>v_old_rec_id)::UUID;
    END IF;

    v_existing_id := NULL;
    SELECT t.id INTO v_existing_id
    FROM public.transactions t
    WHERE t.user_id = p_user_id
      AND LOWER(trim(t.title)) = LOWER(trim(v_txn->>'title'))
      AND t.amount = (v_txn->>'amount')::NUMERIC(14, 2)
      AND t.transaction_type = (v_txn->>'transaction_type')
      AND t.transaction_date = (v_txn->>'transaction_date')::DATE
      AND t.payment_method = (v_txn->>'payment_method')
      AND t.category_id = v_target_cat_id
    LIMIT 1;

    IF v_existing_id IS NOT NULL THEN
      IF p_conflict_mode = 'error' THEN
        RAISE EXCEPTION 'Duplicate transaction conflict detected.' USING ERRCODE = '23505';
      END IF;
      v_txn_skipped := v_txn_skipped + 1;
    ELSE
      INSERT INTO public.transactions (
        user_id, category_id, recurring_transaction_id, title, description, amount,
        transaction_type, transaction_date, payment_method, transaction_channel, notes
      )
      VALUES (
        p_user_id,
        v_target_cat_id,
        v_target_rec_id,
        trim(v_txn->>'title'),
        NULLIF(v_txn->>'description', ''),
        (v_txn->>'amount')::NUMERIC(14, 2),
        v_txn->>'transaction_type',
        (v_txn->>'transaction_date')::DATE,
        v_txn->>'payment_method',
        v_txn->>'transaction_channel',
        NULLIF(v_txn->>'notes', '')
      );
      v_txn_inserted := v_txn_inserted + 1;
    END IF;
  END LOOP;

  -- E. Report Preferences
  FOR v_pref IN SELECT value FROM jsonb_array_elements(COALESCE(p_report_preferences, '[]'::JSONB))
  LOOP
    v_existing_id := NULL;
    SELECT rp.id INTO v_existing_id
    FROM public.report_preferences rp
    WHERE rp.user_id = p_user_id
      AND rp.frequency = (v_pref->>'frequency')
      AND rp.report_type = COALESCE(NULLIF(v_pref->>'report_type', ''), 'complete')
      AND rp.recipient_email = (v_pref->>'recipient_email')
    LIMIT 1;

    IF v_existing_id IS NOT NULL THEN
      v_pref_skipped := v_pref_skipped + 1;
    ELSE
      INSERT INTO public.report_preferences (
        user_id, enabled, frequency, report_type, delivery_day, weekday, day_of_month,
        month_of_year, delivery_time, timezone, recipient_email, report_format, coverage_period
      )
      VALUES (
        p_user_id,
        COALESCE((v_pref->>'enabled')::BOOLEAN, FALSE),
        v_pref->>'frequency',
        COALESCE(NULLIF(v_pref->>'report_type', ''), 'complete'),
        COALESCE((v_pref->>'delivery_day')::SMALLINT, 1),
        NULLIF(v_pref->>'weekday', '')::SMALLINT,
        NULLIF(v_pref->>'day_of_month', '')::SMALLINT,
        NULLIF(v_pref->>'month_of_year', '')::SMALLINT,
        COALESCE(NULLIF(v_pref->>'delivery_time', ''), '09:00:00')::TIME,
        COALESCE(NULLIF(v_pref->>'timezone', ''), 'Asia/Kolkata'),
        v_pref->>'recipient_email',
        COALESCE(NULLIF(v_pref->>'report_format', ''), 'pdf'),
        COALESCE(NULLIF(v_pref->>'coverage_period', ''), 'previous_period')
      );
      v_pref_inserted := v_pref_inserted + 1;
    END IF;
  END LOOP;

  RETURN jsonb_build_object(
    'inserted', jsonb_build_object(
      'categories', v_cat_inserted,
      'budgets', v_bud_inserted,
      'recurring_transactions', v_rec_inserted,
      'transactions', v_txn_inserted,
      'report_preferences', v_pref_inserted
    ),
    'skipped', jsonb_build_object(
      'categories', v_cat_skipped,
      'budgets', v_bud_skipped,
      'recurring_transactions', v_rec_skipped,
      'transactions', v_txn_skipped,
      'report_preferences', v_pref_skipped
    )
  );
END;
$$;

REVOKE ALL ON FUNCTION public.restore_fintrace_backup_atomic(UUID, JSONB, JSONB, JSONB, JSONB, JSONB, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.restore_fintrace_backup_atomic(UUID, JSONB, JSONB, JSONB, JSONB, JSONB, TEXT) TO service_role;
