-- ============================================================================
-- Migration 001: Initial Schema Tables & Integrity Constraints
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Tables are created in strict foreign-key dependency order.
--   - Financial amounts use NUMERIC(14,2) exclusively (never FLOAT/DOUBLE).
--   - Payment method -> transaction channel consistency is enforced at DB level.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- 1. profiles (1:1 extension of auth.users)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.profiles (
  id           UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  full_name    TEXT NOT NULL DEFAULT '',
  email        TEXT NOT NULL,
  avatar_url   TEXT,
  currency     TEXT NOT NULL DEFAULT 'INR',
  date_format  TEXT NOT NULL DEFAULT 'DD MMM YYYY',
  timezone     TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_profiles_email_format CHECK (position('@' IN email) > 1),
  CONSTRAINT chk_profiles_currency_iso CHECK (currency ~ '^[A-Z]{3}$'),
  CONSTRAINT chk_profiles_date_format CHECK (
    date_format IN ('DD MMM YYYY', 'DD/MM/YYYY', 'MM/DD/YYYY', 'YYYY-MM-DD')
  ),
  CONSTRAINT chk_profiles_full_name_len CHECK (char_length(full_name) <= 120)
);

-- ----------------------------------------------------------------------------
-- 2. categories (global defaults + user custom categories)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.categories (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID REFERENCES public.profiles(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  icon        TEXT NOT NULL DEFAULT 'circle-dot',
  color       TEXT NOT NULL DEFAULT '#64748B',
  type        TEXT NOT NULL DEFAULT 'expense',
  is_default  BOOLEAN NOT NULL DEFAULT FALSE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_categories_name_nonempty CHECK (char_length(trim(name)) BETWEEN 1 AND 60),
  CONSTRAINT chk_categories_type CHECK (type IN ('income', 'expense', 'both')),
  CONSTRAINT chk_categories_color_hex CHECK (color ~ '^#[0-9A-Fa-f]{6}$'),
  CONSTRAINT chk_categories_default_ownership CHECK (
    (is_default = TRUE AND user_id IS NULL)
    OR
    (is_default = FALSE AND user_id IS NOT NULL)
  )
);

-- ----------------------------------------------------------------------------
-- 3. transactions (core income & expense ledger)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.transactions (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id              UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  category_id          UUID NOT NULL REFERENCES public.categories(id) ON DELETE RESTRICT,
  title                TEXT NOT NULL,
  description          TEXT,
  amount               NUMERIC(14, 2) NOT NULL,
  transaction_type     TEXT NOT NULL,
  transaction_date     DATE NOT NULL,
  payment_method       TEXT NOT NULL,
  transaction_channel  TEXT NOT NULL,
  notes                TEXT,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_transactions_title_nonempty CHECK (char_length(trim(title)) BETWEEN 1 AND 120),
  CONSTRAINT chk_transactions_desc_len CHECK (description IS NULL OR char_length(description) <= 500),
  CONSTRAINT chk_transactions_notes_len CHECK (notes IS NULL OR char_length(notes) <= 2000),
  CONSTRAINT chk_transactions_amount_positive CHECK (amount > 0),
  CONSTRAINT chk_transactions_type CHECK (transaction_type IN ('income', 'expense')),
  CONSTRAINT chk_transactions_payment_method CHECK (
    payment_method IN (
      'upi',
      'cash',
      'debit_card',
      'credit_card',
      'net_banking',
      'bank_transfer',
      'other'
    )
  ),
  CONSTRAINT chk_transactions_channel CHECK (transaction_channel IN ('online', 'offline')),

  -- Mandatory DB-level Payment Method <-> Channel Consistency Rule:
  -- Predefined digital methods -> online; Cash -> offline; Other -> online or offline.
  CONSTRAINT chk_transactions_method_channel_consistency CHECK (
    (
      payment_method IN ('upi', 'net_banking', 'debit_card', 'credit_card', 'bank_transfer')
      AND transaction_channel = 'online'
    )
    OR
    (
      payment_method = 'cash'
      AND transaction_channel = 'offline'
    )
    OR
    (
      payment_method = 'other'
      AND transaction_channel IN ('online', 'offline')
    )
  )
);

-- ----------------------------------------------------------------------------
-- 4. budgets (planned spending limits; preserved on expense resets)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.budgets (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  category_id  UUID REFERENCES public.categories(id) ON DELETE CASCADE,
  amount       NUMERIC(14, 2) NOT NULL,
  period       TEXT NOT NULL DEFAULT 'monthly',
  start_date   DATE NOT NULL,
  end_date     DATE NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_budgets_amount_positive CHECK (amount > 0),
  CONSTRAINT chk_budgets_period CHECK (period IN ('weekly', 'monthly', 'yearly', 'custom')),
  CONSTRAINT chk_budgets_date_range CHECK (end_date >= start_date)
);

-- ----------------------------------------------------------------------------
-- 5. otp_verifications (hashed single-use OTPs for destructive workflows)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.otp_verifications (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  otp_hash      CHAR(64) NOT NULL,
  purpose       TEXT NOT NULL,
  expires_at    TIMESTAMPTZ NOT NULL,
  attempts      SMALLINT NOT NULL DEFAULT 0,
  max_attempts  SMALLINT NOT NULL DEFAULT 5,
  consumed_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_otp_hash_hex CHECK (otp_hash ~ '^[0-9A-Fa-f]{64}$'),
  CONSTRAINT chk_otp_purpose CHECK (purpose IN ('delete_all_expenses')),
  CONSTRAINT chk_otp_attempts_nonneg CHECK (attempts >= 0),
  CONSTRAINT chk_otp_max_attempts CHECK (max_attempts BETWEEN 1 AND 10),
  CONSTRAINT chk_otp_expiry_after_create CHECK (expires_at > created_at)
);

-- ----------------------------------------------------------------------------
-- 6. report_preferences (automated email report schedule settings)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.report_preferences (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          UUID NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
  enabled          BOOLEAN NOT NULL DEFAULT FALSE,
  frequency        TEXT NOT NULL DEFAULT 'monthly',
  delivery_day     SMALLINT NOT NULL DEFAULT 1,
  delivery_time    TIME NOT NULL DEFAULT '09:00:00',
  timezone         TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  recipient_email  TEXT NOT NULL,
  report_format    TEXT NOT NULL DEFAULT 'pdf',
  next_run_at      TIMESTAMPTZ,
  last_run_at      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_report_prefs_frequency CHECK (frequency IN ('weekly', 'monthly', 'yearly')),
  CONSTRAINT chk_report_prefs_format CHECK (report_format IN ('pdf', 'csv', 'excel')),
  CONSTRAINT chk_report_prefs_email CHECK (position('@' IN recipient_email) > 1),
  CONSTRAINT chk_report_prefs_delivery_day CHECK (
    (frequency = 'weekly' AND delivery_day BETWEEN 1 AND 7)
    OR
    (frequency IN ('monthly', 'yearly') AND delivery_day BETWEEN 1 AND 28)
  )
);

-- ----------------------------------------------------------------------------
-- 7. report_logs (report generation & delivery history + idempotency)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.report_logs (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id               UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  report_preference_id  UUID REFERENCES public.report_preferences(id) ON DELETE SET NULL,
  report_type           TEXT NOT NULL,
  report_format         TEXT NOT NULL DEFAULT 'pdf',
  period_start          DATE NOT NULL,
  period_end            DATE NOT NULL,
  status                TEXT NOT NULL DEFAULT 'pending',
  recipient_email       TEXT NOT NULL,
  generated_at          TIMESTAMPTZ,
  sent_at               TIMESTAMPTZ,
  error_message         TEXT,
  idempotency_key       TEXT NOT NULL UNIQUE,
  created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_report_logs_type CHECK (report_type IN ('weekly', 'monthly', 'yearly')),
  CONSTRAINT chk_report_logs_format CHECK (report_format IN ('pdf', 'csv', 'excel')),
  CONSTRAINT chk_report_logs_status CHECK (status IN ('pending', 'generated', 'sent', 'failed')),
  CONSTRAINT chk_report_logs_period CHECK (period_end >= period_start),
  CONSTRAINT chk_report_logs_email CHECK (position('@' IN recipient_email) > 1),
  CONSTRAINT chk_report_logs_error_len CHECK (error_message IS NULL OR char_length(error_message) <= 500)
);

-- ----------------------------------------------------------------------------
-- 8. notification_preferences (user-specific notification toggles)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.notification_preferences (
  id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id                 UUID NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
  email_notifications     BOOLEAN NOT NULL DEFAULT TRUE,
  report_notifications    BOOLEAN NOT NULL DEFAULT TRUE,
  security_notifications  BOOLEAN NOT NULL DEFAULT TRUE,
  created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
