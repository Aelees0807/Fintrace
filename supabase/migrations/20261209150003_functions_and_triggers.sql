-- ============================================================================
-- Migration 003: Database Functions & Triggers
-- Project: Fintrace
-- Notes:
--   - Minimal, integrity-focused functions only.
--   - SECURITY DEFINER is used ONLY on handle_new_user() because auth.users
--     triggers execute outside an authenticated user session.
--   - search_path is explicitly pinned on all functions to prevent hijacking.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Maintain updated_at timestamp automatically
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
  NEW.updated_at := NOW();
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_profiles_updated_at ON public.profiles;
CREATE TRIGGER trg_profiles_updated_at
  BEFORE UPDATE ON public.profiles
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_categories_updated_at ON public.categories;
CREATE TRIGGER trg_categories_updated_at
  BEFORE UPDATE ON public.categories
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_transactions_updated_at ON public.transactions;
CREATE TRIGGER trg_transactions_updated_at
  BEFORE UPDATE ON public.transactions
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_budgets_updated_at ON public.budgets;
CREATE TRIGGER trg_budgets_updated_at
  BEFORE UPDATE ON public.budgets
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_report_preferences_updated_at ON public.report_preferences;
CREATE TRIGGER trg_report_preferences_updated_at
  BEFORE UPDATE ON public.report_preferences
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_notification_preferences_updated_at ON public.notification_preferences;
CREATE TRIGGER trg_notification_preferences_updated_at
  BEFORE UPDATE ON public.notification_preferences
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 2. Protect immutable identity fields on profiles from client updates
--    Users may update full_name, avatar_url, currency, date_format, timezone,
--    but cannot arbitrarily tamper with id, email, or created_at via PostgREST.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.protect_profile_identity_fields()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
  IF current_user IN ('authenticated', 'anon') THEN
    NEW.id := OLD.id;
    NEW.email := OLD.email;
    NEW.created_at := OLD.created_at;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_profiles_protect_identity ON public.profiles;
CREATE TRIGGER trg_profiles_protect_identity
  BEFORE UPDATE ON public.profiles
  FOR EACH ROW EXECUTE FUNCTION public.protect_profile_identity_fields();

-- ----------------------------------------------------------------------------
-- 3. Auto-create profile and notification_preferences on auth.users signup
--    Uses SECURITY DEFINER strictly to insert into public tables during signup.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  INSERT INTO public.profiles (id, email, full_name)
  VALUES (
    NEW.id,
    COALESCE(NEW.email, ''),
    COALESCE(NEW.raw_user_meta_data->>'full_name', '')
  )
  ON CONFLICT (id) DO NOTHING;

  INSERT INTO public.notification_preferences (user_id)
  VALUES (NEW.id)
  ON CONFLICT (user_id) DO NOTHING;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- ----------------------------------------------------------------------------
-- 4. Validate transaction category ownership & type compatibility
--    Ensures a transaction can only reference a default category OR a custom
--    category owned by the same user, and that category.type matches
--    transaction_type (or is 'both').
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.validate_transaction_category_access()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
  v_cat RECORD;
BEGIN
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

  IF NOT (v_cat.type = 'both' OR v_cat.type = NEW.transaction_type) THEN
    RAISE EXCEPTION 'Category type % is incompatible with transaction type %.', v_cat.type, NEW.transaction_type
      USING ERRCODE = '23514';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_transactions_validate_category ON public.transactions;
CREATE TRIGGER trg_transactions_validate_category
  BEFORE INSERT OR UPDATE OF user_id, category_id, transaction_type
  ON public.transactions
  FOR EACH ROW EXECUTE FUNCTION public.validate_transaction_category_access();

-- ----------------------------------------------------------------------------
-- 5. Atomic single-use OTP verification & consumption helper (Phase 7 ready)
--    Uses row-level locking (FOR UPDATE) so concurrent requests cannot consume
--    the same OTP more than once. Execution is locked down to service_role only.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.consume_otp_verification(
  p_user_id UUID,
  p_purpose TEXT,
  p_otp_hash TEXT
)
RETURNS TABLE (
  verified BOOLEAN,
  reason TEXT
)
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
  v_otp RECORD;
BEGIN
  SELECT id, otp_hash, attempts, max_attempts, expires_at
  INTO v_otp
  FROM public.otp_verifications
  WHERE user_id = p_user_id
    AND purpose = p_purpose
    AND consumed_at IS NULL
  ORDER BY created_at DESC
  LIMIT 1
  FOR UPDATE;

  IF NOT FOUND THEN
    RETURN QUERY SELECT FALSE, 'OTP_NOT_FOUND';
    RETURN;
  END IF;

  IF v_otp.expires_at <= NOW() THEN
    UPDATE public.otp_verifications
    SET consumed_at = NOW()
    WHERE id = v_otp.id;

    RETURN QUERY SELECT FALSE, 'OTP_EXPIRED';
    RETURN;
  END IF;

  IF v_otp.attempts >= v_otp.max_attempts THEN
    UPDATE public.otp_verifications
    SET consumed_at = NOW()
    WHERE id = v_otp.id;

    RETURN QUERY SELECT FALSE, 'MAX_ATTEMPTS_EXCEEDED';
    RETURN;
  END IF;

  IF v_otp.otp_hash <> p_otp_hash THEN
    UPDATE public.otp_verifications
    SET
      attempts = attempts + 1,
      consumed_at = CASE WHEN attempts + 1 >= max_attempts THEN NOW() ELSE NULL END
    WHERE id = v_otp.id;

    RETURN QUERY SELECT FALSE, 'INVALID_OTP';
    RETURN;
  END IF;

  UPDATE public.otp_verifications
  SET consumed_at = NOW()
  WHERE id = v_otp.id;

  RETURN QUERY SELECT TRUE, 'VERIFIED';
END;
$$;
