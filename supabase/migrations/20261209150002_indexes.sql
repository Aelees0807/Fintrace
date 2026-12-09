-- ============================================================================
-- Migration 002: Database Indexes & Uniqueness Constraints
-- Project: Fintrace
-- Notes:
--   - Supports user-scoped transaction history, date-range queries, analytics,
--     payment-method/channel breakdowns, duplicate-category prevention,
--     active OTP lookups, and scheduled report polling.
-- ============================================================================

-- profiles
CREATE INDEX IF NOT EXISTS idx_profiles_email
  ON public.profiles (email);

-- categories: prevent duplicate category names per user & type (case-insensitive)
CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_default_name_type
  ON public.categories (LOWER(trim(name)), type)
  WHERE user_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_user_name_type
  ON public.categories (user_id, LOWER(trim(name)), type)
  WHERE user_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_categories_user_id
  ON public.categories (user_id);

-- transactions: core single-column & composite query indexes
CREATE INDEX IF NOT EXISTS idx_transactions_user_id
  ON public.transactions (user_id);

CREATE INDEX IF NOT EXISTS idx_transactions_transaction_date
  ON public.transactions (transaction_date);

CREATE INDEX IF NOT EXISTS idx_transactions_category_id
  ON public.transactions (category_id);

CREATE INDEX IF NOT EXISTS idx_transactions_transaction_type
  ON public.transactions (transaction_type);

CREATE INDEX IF NOT EXISTS idx_transactions_payment_method
  ON public.transactions (payment_method);

CREATE INDEX IF NOT EXISTS idx_transactions_transaction_channel
  ON public.transactions (transaction_channel);

-- Composite indexes for primary dashboard, pagination, and analytics workloads
CREATE INDEX IF NOT EXISTS idx_transactions_user_date_desc
  ON public.transactions (user_id, transaction_date DESC, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_transactions_user_type_date
  ON public.transactions (user_id, transaction_type, transaction_date DESC);

CREATE INDEX IF NOT EXISTS idx_transactions_user_category_date
  ON public.transactions (user_id, category_id, transaction_date DESC);

CREATE INDEX IF NOT EXISTS idx_transactions_user_method_channel
  ON public.transactions (user_id, payment_method, transaction_channel);

-- budgets
CREATE INDEX IF NOT EXISTS idx_budgets_user_id
  ON public.budgets (user_id);

CREATE INDEX IF NOT EXISTS idx_budgets_user_dates
  ON public.budgets (user_id, start_date, end_date);

-- Prevent overlapping identical overall or category budgets for the exact same period window
CREATE UNIQUE INDEX IF NOT EXISTS uq_budgets_user_overall_window
  ON public.budgets (user_id, period, start_date, end_date)
  WHERE category_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_budgets_user_category_window
  ON public.budgets (user_id, category_id, period, start_date, end_date)
  WHERE category_id IS NOT NULL;

-- otp_verifications: active challenge lookup
CREATE INDEX IF NOT EXISTS idx_otp_active_user_purpose
  ON public.otp_verifications (user_id, purpose, created_at DESC)
  WHERE consumed_at IS NULL;

-- report_preferences
CREATE INDEX IF NOT EXISTS idx_report_preferences_user_id
  ON public.report_preferences (user_id);

CREATE INDEX IF NOT EXISTS idx_report_preferences_due_schedule
  ON public.report_preferences (next_run_at)
  WHERE enabled = TRUE AND next_run_at IS NOT NULL;

-- report_logs
CREATE INDEX IF NOT EXISTS idx_report_logs_user_id
  ON public.report_logs (user_id);

CREATE INDEX IF NOT EXISTS idx_report_logs_user_created_desc
  ON public.report_logs (user_id, created_at DESC);
