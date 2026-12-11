import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { analyticsService, validateCustomDateRange } from '../services/analyticsService';
import { getTodayISO } from '../utils/formatters';

function getDefaultGroupByForPeriod(period) {
  if (period === 'this_week' || period === 'this_month' || period === 'last_month') {
    return 'daily';
  }
  return 'monthly';
}

export function useAnalyticsData({ dataVersion = 0, includeSavingsTrendEndpoint = false } = {}) {
  const todayIso = getTodayISO();
  const [period, setPeriod] = useState('this_month');
  const [customStartDate, setCustomStartDate] = useState(() => `${todayIso.slice(0, 7)}-01`);
  const [customEndDate, setCustomEndDate] = useState(todayIso);
  const [groupBy, setGroupBy] = useState('daily');

  const [summary, setSummary] = useState(null);
  const [trend, setTrend] = useState(null);
  const [savingsTrend, setSavingsTrend] = useState(null);
  const [expenseCategories, setExpenseCategories] = useState(null);
  const [incomeCategories, setIncomeCategories] = useState(null);
  const [paymentMethods, setPaymentMethods] = useState(null);
  const [channels, setChannels] = useState(null);
  const [insightsData, setInsightsData] = useState(null);

  const [loading, setLoading] = useState(true);
  const [trendLoading, setTrendLoading] = useState(true);
  const [error, setError] = useState('');

  const rangeSeqRef = useRef(0);
  const trendSeqRef = useRef(0);
  const lastRangeKeyRef = useRef('');
  const lastTrendKeyRef = useRef('');

  const customRangeError = useMemo(() => {
    if (period !== 'custom') return '';
    return validateCustomDateRange(customStartDate, customEndDate, todayIso);
  }, [period, customStartDate, customEndDate, todayIso]);

  const rangeFilters = useMemo(
    () => ({
      period,
      startDate: period === 'custom' ? customStartDate : '',
      endDate: period === 'custom' ? customEndDate : '',
    }),
    [period, customStartDate, customEndDate]
  );

  const fetchRangeSections = useCallback(
    async ({ force = false } = {}) => {
      if (period === 'custom' && customRangeError) return;

      const rangeKey = `${period}|${rangeFilters.startDate}|${rangeFilters.endDate}|${dataVersion}`;
      if (!force && rangeKey === lastRangeKeyRef.current) return;
      lastRangeKeyRef.current = rangeKey;

      const reqId = ++rangeSeqRef.current;
      setLoading(true);
      setError('');

      try {
        const [
          summaryRes,
          expCatRes,
          incCatRes,
          pmRes,
          chRes,
          insightsRes,
        ] = await Promise.all([
          analyticsService.getSummary(rangeFilters),
          analyticsService.getCategoryBreakdown(rangeFilters),
          analyticsService.getIncomeCategoryBreakdown(rangeFilters),
          analyticsService.getPaymentMethodBreakdown(rangeFilters),
          analyticsService.getChannelBreakdown(rangeFilters),
          analyticsService.getInsights(rangeFilters),
        ]);
        if (reqId !== rangeSeqRef.current) return;

        setSummary(summaryRes);
        setExpenseCategories(expCatRes);
        setIncomeCategories(incCatRes);
        setPaymentMethods(pmRes);
        setChannels(chRes);
        setInsightsData(insightsRes);
      } catch (err) {
        if (reqId !== rangeSeqRef.current) return;
        lastRangeKeyRef.current = '';
        setError(err.message || 'Unable to load financial analytics.');
      } finally {
        if (reqId === rangeSeqRef.current) {
          setLoading(false);
        }
      }
    },
    [period, customRangeError, rangeFilters, dataVersion]
  );

  const fetchTrendSection = useCallback(
    async ({ force = false } = {}) => {
      if (period === 'custom' && customRangeError) return;

      const trendKey = `${period}|${rangeFilters.startDate}|${rangeFilters.endDate}|${groupBy}|${dataVersion}`;
      if (!force && trendKey === lastTrendKeyRef.current) return;
      lastTrendKeyRef.current = trendKey;

      const reqId = ++trendSeqRef.current;
      setTrendLoading(true);

      try {
        const trendFilters = { ...rangeFilters, groupBy };
        const reqs = [analyticsService.getIncomeExpenseTrend(trendFilters)];
        if (includeSavingsTrendEndpoint) {
          reqs.push(analyticsService.getSavingsTrend(trendFilters));
        }
        const results = await Promise.all(reqs);
        if (reqId !== trendSeqRef.current) return;

        setTrend(results[0]);
        setSavingsTrend(includeSavingsTrendEndpoint ? results[1] : results[0]);
      } catch (err) {
        if (reqId !== trendSeqRef.current) return;
        lastTrendKeyRef.current = '';
        setError((prev) => prev || err.message || 'Unable to load trend data.');
      } finally {
        if (reqId === trendSeqRef.current) {
          setTrendLoading(false);
        }
      }
    },
    [period, customRangeError, rangeFilters, groupBy, dataVersion, includeSavingsTrendEndpoint]
  );

  useEffect(() => {
    fetchRangeSections();
  }, [fetchRangeSections]);

  useEffect(() => {
    fetchTrendSection();
  }, [fetchTrendSection]);

  const selectPeriod = useCallback((nextPeriod) => {
    setPeriod(nextPeriod);
    setGroupBy(getDefaultGroupByForPeriod(nextPeriod));
  }, []);

  const retry = useCallback(() => {
    lastRangeKeyRef.current = '';
    lastTrendKeyRef.current = '';
    fetchRangeSections({ force: true });
    fetchTrendSection({ force: true });
  }, [fetchRangeSections, fetchTrendSection]);

  return {
    todayIso,
    period,
    selectPeriod,
    customStartDate,
    setCustomStartDate,
    customEndDate,
    setCustomEndDate,
    customRangeError,
    groupBy,
    setGroupBy,
    summary,
    trend,
    savingsTrend,
    expenseCategories,
    incomeCategories,
    paymentMethods,
    channels,
    insightsData,
    loading,
    trendLoading,
    error,
    retry,
  };
}
