import React, { useMemo, useState } from 'react';
import { FileDown, FileSpreadsheet, FileText, Info } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import { filterTransactionsByDateRange } from '../data/analytics';
import { getChannelLabel, getPaymentMethodLabel } from '../utils/constants';
import { escapeCsvCell, formatCurrency, formatDate } from '../utils/formatters';
import { Badge, Button, Card, EmptyState, Input, PageHeader, StatCard } from '../components/common';

const PERIOD_PRESETS = [
  { value: 'weekly', label: 'Weekly Report', start: '2026-12-03', end: '2026-12-09' },
  { value: 'monthly', label: 'Monthly Report', start: '2026-12-01', end: '2026-12-31' },
  { value: 'yearly', label: 'Yearly Report', start: '2026-01-01', end: '2026-12-31' },
  { value: 'custom', label: 'Custom Range', start: '2026-10-01', end: '2026-12-09' },
];

export function ReportsPage() {
  const { transactions, categoryMap, preferences } = useFinance();
  const { addToast } = useToast();

  const [reportType, setReportType] = useState('monthly');
  const [startDate, setStartDate] = useState('2026-12-01');
  const [endDate, setEndDate] = useState('2026-12-31');

  const handleSelectPreset = (presetValue) => {
    setReportType(presetValue);
    const preset = PERIOD_PRESETS.find((p) => p.value === presetValue);
    if (preset && presetValue !== 'custom') {
      setStartDate(preset.start);
      setEndDate(preset.end);
    }
  };

  const reportRows = useMemo(() => {
    return filterTransactionsByDateRange(transactions, startDate, endDate).sort((a, b) =>
      b.date.localeCompare(a.date)
    );
  }, [transactions, startDate, endDate]);

  const summary = useMemo(() => {
    let income = 0;
    let expenses = 0;
    reportRows.forEach((t) => {
      const amt = Number(t.amount) || 0;
      if (t.type === 'income') income += amt;
      else expenses += amt;
    });
    return {
      income,
      expenses,
      netSavings: income - expenses,
      count: reportRows.length,
    };
  }, [reportRows]);

  const handleCsvExport = () => {
    if (reportRows.length === 0) {
      addToast({
        type: 'warning',
        title: 'Nothing to export',
        message: 'No transactions match the selected report date range.',
      });
      return;
    }

    const headers = [
      'Date',
      'Type',
      'Title',
      'Category',
      'Payment Method',
      'Channel',
      `Amount (${preferences.currency})`,
      'Description',
      'Notes',
    ];

    const lines = [
      headers.map(escapeCsvCell).join(','),
      ...reportRows.map((t) => {
        const catName = categoryMap.get(t.categoryId)?.name || 'Other';
        return [
          t.date,
          t.type,
          t.title,
          catName,
          getPaymentMethodLabel(t.paymentMethod),
          getChannelLabel(t.channel),
          Number(t.amount || 0).toFixed(2),
          t.description || '',
          t.notes || '',
        ]
          .map(escapeCsvCell)
          .join(',');
      }),
    ];

    const blob = new Blob([lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `fintrace-${reportType}-report-${startDate || 'all'}_to_${endDate || 'all'}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);

    addToast({
      type: 'success',
      title: 'CSV downloaded',
      message: `Exported ${reportRows.length} transactions to CSV.`,
    });
  };

  const handlePlannedExport = (formatLabel) => {
    addToast({
      type: 'info',
      title: `${formatLabel} export available in Phase 6`,
      message: `Server-side ${formatLabel} generation (ReportLab / OpenPyXL) is scheduled for Phase 6. Use CSV export for Phase 1 frontend preview.`,
      duration: 5000,
    });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Reports & Exports"
        description="Generate structured weekly, monthly, yearly, or custom date-range statements."
        actions={
          <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
            <Button variant="secondary" onClick={() => handlePlannedExport('PDF')}>
              <FileText size={16} />
              Export PDF
            </Button>
            <Button variant="secondary" onClick={() => handlePlannedExport('Excel')}>
              <FileSpreadsheet size={16} />
              Export Excel
            </Button>
            <Button variant="primary" onClick={handleCsvExport}>
              <FileDown size={16} />
              Export CSV
            </Button>
          </div>
        }
      />

      {/* Report Configuration Card */}
      <Card title="Report Period Configuration" subtitle="Select a report cadence or specify a custom date window">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div className="ft-segmented" style={{ flexWrap: 'wrap' }} role="group" aria-label="Report Type">
            {PERIOD_PRESETS.map((preset) => (
              <button
                key={preset.value}
                type="button"
                className={`ft-segmented-btn ${reportType === preset.value ? 'active' : ''}`}
                onClick={() => handleSelectPreset(preset.value)}
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: 'var(--space-4)', flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <div style={{ width: 185 }}>
              <Input
                label="Start Date"
                type="date"
                value={startDate}
                onChange={(e) => {
                  setReportType('custom');
                  setStartDate(e.target.value);
                }}
              />
            </div>
            <div style={{ width: 185 }}>
              <Input
                label="End Date"
                type="date"
                value={endDate}
                onChange={(e) => {
                  setReportType('custom');
                  setEndDate(e.target.value);
                }}
              />
            </div>

            <div
              style={{
                flex: 1,
                minWidth: 240,
                padding: '10px 14px',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--bg-canvas)',
                border: '1px solid var(--border-default)',
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                fontSize: 'var(--text-xs)',
                color: 'var(--text-secondary)',
              }}
            >
              <Info size={15} style={{ color: 'var(--color-info)', flexShrink: 0 }} />
              <span>
                CSV export runs directly in your browser on mock data. PDF (ReportLab) & Excel (OpenPyXL) will connect in Phase 6.
              </span>
            </div>
          </div>
        </div>
      </Card>

      {/* Report Preview Totals */}
      <section className="grid-kpi">
        <StatCard label="Report Income" value={formatCurrency(summary.income, preferences.currency)} accentTone="success" />
        <StatCard label="Report Expenses" value={formatCurrency(summary.expenses, preferences.currency)} accentTone="error" />
        <StatCard label="Net Savings" value={formatCurrency(summary.netSavings, preferences.currency)} accentTone="primary" />
        <StatCard label="Included Records" value={String(summary.count)} accentTone="neutral" />
      </section>

      {/* Statement Preview Table */}
      <Card
        title="Statement Preview"
        subtitle={`${formatDate(startDate, preferences.dateFormat)} to ${formatDate(endDate, preferences.dateFormat)}`}
      >
        {reportRows.length === 0 ? (
          <EmptyState
            title="No entries in selected report period"
            description="Adjust the start or end date to include transactions in your statement preview."
          />
        ) : (
          <div className="ft-table-wrap">
            <table className="ft-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Title</th>
                  <th>Category</th>
                  <th>Method & Channel</th>
                  <th style={{ textAlign: 'right' }}>Amount</th>
                </tr>
              </thead>
              <tbody>
                {reportRows.map((t) => {
                  const catName = categoryMap.get(t.categoryId)?.name || 'Other';
                  const isIncome = t.type === 'income';
                  return (
                    <tr key={t.id}>
                      <td className="tabular-nums" style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
                        {formatDate(t.date, preferences.dateFormat)}
                      </td>
                      <td style={{ fontWeight: 500 }}>{t.title}</td>
                      <td>
                        <Badge variant="neutral">{catName}</Badge>
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: 6 }}>
                          <Badge variant="neutral">{getPaymentMethodLabel(t.paymentMethod)}</Badge>
                          <Badge variant={t.channel === 'online' ? 'info' : 'neutral'}>
                            {getChannelLabel(t.channel)}
                          </Badge>
                        </div>
                      </td>
                      <td
                        className="tabular-nums"
                        style={{
                          textAlign: 'right',
                          fontWeight: 600,
                          color: isIncome ? 'var(--color-success)' : 'var(--text-primary)',
                        }}
                      >
                        {formatCurrency(t.amount, preferences.currency, { showSign: isIncome })}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
