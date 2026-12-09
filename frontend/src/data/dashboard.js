import { formatCurrency, formatMonthLabel } from '../utils/formatters.js';

/**
 * PHASE 1 MOCK AGGREGATION HELPERS
 * Computes all Dashboard KPIs, chart series, breakdowns, and demo observations
 * directly from centralized mock transactions so every number stays consistent.
 */

function getMonthKey(dateStr) {
  return dateStr ? dateStr.slice(0, 7) : '';
}

function getPreviousMonthKey(ym) {
  const [y, m] = ym.split('-').map(Number);
  if (m === 1) return `${y - 1}-12`;
  return `${y}-${String(m - 1).padStart(2, '0')}`;
}

function calcPercentChange(current, previous) {
  if (previous === 0) {
    return current === 0 ? 0 : 100;
  }
  return Number((((current - previous) / Math.abs(previous)) * 100).toFixed(1));
}

export function buildDashboardData(transactions, categories, options = {}) {
  const { periodMonths = 6, activeMonth = '2026-12', currency = 'INR' } = options;

  const categoryMap = new Map(categories.map((c) => [c.id, c]));

  // 1. All-time totals (Total Balance = cumulative Income - cumulative Expenses)
  let allTimeIncome = 0;
  let allTimeExpenses = 0;

  transactions.forEach((t) => {
    const amt = Number(t.amount) || 0;
    if (t.type === 'income') allTimeIncome += amt;
    else if (t.type === 'expense') allTimeExpenses += amt;
  });

  const totalBalance = allTimeIncome - allTimeExpenses;

  // 2. Active month vs. previous month comparisons
  const prevMonth = getPreviousMonthKey(activeMonth);
  let curIncome = 0;
  let curExpenses = 0;
  let prevIncome = 0;
  let prevExpenses = 0;

  transactions.forEach((t) => {
    const ym = getMonthKey(t.date);
    const amt = Number(t.amount) || 0;
    if (ym === activeMonth) {
      if (t.type === 'income') curIncome += amt;
      else curExpenses += amt;
    } else if (ym === prevMonth) {
      if (t.type === 'income') prevIncome += amt;
      else prevExpenses += amt;
    }
  });

  const curSavings = curIncome - curExpenses;
  const prevSavings = prevIncome - prevExpenses;
  const savingsRate = curIncome > 0 ? Number(((curSavings / curIncome) * 100).toFixed(1)) : 0;

  // Cumulative balance at end of previous month for balance delta
  const prevBalance = totalBalance - curSavings;

  const kpis = {
    totalBalance,
    balanceChangePct: calcPercentChange(totalBalance, prevBalance),
    totalIncome: curIncome,
    incomeChangePct: calcPercentChange(curIncome, prevIncome),
    totalExpenses: curExpenses,
    expensesChangePct: calcPercentChange(curExpenses, prevExpenses),
    totalSavings: curSavings,
    savingsChangePct: calcPercentChange(curSavings, prevSavings),
    savingsRate,
    allTimeIncome,
    allTimeExpenses,
  };

  // 3. Monthly Income vs Expense Series (sorted chronological)
  const monthBuckets = new Map();
  transactions.forEach((t) => {
    const ym = getMonthKey(t.date);
    if (!ym) return;
    if (!monthBuckets.has(ym)) {
      monthBuckets.set(ym, { month: ym, label: formatMonthLabel(ym), income: 0, expenses: 0, savings: 0 });
    }
    const bucket = monthBuckets.get(ym);
    const amt = Number(t.amount) || 0;
    if (t.type === 'income') bucket.income += amt;
    else bucket.expenses += amt;
    bucket.savings = bucket.income - bucket.expenses;
  });

  const sortedMonths = Array.from(monthBuckets.values()).sort((a, b) => a.month.localeCompare(b.month));
  const monthlySeries = sortedMonths.slice(-periodMonths);

  // 4. Category-wise expense breakdown for active month
  const catTotals = new Map();
  transactions
    .filter((t) => t.type === 'expense' && getMonthKey(t.date) === activeMonth)
    .forEach((t) => {
      const cat = categoryMap.get(t.categoryId) || { id: t.categoryId, name: 'Uncategorized', color: '#64748B', icon: 'circle-dot' };
      if (!catTotals.has(cat.id)) {
        catTotals.set(cat.id, {
          categoryId: cat.id,
          name: cat.name,
          color: cat.color,
          icon: cat.icon,
          amount: 0,
        });
      }
      catTotals.get(cat.id).amount += Number(t.amount) || 0;
    });

  const expenseBreakdown = Array.from(catTotals.values())
    .sort((a, b) => b.amount - a.amount)
    .map((item) => ({
      ...item,
      percentage: curExpenses > 0 ? Number(((item.amount / curExpenses) * 100).toFixed(1)) : 0,
    }));

  // 5. Recent transactions (latest 6)
  const recentTransactions = [...transactions]
    .sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id))
    .slice(0, 6);

  // 6. Deterministic Demo Financial Observations (not AI advice)
  const insights = [];
  if (expenseBreakdown.length > 0) {
    const top = expenseBreakdown[0];
    insights.push({
      id: 'top-category',
      tone: 'neutral',
      title: 'Highest Spending Category',
      description: `${top.name} accounts for ${top.percentage}% (${formatCurrency(top.amount, currency)}) of expenses in ${formatMonthLabel(activeMonth)}.`,
    });
  }

  if (prevExpenses > 0) {
    const diff = kpis.expensesChangePct;
    insights.push({
      id: 'mom-spend',
      tone: diff <= 0 ? 'positive' : 'warning',
      title: 'Month-over-Month Spending',
      description:
        diff <= 0
          ? `Expenses are ${Math.abs(diff)}% lower than ${formatMonthLabel(prevMonth)} (${formatCurrency(prevExpenses, currency)}).`
          : `Expenses increased by ${diff}% compared to ${formatMonthLabel(prevMonth)} (${formatCurrency(prevExpenses, currency)}).`,
    });
  }

  if (curIncome > 0) {
    insights.push({
      id: 'savings-ratio',
      tone: curSavings >= 0 ? 'positive' : 'negative',
      title: 'Income vs. Expense Trend',
      description:
        curSavings >= 0
          ? `You retained ${savingsRate}% of your income (${formatCurrency(curSavings, currency)}) in ${formatMonthLabel(activeMonth)}.`
          : `Expenses exceeded income by ${formatCurrency(Math.abs(curSavings), currency)} in ${formatMonthLabel(activeMonth)}.`,
    });
  }

  return {
    activeMonth,
    prevMonth,
    kpis,
    monthlySeries,
    expenseBreakdown,
    recentTransactions,
    insights,
    availableMonths: sortedMonths.map((m) => m.month).reverse(),
  };
}
