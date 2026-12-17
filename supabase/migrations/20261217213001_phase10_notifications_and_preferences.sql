-- ============================================================================
-- Migration 012: Phase 10 Centralized Notifications, Preferences & Delivery Logs
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Extends existing public.notification_preferences cleanly while preserving
--     Phase 6 (budget_alerts_enabled) and Phase 7 (recurring_reminders_enabled).
--   - Creates centralized public.notifications table across all 5 categories:
--     transactions, budgets, reminders, reports, security.
--   - Creates public.notification_delivery_logs for Resend tracking, quiet-hours
--     deferral, retry backoff, and duplicate prevention.
--   - Enables RLS, least-privilege grants, and Supabase Realtime publication.
-- ============================================================================

-- 1. Extend public.notification_preferences with Phase 10 granular controls
ALTER TABLE public.notification_preferences
  ADD COLUMN IF NOT EXISTS in_app_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS transaction_notifications BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS budget_alerts BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS recurring_reminders BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS optional_activity_notifications BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS email_budget_alerts BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS email_recurring_reminders BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS email_report_notifications BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS email_security_events BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS reminder_days_before SMALLINT[] NOT NULL DEFAULT ARRAY[0, 1, 3]::SMALLINT[],
  ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  ADD COLUMN IF NOT EXISTS preferred_language TEXT NOT NULL DEFAULT 'en',
  ADD COLUMN IF NOT EXISTS quiet_hours_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS quiet_hours_start TIME DEFAULT '22:00:00',
  ADD COLUMN IF NOT EXISTS quiet_hours_end TIME DEFAULT '07:00:00',
  ADD COLUMN IF NOT EXISTS retention_days SMALLINT NOT NULL DEFAULT 90;

-- Backfill new boolean aliases from any existing Phase 6/7 toggles
UPDATE public.notification_preferences
SET
  budget_alerts = COALESCE(budget_alerts_enabled, TRUE),
  recurring_reminders = COALESCE(recurring_reminders_enabled, TRUE)
WHERE budget_alerts IS DISTINCT FROM budget_alerts_enabled
   OR recurring_reminders IS DISTINCT FROM recurring_reminders_enabled;

ALTER TABLE public.notification_preferences
  DROP CONSTRAINT IF EXISTS chk_notif_prefs_retention_days;

ALTER TABLE public.notification_preferences
  ADD CONSTRAINT chk_notif_prefs_retention_days
  CHECK (retention_days IN (30, 60, 90, 180, 365));

ALTER TABLE public.notification_preferences
  DROP CONSTRAINT IF EXISTS chk_notif_prefs_language;

ALTER TABLE public.notification_preferences
  ADD CONSTRAINT chk_notif_prefs_language
  CHECK (preferred_language IN ('en', 'hi', 'gu', 'ta', 'mr'));

ALTER TABLE public.notification_preferences
  DROP CONSTRAINT IF EXISTS chk_notif_prefs_reminder_days;

ALTER TABLE public.notification_preferences
  ADD CONSTRAINT chk_notif_prefs_reminder_days
  CHECK (reminder_days_before <@ ARRAY[0, 1, 3, 7]::SMALLINT[]);

-- Keep Phase 6/7 alias columns synchronized with Phase 10 fields on every write
CREATE OR REPLACE FUNCTION public.sync_notification_preference_aliases()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.budget_alerts_enabled IS DISTINCT FROM TRUE AND NEW.budget_alerts IS TRUE THEN
      NEW.budget_alerts := NEW.budget_alerts_enabled;
    ELSE
      NEW.budget_alerts_enabled := NEW.budget_alerts;
    END IF;
    IF NEW.recurring_reminders_enabled IS DISTINCT FROM TRUE AND NEW.recurring_reminders IS TRUE THEN
      NEW.recurring_reminders := NEW.recurring_reminders_enabled;
    ELSE
      NEW.recurring_reminders_enabled := NEW.recurring_reminders;
    END IF;
  ELSE
    IF NEW.budget_alerts IS DISTINCT FROM OLD.budget_alerts THEN
      NEW.budget_alerts_enabled := NEW.budget_alerts;
    ELSIF NEW.budget_alerts_enabled IS DISTINCT FROM OLD.budget_alerts_enabled THEN
      NEW.budget_alerts := NEW.budget_alerts_enabled;
    END IF;

    IF NEW.recurring_reminders IS DISTINCT FROM OLD.recurring_reminders THEN
      NEW.recurring_reminders_enabled := NEW.recurring_reminders;
    ELSIF NEW.recurring_reminders_enabled IS DISTINCT FROM OLD.recurring_reminders_enabled THEN
      NEW.recurring_reminders := NEW.recurring_reminders_enabled;
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_notif_prefs_sync_aliases ON public.notification_preferences;
CREATE TRIGGER trg_notif_prefs_sync_aliases
  BEFORE INSERT OR UPDATE ON public.notification_preferences
  FOR EACH ROW EXECUTE FUNCTION public.sync_notification_preference_aliases();

-- 2. Create centralized public.notifications table
CREATE TABLE IF NOT EXISTS public.notifications (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id              UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  title                TEXT NOT NULL,
  message              TEXT NOT NULL,
  category             TEXT NOT NULL,
  priority             TEXT NOT NULL DEFAULT 'informational',
  event_type           TEXT,
  related_entity_type  TEXT,
  related_entity_id    UUID,
  action_url           TEXT,
  metadata_json        JSONB NOT NULL DEFAULT '{}'::JSONB,
  idempotency_key      TEXT,
  is_read              BOOLEAN NOT NULL DEFAULT FALSE,
  read_at              TIMESTAMPTZ,
  expires_at           TIMESTAMPTZ,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_notifications_title_len CHECK (char_length(trim(title)) BETWEEN 1 AND 160),
  CONSTRAINT chk_notifications_message_len CHECK (char_length(trim(message)) BETWEEN 1 AND 1000),
  CONSTRAINT chk_notifications_category CHECK (
    category IN ('transactions', 'budgets', 'reminders', 'reports', 'security')
  ),
  CONSTRAINT chk_notifications_priority CHECK (
    priority IN ('informational', 'success', 'warning', 'critical')
  ),
  CONSTRAINT chk_notifications_related_entity CHECK (
    related_entity_type IS NULL OR related_entity_type IN (
      'transaction', 'budget', 'recurring_transaction', 'report', 'backup', 'security', 'category'
    )
  )
);

CREATE INDEX IF NOT EXISTS idx_notifications_user_created
  ON public.notifications (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_user_unread
  ON public.notifications (user_id, is_read, created_at DESC)
  WHERE is_read = FALSE;

CREATE INDEX IF NOT EXISTS idx_notifications_user_category
  ON public.notifications (user_id, category, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_expires_at
  ON public.notifications (expires_at)
  WHERE expires_at IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_idempotency
  ON public.notifications (idempotency_key)
  WHERE idempotency_key IS NOT NULL;

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.notifications FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.notifications TO authenticated;
GRANT ALL ON TABLE public.notifications TO service_role;

DROP POLICY IF EXISTS notifications_select_own ON public.notifications;
CREATE POLICY notifications_select_own
  ON public.notifications
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS notifications_insert_own ON public.notifications;
CREATE POLICY notifications_insert_own
  ON public.notifications
  FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS notifications_update_own ON public.notifications;
CREATE POLICY notifications_update_own
  ON public.notifications
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS notifications_delete_own ON public.notifications;
CREATE POLICY notifications_delete_own
  ON public.notifications
  FOR DELETE
  TO authenticated
  USING (user_id = auth.uid());

-- Enable Supabase Realtime changes safely on public.notifications
ALTER TABLE public.notifications REPLICA IDENTITY FULL;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'supabase_realtime') THEN
    BEGIN
      ALTER PUBLICATION supabase_realtime ADD TABLE public.notifications;
    EXCEPTION
      WHEN duplicate_object THEN NULL;
    END;
  END IF;
END
$$;

-- 3. Create public.notification_delivery_logs for delivery tracking, quiet-hours & retries
CREATE TABLE IF NOT EXISTS public.notification_delivery_logs (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  notification_id      UUID NOT NULL REFERENCES public.notifications(id) ON DELETE CASCADE,
  user_id              UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  channel              TEXT NOT NULL,
  status               TEXT NOT NULL DEFAULT 'pending',
  provider_message_id  TEXT,
  error_message        TEXT,
  retry_count          SMALLINT NOT NULL DEFAULT 0,
  next_retry_at        TIMESTAMPTZ,
  idempotency_key      TEXT UNIQUE,
  sent_at              TIMESTAMPTZ,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_notif_delivery_channel CHECK (channel IN ('in_app', 'email')),
  CONSTRAINT chk_notif_delivery_status CHECK (status IN ('pending', 'sent', 'failed', 'deferred', 'skipped')),
  CONSTRAINT chk_notif_delivery_retry_nonneg CHECK (retry_count >= 0),
  CONSTRAINT chk_notif_delivery_err_len CHECK (error_message IS NULL OR char_length(error_message) <= 500)
);

CREATE INDEX IF NOT EXISTS idx_notif_delivery_user_created
  ON public.notification_delivery_logs (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notif_delivery_due_queue
  ON public.notification_delivery_logs (status, next_retry_at)
  WHERE status IN ('pending', 'deferred', 'failed');

CREATE INDEX IF NOT EXISTS idx_notif_delivery_notification
  ON public.notification_delivery_logs (notification_id);

ALTER TABLE public.notification_delivery_logs ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.notification_delivery_logs FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.notification_delivery_logs TO authenticated;
GRANT ALL ON TABLE public.notification_delivery_logs TO service_role;

DROP POLICY IF EXISTS notif_delivery_select_own ON public.notification_delivery_logs;
CREATE POLICY notif_delivery_select_own
  ON public.notification_delivery_logs
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS notif_delivery_deny_insert ON public.notification_delivery_logs;
CREATE POLICY notif_delivery_deny_insert
  ON public.notification_delivery_logs
  FOR INSERT
  TO authenticated
  WITH CHECK (FALSE);

DROP POLICY IF EXISTS notif_delivery_deny_update ON public.notification_delivery_logs;
CREATE POLICY notif_delivery_deny_update
  ON public.notification_delivery_logs
  FOR UPDATE
  TO authenticated
  USING (FALSE)
  WITH CHECK (FALSE);

DROP POLICY IF EXISTS notif_delivery_deny_delete ON public.notification_delivery_logs;
CREATE POLICY notif_delivery_deny_delete
  ON public.notification_delivery_logs
  FOR DELETE
  TO authenticated
  USING (FALSE);
