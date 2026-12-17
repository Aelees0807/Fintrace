-- ============================================================================
-- Migration 013: Phase 11 Financial Insights, Anomalies & Recommendations
-- Project: Fintrace (Follow Every Financial Move)
-- Notes:
--   - Creates public.financial_insights for persisting deduplicated, auditable
--     insights, anomalies, recommendations, and financial health history.
--   - Enforces strict RLS (user_id = auth.uid()), foreign keys, and compact
--     JSONB evidence (never duplicates full transaction histories).
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.financial_insights (
  id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id                 UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  insight_type            TEXT NOT NULL,
  dedup_key               TEXT NOT NULL,
  title                   TEXT NOT NULL,
  description             TEXT NOT NULL,
  evidence                JSONB NOT NULL DEFAULT '{}'::JSONB,
  priority                TEXT NOT NULL DEFAULT 'informational',
  confidence              NUMERIC(4, 2) NOT NULL DEFAULT 0.80,
  related_category_id     UUID REFERENCES public.categories(id) ON DELETE SET NULL,
  related_transaction_id  UUID REFERENCES public.transactions(id) ON DELETE SET NULL,
  related_budget_id       UUID REFERENCES public.budgets(id) ON DELETE SET NULL,
  action_url              TEXT,
  period_start            DATE NOT NULL,
  period_end              DATE NOT NULL,
  is_read                 BOOLEAN NOT NULL DEFAULT FALSE,
  read_at                 TIMESTAMPTZ,
  is_dismissed            BOOLEAN NOT NULL DEFAULT FALSE,
  dismissed_at            TIMESTAMPTZ,
  generated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_fin_insights_type CHECK (
    insight_type IN ('spending_pattern', 'anomaly', 'savings', 'recommendation', 'financial_health')
  ),
  CONSTRAINT chk_fin_insights_priority CHECK (
    priority IN ('informational', 'low', 'medium', 'high', 'critical')
  ),
  CONSTRAINT chk_fin_insights_confidence CHECK (confidence BETWEEN 0.00 AND 1.00),
  CONSTRAINT chk_fin_insights_period CHECK (period_end >= period_start),
  CONSTRAINT chk_fin_insights_title_len CHECK (char_length(trim(title)) BETWEEN 1 AND 200),
  CONSTRAINT chk_fin_insights_desc_len CHECK (char_length(trim(description)) BETWEEN 1 AND 1200)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_financial_insights_user_dedup
  ON public.financial_insights (user_id, dedup_key);

CREATE INDEX IF NOT EXISTS idx_financial_insights_user_active
  ON public.financial_insights (user_id, is_dismissed, generated_at DESC);

CREATE INDEX IF NOT EXISTS idx_financial_insights_user_type_period
  ON public.financial_insights (user_id, insight_type, period_start, period_end);

ALTER TABLE public.financial_insights ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.financial_insights FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.financial_insights TO authenticated;
GRANT ALL ON TABLE public.financial_insights TO service_role;

DROP POLICY IF EXISTS financial_insights_select_own ON public.financial_insights;
CREATE POLICY financial_insights_select_own
  ON public.financial_insights
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS financial_insights_insert_own ON public.financial_insights;
CREATE POLICY financial_insights_insert_own
  ON public.financial_insights
  FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS financial_insights_update_own ON public.financial_insights;
CREATE POLICY financial_insights_update_own
  ON public.financial_insights
  FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS financial_insights_delete_own ON public.financial_insights;
CREATE POLICY financial_insights_delete_own
  ON public.financial_insights
  FOR DELETE
  TO authenticated
  USING (user_id = auth.uid());
