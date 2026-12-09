import { getPaymentMethodLabel } from '../utils/constants.js';
import { formatMonthLabel } from '../utils/formatters.js';

/**
 * PHASE 1 MOCK ANALYTICS BUILDER
 * Computes trends, category expenditure, payment-method splits,
 * online vs offline channel totals, and savings progression from mock transactions.
 */

export function filterTransactionsByDateRange(transactions, startDate, endDate) {
  return transactions.filter((t) => {
    if (startDate && t.date < startDate) return false;
    if (endDate && t.date > endDate) return false;
    return true;
  });
}

function getBucketKey(dateStr, granularity) {
  if (!dateStr) return 'unknown';
  if (granularity === 'daily') return dateStr;
  if (granularity === 'yearly') return dateStr.slice(0, 4);
  if (granularity === 'weekly') {
    const d = new Date(`${dateStr}T00:00:00`);
    const day = d.getDay();
    const diff = d.getDate() - day + (day === 0 ? -6 : 1);
    const monday = new Date(d.setDate(diff));
    return monday.toISOString().slice(0, 10);
  }
  return dateStr.slice(0, 7); // monthly default
}

function formatBucketLabel(key, granularity) {
  if (granularity === 'monthly') return formatMonthLabel(key);
  if (granularity === 'yearly') return key;
  if (granularity === 'weekly') return `Wk ${key.slice(5)}`;
  return key.slice(5); // MM-DD for daily
}

export function buildAnalyticsData(transactions, categories, options = {}) {
  const { startDate = '', endDate = '', granularity = 'monthly' } = options;

  const filtered = filterTransactionsByDateRange(transactions, startDate, endDate);
  const categoryMap = new Map(categories.map((c) => [c.id, c]));

  let totalIncome = 0;
  let totalExpenses = 0;

  const trendMap = new Map();
  const categoryMapAgg = new Map();
  const methodMap = new Map();
  const channelStats = {
    online: { channel: 'Online', income: 0, expenses: 0, count: 0 },
    offline: { channel: 'Offline', income: 0, expenses: 0, count: 0 },
  };

  filtered.forEach((t) => {
    const amt = Number(t.amount) || 0;
    const isIncome = t.type === 'income';
    if (isIncome) totalIncome += amt;
    else totalExpenses += amt;

    // 1. Time Series Trend
    const bKey = getBucketKey(t.date, granularity);
    if (!trendMap.has(bKey)) {
      trendMap.set(bKey, {
        key: bKey,
        label: formatBucketLabel(bKey, granularity),
        income: 0,
        expenses: 0,
        savings: 0,
      });
    }
    const bucket = trendMap.get(bKey);
    if (isIncome) bucket.income += amt;
    else bucket.expenses += amt;
    bucket.savings = bucket.income - bucket.expenses;

    // 2. Category Expenditure (expenses)
    if (!isIncome) {
      const cat = categoryMap.get(t.categoryId) || { id: t.categoryId, name: 'Other', color: '#64748B' };
      if (!categoryMapAgg.has(cat.id)) {
        categoryMapAgg.set(cat.id, {
          categoryId: cat.id,
          name: cat.name,
          color: cat.color,
          amount: 0,
          count: 0,
        });
      }
      const cItem = categoryMapAgg.get(cat.id);
      cItem.amount += amt;
      cItem.count += 1;
    }

    // 3. Payment Method Distribution
    const pm = t.paymentMethod || 'other';
    if (!methodMap.has(pm)) {
      methodMap.set(pm, {
        paymentMethod: pm,
        label: getPaymentMethodLabel(pm),
        income: 0,
        expenses: 0,
        totalVolume: 0,
        count: 0,
      });
    }
    const mItem = methodMap.get(pm);
    if (isIncome) mItem.income += amt;
    else mItem.expenses += amt;
    mItem.totalVolume += amt;
    mItem.count += 1;

    // 4. Online vs Offline Channel
    const ch = t.channel === 'offline' ? 'offline' : 'online';
    if (isIncome) channelStats[ch].income += amt;
    else channelStats[ch].expenses += amt;
    channelStats[ch].count += 1;
  });

  const trendSeries = Array.from(trendMap.values()).sort((a, b) => a.key.localeCompare(b.key));

  const categoryExpenditure = Array.from(categoryMapAgg.values())
    .sort((a, b) => b.amount - a.amount)
    .map((c) => ({
      ...c,
      percentage: totalExpenses > 0 ? Number(((c.amount / totalExpenses) * 100).toFixed(1)) : 0,
    }));

  const paymentMethodDistribution = Array.from(methodMap.values()).sort((a, b) => b.expenses - a.expenses);

  const channelComparison = [channelStats.online, channelStats.offline];

  const netSavings = totalIncome - totalExpenses;
  const savingsRate = totalIncome > 0 ? Number(((netSavings / totalIncome) * 100).toFixed(1)) : 0;

  return {
    summary: {
      totalIncome,
      totalExpenses,
      netSavings,
      savingsRate,
      transactionCount: filtered.length,
    },
    trendSeries,
    categoryExpenditure,
    paymentMethodDistribution,
    channelComparison,
  };
}
