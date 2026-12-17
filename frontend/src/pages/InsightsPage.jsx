import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lightbulb, RefreshCw } from 'lucide-react';
import { Button, EmptyState, PageHeader } from '../components/common';
import { DateRangeFilter } from '../components/dashboard/DateRangeFilter';
import { SpendingPatternCard } from '../components/insights/SpendingPatternCard';
import { AnomalyAlert } from '../components/insights/AnomalyAlert';
import { SavingsInsightCard } from '../components/insights/SavingsInsightCard';
import { RecommendationCard } from '../components/insights/RecommendationCard';
import { FinancialHealthCard } from '../components/insights/FinancialHealthCard';
import { InsightHistory } from '../components/insights/InsightHistory';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import { insightsService } from '../services/insightsService';
import { validateCustomDateRange } from '../services/analyticsService';

function getTodayIso() {
  return new Date().toISOString().slice(0, 10);
}

export function InsightsPage() {
  const navigate = useNavigate();
  const { preferences, dataVersion } = useFinance();
  const { addToast } = useToast();
  const todayIso = getTodayIso();

  const [period, setPeriod] = useState('this_month');
  const [customStartDate, setCustomStartDate] = useState(todayIso.slice(0, 8) + '01');
  const [customEndDate, setCustomEndDate] = useState(todayIso);
  const [customRangeError, setCustomRangeError] = useState('');

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const loadInsights = useCallback(async () => {
    if (period === 'custom') {
      const err = validateCustomDateRange(customStartDate, customEndDate, todayIso);
      if (err) {
        setCustomRangeError(err);
        return;
      }
      setCustomRangeError('');
    } else {
      setCustomRangeError('');
    }

    setLoading(true);
    setErrorMsg('');
    try {
      const filters =
        period === 'custom'
          ? { period: 'custom', startDate: customStartDate, endDate: customEndDate }
          : { period };
      const res = await insightsService.getOverview(filters);
      setData(res);
    } catch (err) {
      setErrorMsg(err.message || 'Unable to load financial intelligence insights.');
    } finally {
      setLoading(false);
    }
  }, [period, customStartDate, customEndDate, todayIso]);

  useEffect(() => {
    loadInsights();
  }, [loadInsights, dataVersion]);

  const handleMarkRead = async (insightId) => {
    setData((prev) =>
      prev
        ? {
            ...prev,
            history: (prev.history || []).map((it) => (it.id === insightId ? { ...it, is_read: true } : it)),
          }
        : prev
    );
    try {
      await insightsService.markRead(insightId);
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: err.message });
      loadInsights();
    }
  };

  const handleDismiss = async (insightId) => {
    setData((prev) =>
      prev
        ? {
            ...prev,
            history: (prev.history || []).filter((it) => it.id !== insightId),
          }
        : prev
    );
    try {
      await insightsService.dismiss(insightId);
      addToast({ type: 'success', title: 'Insight dismissed', message: 'Hidden from active insight history.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Dismiss failed', message: err.message });
      loadInsights();
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Insights & Recommendations"
        description="Evidence-based spending patterns, anomaly detection, savings analysis, and deterministic recommendations from your ledger."
        actions={
          <Button variant="secondary" size="sm" onClick={loadInsights} disabled={loading}>
            <RefreshCw size={14} /> Refresh Analysis
          </Button>
        }
      />

      <DateRangeFilter
        period={period}
        onSelectPeriod={setPeriod}
        customStartDate={customStartDate}
        onCustomStartChange={setCustomStartDate}
        customEndDate={customEndDate}
        onCustomEndChange={setCustomEndDate}
        customRangeError={customRangeError}
        todayIso={todayIso}
        resolvedDateRange={data?.date_range}
        dateFormat={preferences.dateFormat}
      />

      {errorMsg ? (
        <EmptyState
          icon={Lightbulb}
          title="Unable to load insights"
          description={errorMsg}
          actionLabel="Retry"
          onAction={loadInsights}
        />
      ) : (
        <>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
              gap: 'var(--space-6)',
            }}
          >
            <FinancialHealthCard data={data?.financial_health} loading={loading} />
            <AnomalyAlert
              data={data?.anomalies}
              currency={preferences.currency}
              loading={loading}
              onNavigate={(url) => navigate(url)}
            />
          </div>

          <SpendingPatternCard
            data={data?.spending_patterns}
            currency={preferences.currency}
            loading={loading}
            onSelectCategory={(cid) => navigate(`/transactions?category_id=${cid}`)}
          />

          <SavingsInsightCard
            data={data?.savings_analysis}
            currency={preferences.currency}
            loading={loading}
          />

          <RecommendationCard
            data={data?.recommendations}
            loading={loading}
            onNavigate={(url) => navigate(url)}
          />

          <InsightHistory
            items={data?.history || []}
            onMarkRead={handleMarkRead}
            onDismiss={handleDismiss}
            onNavigate={(url) => navigate(url)}
          />
        </>
      )}
    </div>
  );
}
