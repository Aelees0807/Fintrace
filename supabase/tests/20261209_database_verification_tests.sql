-- ============================================================================
-- Fintrace Phase 2 — Comprehensive Database Verification Test Suite
-- Target: Supabase PostgreSQL (dev / local environment only)
-- Execution: Runs inside BEGIN ... ROLLBACK so zero test records persist.
-- Covers:
--   1–17 core scenarios + all 14 mandatory Payment Method / Channel mappings
--   across BOTH 'income' and 'expense' transaction types.
-- ============================================================================

BEGIN;

DO $$
DECLARE
  v_user_a CONSTANT UUID := '11111111-1111-4111-8111-111111111111';
  v_user_b CONSTANT UUID := '22222222-2222-4222-8222-222222222222';

  v_cat_food     UUID;
  v_cat_salary   UUID;
  v_cat_other    UUID;
  v_cat_custom_a UUID;
  v_cat_custom_b UUID;

  v_txn_a        UUID;
  v_count        INT;
  v_verified     BOOLEAN;
  v_reason       TEXT;

  v_types        TEXT[] := ARRAY['income', 'expense'];
  v_t            TEXT;
  v_methods      TEXT[] := ARRAY['upi', 'net_banking', 'debit_card', 'credit_card', 'bank_transfer'];
  v_m            TEXT;
  v_hash_valid   CONSTANT TEXT := repeat('a', 64);
  v_hash_wrong   CONSTANT TEXT := repeat('b', 64);
BEGIN
  -- --------------------------------------------------------------------------
  -- 0. Setup Test Users in auth.users (tests Test #1: Profile Auto-Creation)
  -- --------------------------------------------------------------------------
  INSERT INTO auth.users (id, email, raw_user_meta_data, aud, role)
  VALUES
    (v_user_a, 'alice.test@fintrace.local', '{"full_name":"Alice Test"}'::jsonb, 'authenticated', 'authenticated'),
    (v_user_b, 'bob.test@fintrace.local',   '{"full_name":"Bob Test"}'::jsonb,   'authenticated', 'authenticated');

  -- Verify trigger created profiles and notification_preferences
  SELECT COUNT(*) INTO v_count FROM public.profiles WHERE id IN (v_user_a, v_user_b);
  IF v_count <> 2 THEN
    RAISE EXCEPTION 'TEST 1 FAILED: Expected 2 auto-created profiles, got %', v_count;
  END IF;

  SELECT COUNT(*) INTO v_count FROM public.notification_preferences WHERE user_id IN (v_user_a, v_user_b);
  IF v_count <> 2 THEN
    RAISE EXCEPTION 'TEST 1 FAILED: Expected 2 auto-created notification_preferences, got %', v_count;
  END IF;

  -- Fetch seeded default categories
  SELECT id INTO v_cat_food   FROM public.categories WHERE is_default = TRUE AND name = 'Food';
  SELECT id INTO v_cat_salary FROM public.categories WHERE is_default = TRUE AND name = 'Salary';
  SELECT id INTO v_cat_other  FROM public.categories WHERE is_default = TRUE AND name = 'Other';

  IF v_cat_food IS NULL OR v_cat_salary IS NULL OR v_cat_other IS NULL THEN
    RAISE EXCEPTION 'SETUP FAILED: Default seeded categories missing.';
  END IF;

  -- --------------------------------------------------------------------------
  -- 5 & 6. Category Creation & Ownership (as User A & User B)
  -- --------------------------------------------------------------------------
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_a::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  INSERT INTO public.categories (user_id, name, icon, color, type, is_default)
  VALUES (v_user_a, 'Coffee & Cafes', 'coffee', '#B45309', 'expense', FALSE)
  RETURNING id INTO v_cat_custom_a;

  -- Attempting to create a default category as authenticated user must fail RLS
  BEGIN
    INSERT INTO public.categories (user_id, name, icon, color, type, is_default)
    VALUES (NULL, 'Rogue Default', 'tag', '#000000', 'expense', TRUE);
    RAISE EXCEPTION 'TEST 6 FAILED: Authenticated user inserted global default category.';
  EXCEPTION WHEN insufficient_privilege OR check_violation THEN
    NULL; -- Expected
  END;

  -- Attempting to update a global default category must affect 0 rows under RLS
  UPDATE public.categories SET name = 'Hacked Food' WHERE id = v_cat_food;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  IF v_count <> 0 THEN
    RAISE EXCEPTION 'TEST 6 FAILED: Authenticated user modified global default category.';
  END IF;

  -- Switch to User B and create User B's custom category
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_b::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  INSERT INTO public.categories (user_id, name, icon, color, type, is_default)
  VALUES (v_user_b, 'Bob Private Cat', 'tag', '#1D4ED8', 'expense', FALSE)
  RETURNING id INTO v_cat_custom_b;

  -- 8. Cross-user category access: User B cannot read User A's custom category
  SELECT COUNT(*) INTO v_count FROM public.categories WHERE id = v_cat_custom_a;
  IF v_count <> 0 THEN
    RAISE EXCEPTION 'TEST 8 FAILED: User B read User A custom category.';
  END IF;

  -- --------------------------------------------------------------------------
  -- 2, 3, 4. Transaction Insert, Update, Delete (as User A)
  -- --------------------------------------------------------------------------
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_a::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  INSERT INTO public.transactions (
    user_id, category_id, title, amount, transaction_type,
    transaction_date, payment_method, transaction_channel
  )
  VALUES (
    v_user_a, v_cat_custom_a, 'Morning Espresso', 250.00, 'expense',
    '2026-12-09', 'upi', 'online'
  )
  RETURNING id INTO v_txn_a;

  -- Update amount & title
  UPDATE public.transactions
  SET title = 'Morning Espresso & Croissant', amount = 420.50
  WHERE id = v_txn_a;

  -- 3b. Updating payment_method to 'cash' WITHOUT updating channel ('online') must fail
  BEGIN
    UPDATE public.transactions SET payment_method = 'cash' WHERE id = v_txn_a;
    RAISE EXCEPTION 'TEST 3 FAILED: Update left payment_method=cash with channel=online.';
  EXCEPTION WHEN check_violation THEN
    NULL; -- Expected
  END;

  -- Updating both payment_method and channel consistently succeeds
  UPDATE public.transactions
  SET payment_method = 'cash', transaction_channel = 'offline'
  WHERE id = v_txn_a;

  -- 15. Foreign key restriction: cannot delete custom category while referenced by transaction
  BEGIN
    DELETE FROM public.categories WHERE id = v_cat_custom_a;
    RAISE EXCEPTION 'TEST 15 FAILED: Deleted category still referenced by transaction.';
  EXCEPTION WHEN foreign_key_violation THEN
    NULL; -- Expected ON DELETE RESTRICT
  END;

  -- --------------------------------------------------------------------------
  -- 7 & 9. Cross-user transaction access & RLS enforcement
  -- --------------------------------------------------------------------------
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_b::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  SELECT COUNT(*) INTO v_count FROM public.transactions WHERE id = v_txn_a;
  IF v_count <> 0 THEN
    RAISE EXCEPTION 'TEST 7 FAILED: User B read User A transaction.';
  END IF;

  UPDATE public.transactions SET amount = 1.00 WHERE id = v_txn_a;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  IF v_count <> 0 THEN
    RAISE EXCEPTION 'TEST 7 FAILED: User B updated User A transaction.';
  END IF;

  DELETE FROM public.transactions WHERE id = v_txn_a;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  IF v_count <> 0 THEN
    RAISE EXCEPTION 'TEST 7 FAILED: User B deleted User A transaction.';
  END IF;

  -- User B cannot insert a transaction using User A's custom category
  BEGIN
    INSERT INTO public.transactions (
      user_id, category_id, title, amount, transaction_type,
      transaction_date, payment_method, transaction_channel
    )
    VALUES (
      v_user_b, v_cat_custom_a, 'Cross-tenant cat', 100.00, 'expense',
      '2026-12-09', 'upi', 'online'
    );
    RAISE EXCEPTION 'TEST 8 FAILED: User B inserted transaction with User A category.';
  EXCEPTION WHEN insufficient_privilege OR foreign_key_violation OR raise_exception THEN
    NULL; -- Expected RLS/trigger rejection (hidden by categories RLS -> 23503, or 42501)
  END;

  -- Anon role blocked from reading transactions
  RESET ROLE;
  EXECUTE 'SET LOCAL ROLE anon';
  BEGIN
    PERFORM COUNT(*) FROM public.transactions;
    RAISE EXCEPTION 'TEST 9 FAILED: anon role queried public.transactions.';
  EXCEPTION WHEN insufficient_privilege THEN
    NULL; -- Expected REVOKE ALL FROM anon
  END;

  -- --------------------------------------------------------------------------
  -- 10, 11, 12, 13, 15. Constraint & FK Validation Tests (as User A)
  -- --------------------------------------------------------------------------
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_a::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  -- 10. Invalid amounts (0 and negative)
  BEGIN
    INSERT INTO public.transactions (user_id, category_id, title, amount, transaction_type, transaction_date, payment_method, transaction_channel)
    VALUES (v_user_a, v_cat_food, 'Zero Amt', 0.00, 'expense', '2026-12-09', 'upi', 'online');
    RAISE EXCEPTION 'TEST 10 FAILED: Accepted zero amount.';
  EXCEPTION WHEN check_violation THEN NULL;
  END;

  BEGIN
    INSERT INTO public.transactions (user_id, category_id, title, amount, transaction_type, transaction_date, payment_method, transaction_channel)
    VALUES (v_user_a, v_cat_food, 'Neg Amt', -50.00, 'expense', '2026-12-09', 'upi', 'online');
    RAISE EXCEPTION 'TEST 10 FAILED: Accepted negative amount.';
  EXCEPTION WHEN check_violation THEN NULL;
  END;

  -- 11. Invalid transaction type
  BEGIN
    INSERT INTO public.transactions (user_id, category_id, title, amount, transaction_type, transaction_date, payment_method, transaction_channel)
    VALUES (v_user_a, v_cat_food, 'Bad Type', 100.00, 'transfer', '2026-12-09', 'upi', 'online');
    RAISE EXCEPTION 'TEST 11 FAILED: Accepted invalid transaction_type.';
  EXCEPTION WHEN check_violation THEN NULL;
  END;

  -- 12. Invalid payment method
  BEGIN
    INSERT INTO public.transactions (user_id, category_id, title, amount, transaction_type, transaction_date, payment_method, transaction_channel)
    VALUES (v_user_a, v_cat_food, 'Bad Method', 100.00, 'expense', '2026-12-09', 'crypto', 'online');
    RAISE EXCEPTION 'TEST 12 FAILED: Accepted invalid payment_method.';
  EXCEPTION WHEN check_violation THEN NULL;
  END;

  -- 13. Invalid channel
  BEGIN
    INSERT INTO public.transactions (user_id, category_id, title, amount, transaction_type, transaction_date, payment_method, transaction_channel)
    VALUES (v_user_a, v_cat_food, 'Bad Channel', 100.00, 'expense', '2026-12-09', 'other', 'mobile');
    RAISE EXCEPTION 'TEST 13 FAILED: Accepted invalid transaction_channel.';
  EXCEPTION WHEN check_violation THEN NULL;
  END;

  -- 15. Nonexistent category FK
  BEGIN
    INSERT INTO public.transactions (user_id, category_id, title, amount, transaction_type, transaction_date, payment_method, transaction_channel)
    VALUES (v_user_a, '99999999-9999-4999-8999-999999999999', 'Bad FK', 100.00, 'expense', '2026-12-09', 'upi', 'online');
    RAISE EXCEPTION 'TEST 15 FAILED: Accepted nonexistent category_id.';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;

  -- --------------------------------------------------------------------------
  -- 14. MANDATORY PAYMENT METHOD / CHANNEL MAPPING MATRIX
  --     Tested for BOTH 'income' and 'expense' records!
  -- --------------------------------------------------------------------------
  FOREACH v_t IN ARRAY v_types LOOP
    -- Digital methods -> Online = Valid, Offline = Invalid
    FOREACH v_m IN ARRAY v_methods LOOP
      INSERT INTO public.transactions (
        user_id, category_id, title, amount, transaction_type,
        transaction_date, payment_method, transaction_channel
      )
      VALUES (
        v_user_a, v_cat_other, 'Valid ' || v_m || ' ' || v_t, 100.00, v_t,
        '2026-12-09', v_m, 'online'
      );

      BEGIN
        INSERT INTO public.transactions (
          user_id, category_id, title, amount, transaction_type,
          transaction_date, payment_method, transaction_channel
        )
        VALUES (
          v_user_a, v_cat_other, 'Invalid ' || v_m || ' offline ' || v_t, 100.00, v_t,
          '2026-12-09', v_m, 'offline'
        );
        RAISE EXCEPTION 'TEST 14 FAILED: Accepted % + offline for %', v_m, v_t;
      EXCEPTION WHEN check_violation THEN
        NULL; -- Expected
      END;
    END LOOP;

    -- Cash -> Offline = Valid, Online = Invalid
    INSERT INTO public.transactions (
      user_id, category_id, title, amount, transaction_type,
      transaction_date, payment_method, transaction_channel
    )
    VALUES (
      v_user_a, v_cat_other, 'Valid cash ' || v_t, 100.00, v_t,
      '2026-12-09', 'cash', 'offline'
    );

    BEGIN
      INSERT INTO public.transactions (
        user_id, category_id, title, amount, transaction_type,
        transaction_date, payment_method, transaction_channel
      )
      VALUES (
        v_user_a, v_cat_other, 'Invalid cash online ' || v_t, 100.00, v_t,
        '2026-12-09', 'cash', 'online'
      );
      RAISE EXCEPTION 'TEST 14 FAILED: Accepted cash + online for %', v_t;
    EXCEPTION WHEN check_violation THEN
      NULL; -- Expected
    END;

    -- Other -> Online = Valid AND Offline = Valid
    INSERT INTO public.transactions (
      user_id, category_id, title, amount, transaction_type,
      transaction_date, payment_method, transaction_channel
    )
    VALUES
      (v_user_a, v_cat_other, 'Valid other online ' || v_t,  100.00, v_t, '2026-12-09', 'other', 'online'),
      (v_user_a, v_cat_other, 'Valid other offline ' || v_t, 100.00, v_t, '2026-12-09', 'other', 'offline');
  END LOOP;

  -- Test Transaction deletion (Test #4)
  DELETE FROM public.transactions WHERE id = v_txn_a;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  IF v_count <> 1 THEN
    RAISE EXCEPTION 'TEST 4 FAILED: User A could not delete own transaction.';
  END IF;

  -- --------------------------------------------------------------------------
  -- 16. OTP Access Restrictions & Atomic Single-Use Verification
  -- --------------------------------------------------------------------------
  -- Authenticated user must NOT be able to read or insert otp_verifications
  BEGIN
    PERFORM COUNT(*) FROM public.otp_verifications;
    RAISE EXCEPTION 'TEST 16 FAILED: Authenticated user queried otp_verifications.';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;

  BEGIN
    PERFORM * FROM public.consume_otp_verification(v_user_a, 'delete_all_expenses', v_hash_valid);
    RAISE EXCEPTION 'TEST 16 FAILED: Authenticated user executed consume_otp_verification.';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;

  -- Switch to privileged/service role to test atomic OTP consumption
  RESET ROLE;
  INSERT INTO public.otp_verifications (user_id, otp_hash, purpose, expires_at)
  VALUES (v_user_a, v_hash_valid, 'delete_all_expenses', NOW() + INTERVAL '10 minutes');

  -- Wrong hash increments attempts and returns FALSE
  SELECT verified, reason INTO v_verified, v_reason
  FROM public.consume_otp_verification(v_user_a, 'delete_all_expenses', v_hash_wrong);
  IF v_verified IS TRUE OR v_reason <> 'INVALID_OTP' THEN
    RAISE EXCEPTION 'TEST 16 FAILED: Expected INVALID_OTP, got verified=% reason=%', v_verified, v_reason;
  END IF;

  -- Correct hash verifies and consumes atomically
  SELECT verified, reason INTO v_verified, v_reason
  FROM public.consume_otp_verification(v_user_a, 'delete_all_expenses', v_hash_valid);
  IF v_verified IS NOT TRUE OR v_reason <> 'VERIFIED' THEN
    RAISE EXCEPTION 'TEST 16 FAILED: Expected VERIFIED, got verified=% reason=%', v_verified, v_reason;
  END IF;

  -- Reusing the same OTP must fail
  SELECT verified, reason INTO v_verified, v_reason
  FROM public.consume_otp_verification(v_user_a, 'delete_all_expenses', v_hash_valid);
  IF v_verified IS TRUE OR v_reason <> 'OTP_NOT_FOUND' THEN
    RAISE EXCEPTION 'TEST 16 FAILED: OTP reuse was not blocked (reason=%).', v_reason;
  END IF;

  -- --------------------------------------------------------------------------
  -- 17. Report Preference Ownership
  -- --------------------------------------------------------------------------
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_a::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  INSERT INTO public.report_preferences (user_id, enabled, frequency, delivery_day, delivery_time, timezone, recipient_email, report_format)
  VALUES (v_user_a, TRUE, 'monthly', 1, '09:00:00', 'Asia/Kolkata', 'alice.test@fintrace.local', 'pdf');

  -- Switch to User B: must see 0 rows of User A's report preferences
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', v_user_b::text, 'role', 'authenticated')::text, TRUE);
  EXECUTE 'SET LOCAL ROLE authenticated';

  SELECT COUNT(*) INTO v_count FROM public.report_preferences WHERE user_id = v_user_a;
  IF v_count <> 0 THEN
    RAISE EXCEPTION 'TEST 17 FAILED: User B read User A report_preferences.';
  END IF;

  RAISE NOTICE 'ALL FINTRACE PHASE 2 DATABASE TESTS PASSED.';
END;
$$;

ROLLBACK;
