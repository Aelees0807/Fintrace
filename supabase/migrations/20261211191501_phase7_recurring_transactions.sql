-- ============================================================================
-- Migration 009: Phase 7 Recurring Transactions, Occurrences, Reminders & Atomic RPC
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Creates recurring_transactions, recurring_occurrences, recurring_reminders.
--   - Links transactions.recurring_transaction_id with ON DELETE SET NULL so
--     cancelling or deleting a schedule NEVER deletes historical transactions.
--   - Enforces unique (recurring_transaction_id, scheduled_date) to make duplicate
--     generation impossible even under concurrent worker runs.
--   - Enforces full RLS (user_id = auth.uid()) on all recurring tables.
-- ============================================================================

-- 1. Add recurring_reminders_enabled preference to public.notification_preferences
ALTER TABLE public.notification_preferences
  ADD COLUMN IF NOT EXISTS recurring_reminders_enabled BOOLEAN NOT NULL DEFAULT TRUE;

-- 2. Create public.recurring_transactions
CREATE TABLE IF NOT EXISTS public.recurring_transactions (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id               UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  title                 TEXT NOT NULL,
  description           TEXT,
  notes                 TEXT,
  amount                NUMERIC(14, 2) NOT NULL,
  transaction_type      TEXT NOT NULL,
  category_id           UUID NOT NULL REFERENCES public.categories(id) ON DELETE RESTRICT,
  payment_method        TEXT NOT NULL,
  transaction_channel   TEXT NOT NULL,
  recurrence_frequency  TEXT NOT NULL,
  recurrence_interval   INTEGER NOT NULL DEFAULT 1,
  recurrence_unit       TEXT NOT NULL DEFAULT 'months',
  start_date            DATE NOT NULL,
  end_date              DATE,
  next_due_date         DATE,
  last_generated_date   DATE,
  generation_mode       TEXT NOT NULL DEFAULT 'auto',
  reminder_days_before  SMALLINT,
  status                TEXT NOT NULL DEFAULT 'active',
  timezone              TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_recurring_title_nonempty CHECK (char_length(trim(title)) BETWEEN 1 AND 120),
  CONSTRAINT chk_recurring_desc_len CHECK (description IS NULL OR char_length(description) <= 500),
  CONSTRAINT chk_recurring_notes_len CHECK (notes IS NULL OR char_length(notes) <= 2000),
  CONSTRAINT chk_recurring_amount_positive CHECK (amount > 0),
  CONSTRAINT chk_recurring_type CHECK (transaction_type IN ('income', 'expense')),
  CONSTRAINT chk_recurring_payment_method CHECK (
    payment_method IN ('upi', 'cash', 'debit_card', 'credit_card', 'net_banking', 'bank_transfer', 'other')
  ),
  CONSTRAINT chk_recurring_channel CHECK (transaction_channel IN ('online', 'offline')),
  CONSTRAINT chk_recurring_method_channel_consistency CHECK (
    (
      payment_method IN ('upi', 'net_banking', 'debit_card', 'credit_card', 'bank_transfer')
      AND transaction_channel = 'online'
    )
    OR (payment_method = 'cash' AND transaction_channel = 'offline')
    OR (payment_method = 'other' AND transaction_channel IN ('online', 'offline'))
  ),
  CONSTRAINT chk_recurring_frequency CHECK (
    recurrence_frequency IN ('daily', 'weekly', 'biweekly', 'monthly', 'quarterly', 'half_yearly', 'yearly', 'custom')
  ),
  CONSTRAINT chk_recurring_interval CHECK (recurrence_interval BETWEEN 1 AND 365),
  CONSTRAINT chk_recurring_unit CHECK (recurrence_unit IN ('days', 'weeks', 'months', 'years')),
  CONSTRAINT chk_recurring_date_range CHECK (end_date IS NULL OR end_date >= start_date),
  CONSTRAINT chk_recurring_generation_mode CHECK (generation_mode IN ('auto', 'manual')),
  CONSTRAINT chk_recurring_reminder_days CHECK (
    reminder_days_before IS NULL OR reminder_days_before IN (0, 1, 3, 7)
  ),
  CONSTRAINT chk_recurring_status CHECK (status IN ('active', 'paused', 'cancelled', 'completed'))
);

CREATE INDEX IF NOT EXISTS idx_recurring_user_status_due
  ON public.recurring_transactions (user_id, status, next_due_date);

CREATE INDEX IF NOT EXISTS idx_recurring_active_due_scan
  ON public.recurring_transactions (next_due_date, generation_mode)
  WHERE status = 'active' AND next_due_date IS NOT NULL;

DROP TRIGGER IF EXISTS trg_recurring_transactions_updated_at ON public.recurring_transactions;
CREATE TRIGGER trg_recurring_transactions_updated_at
  BEFORE UPDATE ON public.recurring_transactions
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_recurring_validate_category ON public.recurring_transactions;
CREATE TRIGGER trg_recurring_validate_category
  BEFORE INSERT OR UPDATE OF user_id, category_id, transaction_type
  ON public.recurring_transactions
  FOR EACH ROW EXECUTE FUNCTION public.validate_transaction_category_access();

-- 3. Link public.transactions -> recurring_transactions cleanly (preserving historical rows on delete)
ALTER TABLE public.transactions
  ADD COLUMN IF NOT EXISTS recurring_transaction_id UUID REFERENCES public.recurring_transactions(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_transactions_recurring_id
  ON public.transactions (recurring_transaction_id)
  WHERE recurring_transaction_id IS NOT NULL;

-- 4. Create public.recurring_occurrences with DB-level idempotency unique key
CREATE TABLE IF NOT EXISTS public.recurring_occurrences (
  id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recurring_transaction_id  UUID NOT NULL REFERENCES public.recurring_transactions(id) ON DELETE CASCADE,
  user_id                   UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  scheduled_date            DATE NOT NULL,
  transaction_id            UUID REFERENCES public.transactions(id) ON DELETE SET NULL,
  status                    TEXT NOT NULL DEFAULT 'pending',
  attempt_count             SMALLINT NOT NULL DEFAULT 0,
  error_message             TEXT,
  next_retry_at             TIMESTAMPTZ,
  processed_at              TIMESTAMPTZ,
  created_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_recurring_occ_status CHECK (status IN ('pending', 'generated', 'skipped', 'failed')),
  CONSTRAINT chk_recurring_occ_attempts CHECK (attempt_count >= 0),
  CONSTRAINT chk_recurring_occ_error_len CHECK (error_message IS NULL OR char_length(error_message) <= 500),
  CONSTRAINT uq_recurring_occurrence_schedule_date UNIQUE (recurring_transaction_id, scheduled_date)
);

CREATE INDEX IF NOT EXISTS idx_recurring_occ_user_sched
  ON public.recurring_occurrences (user_id, scheduled_date DESC, status);

CREATE INDEX IF NOT EXISTS idx_recurring_occ_retry_queue
  ON public.recurring_occurrences (status, next_retry_at)
  WHERE status = 'failed' AND next_retry_at IS NOT NULL;

DROP TRIGGER IF EXISTS trg_recurring_occurrences_updated_at ON public.recurring_occurrences;
CREATE TRIGGER trg_recurring_occurrences_updated_at
  BEFORE UPDATE ON public.recurring_occurrences
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 5. Create public.recurring_reminders (deduplicated per schedule, scheduled_date, days_before)
CREATE TABLE IF NOT EXISTS public.recurring_reminders (
  id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id                   UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  recurring_transaction_id  UUID NOT NULL REFERENCES public.recurring_transactions(id) ON DELETE CASCADE,
  scheduled_date            DATE NOT NULL,
  days_before               SMALLINT NOT NULL,
  title                     TEXT NOT NULL,
  message                   TEXT NOT NULL,
  is_read                   BOOLEAN NOT NULL DEFAULT FALSE,
  read_at                   TIMESTAMPTZ,
  created_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_recurring_rem_days CHECK (days_before IN (0, 1, 3, 7)),
  CONSTRAINT uq_recurring_reminder_unique UNIQUE (recurring_transaction_id, scheduled_date, days_before)
);

CREATE INDEX IF NOT EXISTS idx_recurring_rem_user_read
  ON public.recurring_reminders (user_id, is_read, created_at DESC);

DROP TRIGGER IF EXISTS trg_recurring_reminders_updated_at ON public.recurring_reminders;
CREATE TRIGGER trg_recurring_reminders_updated_at
  BEFORE UPDATE ON public.recurring_reminders
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 6. Enable RLS & least-privilege grants
ALTER TABLE public.recurring_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recurring_occurrences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recurring_reminders ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.recurring_transactions FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.recurring_occurrences FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.recurring_reminders FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.recurring_transactions TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.recurring_occurrences TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.recurring_reminders TO authenticated;

GRANT ALL ON TABLE
  public.recurring_transactions,
  public.recurring_occurrences,
  public.recurring_reminders
TO service_role;

-- Policies for recurring_transactions
DROP POLICY IF EXISTS recurring_txn_select_own ON public.recurring_transactions;
CREATE POLICY recurring_txn_select_own ON public.recurring_transactions
  FOR SELECT TO authenticated USING (user_id = auth.uid());

DROP POLICY IF EXISTS recurring_txn_insert_own ON public.recurring_transactions;
CREATE POLICY recurring_txn_insert_own ON public.recurring_transactions
  FOR INSERT TO authenticated
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1 FROM public.categories c
      WHERE c.id = category_id
        AND (c.is_default = TRUE OR c.user_id = auth.uid())
        AND (c.type = 'both' OR c.type = transaction_type)
    )
  );

DROP POLICY IF EXISTS recurring_txn_update_own ON public.recurring_transactions;
CREATE POLICY recurring_txn_update_own ON public.recurring_transactions
  FOR UPDATE TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1 FROM public.categories c
      WHERE c.id = category_id
        AND (c.is_default = TRUE OR c.user_id = auth.uid())
        AND (c.type = 'both' OR c.type = transaction_type)
    )
  );

DROP POLICY IF EXISTS recurring_txn_delete_own ON public.recurring_transactions;
CREATE POLICY recurring_txn_delete_own ON public.recurring_transactions
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- Policies for recurring_occurrences
DROP POLICY IF EXISTS recurring_occ_select_own ON public.recurring_occurrences;
CREATE POLICY recurring_occ_select_own ON public.recurring_occurrences
  FOR SELECT TO authenticated USING (user_id = auth.uid());

DROP POLICY IF EXISTS recurring_occ_insert_own ON public.recurring_occurrences;
CREATE POLICY recurring_occ_insert_own ON public.recurring_occurrences
  FOR INSERT TO authenticated
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1 FROM public.recurring_transactions r
      WHERE r.id = recurring_transaction_id AND r.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS recurring_occ_update_own ON public.recurring_occurrences;
CREATE POLICY recurring_occ_update_own ON public.recurring_occurrences
  FOR UPDATE TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS recurring_occ_delete_own ON public.recurring_occurrences;
CREATE POLICY recurring_occ_delete_own ON public.recurring_occurrences
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- Policies for recurring_reminders
DROP POLICY IF EXISTS recurring_rem_select_own ON public.recurring_reminders;
CREATE POLICY recurring_rem_select_own ON public.recurring_reminders
  FOR SELECT TO authenticated USING (user_id = auth.uid());

DROP POLICY IF EXISTS recurring_rem_insert_own ON public.recurring_reminders;
CREATE POLICY recurring_rem_insert_own ON public.recurring_reminders
  FOR INSERT TO authenticated
  WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
      SELECT 1 FROM public.recurring_transactions r
      WHERE r.id = recurring_transaction_id AND r.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS recurring_rem_update_own ON public.recurring_reminders;
CREATE POLICY recurring_rem_update_own ON public.recurring_reminders
  FOR UPDATE TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS recurring_rem_delete_own ON public.recurring_reminders;
CREATE POLICY recurring_rem_delete_own ON public.recurring_reminders
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- 7. Atomic transaction generator RPC (row lock + idempotent occurrence + transaction + schedule advance)
CREATE OR REPLACE FUNCTION public.execute_recurring_occurrence(
  p_recurring_id UUID,
  p_scheduled_date DATE,
  p_next_due_date DATE,
  p_next_status TEXT DEFAULT 'active',
  p_override_title TEXT DEFAULT NULL,
  p_override_amount NUMERIC(14, 2) DEFAULT NULL,
  p_override_category_id UUID DEFAULT NULL,
  p_override_txn_date DATE DEFAULT NULL
)
RETURNS TABLE (
  created BOOLEAN,
  occurrence_id UUID,
  transaction_id UUID
)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_sched RECORD;
  v_occ RECORD;
  v_occ_exists BOOLEAN := FALSE;
  v_txn_id UUID;
  v_occ_id UUID;
  v_eff_title TEXT;
  v_eff_amt NUMERIC(14, 2);
  v_eff_cat UUID;
  v_eff_date DATE;
BEGIN
  SELECT *
  INTO v_sched
  FROM public.recurring_transactions r
  WHERE r.id = p_recurring_id
  FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Recurring schedule % not found.', p_recurring_id
      USING ERRCODE = 'P0002';
  END IF;

  SELECT *
  INTO v_occ
  FROM public.recurring_occurrences o
  WHERE o.recurring_transaction_id = p_recurring_id
    AND o.scheduled_date = p_scheduled_date
  FOR UPDATE;

  v_occ_exists := FOUND;
  IF v_occ_exists AND v_occ.status IN ('generated', 'skipped') THEN
    RETURN QUERY SELECT FALSE, v_occ.id, v_occ.transaction_id;
    RETURN;
  END IF;

  v_eff_title := COALESCE(NULLIF(TRIM(p_override_title), ''), v_sched.title);
  v_eff_amt := COALESCE(p_override_amount, v_sched.amount);
  v_eff_cat := COALESCE(p_override_category_id, v_sched.category_id);
  v_eff_date := COALESCE(p_override_txn_date, p_scheduled_date);

  INSERT INTO public.transactions (
    user_id,
    category_id,
    recurring_transaction_id,
    title,
    description,
    amount,
    transaction_type,
    transaction_date,
    payment_method,
    transaction_channel,
    notes
  )
  VALUES (
    v_sched.user_id,
    v_eff_cat,
    v_sched.id,
    v_eff_title,
    v_sched.description,
    v_eff_amt,
    v_sched.transaction_type,
    v_eff_date,
    v_sched.payment_method,
    v_sched.transaction_channel,
    v_sched.notes
  )
  RETURNING id INTO v_txn_id;

  IF v_occ_exists THEN
    UPDATE public.recurring_occurrences
    SET
      transaction_id = v_txn_id,
      status = 'generated',
      error_message = NULL,
      next_retry_at = NULL,
      processed_at = NOW()
    WHERE id = v_occ.id
    RETURNING id INTO v_occ_id;
  ELSE
    INSERT INTO public.recurring_occurrences (
      recurring_transaction_id,
      user_id,
      scheduled_date,
      transaction_id,
      status,
      processed_at
    )
    VALUES (
      v_sched.id,
      v_sched.user_id,
      p_scheduled_date,
      v_txn_id,
      'generated',
      NOW()
    )
    RETURNING id INTO v_occ_id;
  END IF;

  UPDATE public.recurring_transactions
  SET
    last_generated_date = p_scheduled_date,
    next_due_date = p_next_due_date,
    status = p_next_status
  WHERE id = v_sched.id;

  RETURN QUERY SELECT TRUE, v_occ_id, v_txn_id;
END;
$$;

REVOKE ALL ON FUNCTION public.execute_recurring_occurrence(UUID, DATE, DATE, TEXT, TEXT, NUMERIC, UUID, DATE) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.execute_recurring_occurrence(UUID, DATE, DATE, TEXT, TEXT, NUMERIC, UUID, DATE) TO authenticated, service_role;
