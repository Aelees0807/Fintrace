-- ============================================================================
-- Migration 010: Phase 8 Financial Reports, Export Metadata & Automated Email Schedules
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Creates public.generated_reports for private on-demand & archived exports.
--   - Extends existing public.report_preferences (allows multiple schedules per user,
--     adds report_type, weekday, day_of_month, month_of_year, coverage_period).
--   - Extends existing public.report_logs with scheduled_for, email_provider_message_id,
--     retry_count, next_retry_at, generated_report_id, and Phase 8 report types.
--   - Strictly enforces RLS (user_id = auth.uid()).
-- ============================================================================

-- 1. Create public.generated_reports
CREATE TABLE IF NOT EXISTS public.generated_reports (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  report_type    TEXT NOT NULL DEFAULT 'complete',
  export_format  TEXT NOT NULL,
  period_preset  TEXT NOT NULL DEFAULT 'monthly',
  period_start   DATE NOT NULL,
  period_end     DATE NOT NULL,
  filters_json   JSONB NOT NULL DEFAULT '{}'::JSONB,
  file_name      TEXT NOT NULL,
  mime_type      TEXT NOT NULL,
  byte_size      INTEGER NOT NULL DEFAULT 0,
  row_count      INTEGER NOT NULL DEFAULT 0,
  summary_json   JSONB NOT NULL DEFAULT '{}'::JSONB,
  status         TEXT NOT NULL DEFAULT 'ready',
  error_message  TEXT,
  expires_at     TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '30 days'),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_gen_reports_type CHECK (report_type IN ('complete', 'expense', 'income', 'budget', 'recurring')),
  CONSTRAINT chk_gen_reports_format CHECK (export_format IN ('pdf', 'excel', 'csv')),
  CONSTRAINT chk_gen_reports_period CHECK (period_end >= period_start),
  CONSTRAINT chk_gen_reports_size CHECK (byte_size >= 0),
  CONSTRAINT chk_gen_reports_rows CHECK (row_count >= 0),
  CONSTRAINT chk_gen_reports_status CHECK (status IN ('ready', 'expired', 'failed'))
);

CREATE INDEX IF NOT EXISTS idx_generated_reports_user_created
  ON public.generated_reports (user_id, created_at DESC);

ALTER TABLE public.generated_reports ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.generated_reports FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.generated_reports TO authenticated;
GRANT ALL ON TABLE public.generated_reports TO service_role;

DROP POLICY IF EXISTS generated_reports_select_own ON public.generated_reports;
CREATE POLICY generated_reports_select_own ON public.generated_reports
  FOR SELECT TO authenticated USING (user_id = auth.uid());

DROP POLICY IF EXISTS generated_reports_insert_own ON public.generated_reports;
CREATE POLICY generated_reports_insert_own ON public.generated_reports
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS generated_reports_update_own ON public.generated_reports;
CREATE POLICY generated_reports_update_own ON public.generated_reports
  FOR UPDATE TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS generated_reports_delete_own ON public.generated_reports;
CREATE POLICY generated_reports_delete_own ON public.generated_reports
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- 2. Extend public.report_preferences to support flexible multi-schedule & calendar rules
ALTER TABLE public.report_preferences
  DROP CONSTRAINT IF EXISTS report_preferences_user_id_key;

ALTER TABLE public.report_preferences
  DROP CONSTRAINT IF EXISTS chk_report_prefs_delivery_day;

ALTER TABLE public.report_preferences
  ADD COLUMN IF NOT EXISTS report_type TEXT NOT NULL DEFAULT 'complete',
  ADD COLUMN IF NOT EXISTS weekday SMALLINT,
  ADD COLUMN IF NOT EXISTS day_of_month SMALLINT,
  ADD COLUMN IF NOT EXISTS month_of_year SMALLINT,
  ADD COLUMN IF NOT EXISTS coverage_period TEXT NOT NULL DEFAULT 'previous_period';

ALTER TABLE public.report_preferences
  DROP CONSTRAINT IF EXISTS chk_report_prefs_report_type,
  DROP CONSTRAINT IF EXISTS chk_report_prefs_weekday,
  DROP CONSTRAINT IF EXISTS chk_report_prefs_dom,
  DROP CONSTRAINT IF EXISTS chk_report_prefs_moy,
  DROP CONSTRAINT IF EXISTS chk_report_prefs_coverage;

ALTER TABLE public.report_preferences
  ADD CONSTRAINT chk_report_prefs_report_type CHECK (report_type IN ('complete', 'expense', 'income', 'budget', 'recurring')),
  ADD CONSTRAINT chk_report_prefs_weekday CHECK (weekday IS NULL OR weekday BETWEEN 1 AND 7),
  ADD CONSTRAINT chk_report_prefs_dom CHECK (day_of_month IS NULL OR day_of_month BETWEEN 1 AND 31),
  ADD CONSTRAINT chk_report_prefs_moy CHECK (month_of_year IS NULL OR month_of_year BETWEEN 1 AND 12),
  ADD CONSTRAINT chk_report_prefs_coverage CHECK (coverage_period IN ('previous_period', 'current_to_date'));

-- Allow up to 31 for monthly/yearly delivery_day compatibility with Phase 8 day_of_month
ALTER TABLE public.report_preferences
  ADD CONSTRAINT chk_report_prefs_delivery_day CHECK (
    (frequency = 'weekly' AND delivery_day BETWEEN 1 AND 7)
    OR
    (frequency IN ('monthly', 'yearly') AND delivery_day BETWEEN 1 AND 31)
  );

-- 3. Extend public.report_logs for scheduled delivery retries & provider tracking
ALTER TABLE public.report_logs
  DROP CONSTRAINT IF EXISTS chk_report_logs_type;

ALTER TABLE public.report_logs
  ADD COLUMN IF NOT EXISTS frequency TEXT,
  ADD COLUMN IF NOT EXISTS scheduled_for TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS email_provider_message_id TEXT,
  ADD COLUMN IF NOT EXISTS retry_count SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS next_retry_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS generated_report_id UUID REFERENCES public.generated_reports(id) ON DELETE SET NULL;

ALTER TABLE public.report_logs
  ADD CONSTRAINT chk_report_logs_type CHECK (
    report_type IN ('complete', 'expense', 'income', 'budget', 'recurring', 'weekly', 'monthly', 'yearly')
  );

CREATE INDEX IF NOT EXISTS idx_report_logs_retry_queue
  ON public.report_logs (status, next_retry_at)
  WHERE status = 'failed' AND next_retry_at IS NOT NULL;
