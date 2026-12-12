import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Clock,
  Download,
  FileDown,
  FileSpreadsheet,
  FileText,
  History,
  Mail,
  Pencil,
  Plus,
  RefreshCw,
  Send,
  Trash2,
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import {
  REPORT_EXPORT_FORMATS,
  REPORT_PERIOD_PRESETS,
  REPORT_TYPES,
  reportService,
  validateReportFilters,
  WEEKDAY_OPTIONS,
} from '../services/reportService';
import {
  getChannelLabel,
  getPaymentMethodLabel,
  PAYMENT_METHODS,
  TRANSACTION_CHANNELS,
  TRANSACTION_TYPES,
} from '../utils/constants';
import { formatCurrency, formatDate, getTodayISO } from '../utils/formatters';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Input,
  PageHeader,
  Pagination,
  Select,
  Skeleton,
  StatCard,
} from '../components/common';
import { ChartTooltip } from '../components/charts/ChartTooltip';
import { ReportScheduleModal } from '../components/reports/ReportScheduleModal';

const LOG_BADGE = {
  sent: { variant: 'success', label: 'Sent' },
  generated: { variant: 'info', label: 'Generated' },
  pending: { variant: 'warning', label: 'Pending' },
  failed: { variant: 'error', label: 'Failed' },
};

export function ReportsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { categories, preferences } = useFinance();
  const { addToast } = useToast();

  const [activeTab, setActiveTab] = useState(() =>
    searchParams.get('tab') === 'schedules'
      ? 'schedules'
      : searchParams.get('tab') === 'history'
      ? 'history'
      : 'generate'
  );

  // Generator filters
  const [filters, setFilters] = useState({
    reportType: 'complete',
    exportFormat: 'pdf',
    periodPreset: 'monthly',
    startDate: `${getTodayISO().slice(0, 7)}-01`,
    endDate: getTodayISO(),
    transactionType: '',
    categoryId: '',
    paymentMethod: '',
    transactionChannel: '',
    minAmount: '',
    maxAmount: '',
  });
  const [filterErrors, setFilterErrors] = useState({});
  const [generating, setGenerating] = useState(false);
  const [downloadingId, setDownloadingId] = useState('');
  const [generatedResult, setGeneratedResult] = useState(null);

  // Saved Reports & Schedules
  const [reports, setReports] = useState([]);
  const [reportsMeta, setReportsMeta] = useState({ page: 1, per_page: 10, total: 0, total_pages: 1 });
  const [schedules, setSchedules] = useState([]);
  const [deliveryLogs, setDeliveryLogs] = useState([]);
  const [logsMeta, setLogsMeta] = useState({ page: 1, per_page: 10, total: 0, total_pages: 1 });
  const [loadingSide, setLoadingSide] = useState(false);

  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [editingSchedule, setEditingSchedule] = useState(null);
  const [deleteScheduleTarget, setDeleteScheduleTarget] = useState(null);
  const [sendingTestId, setSendingTestId] = useState('');

  // Support secure email ?download=<reportId> link once signed in
  useEffect(() => {
    const dlId = searchParams.get('download');
    if (dlId) {
      reportService
        .download(dlId)
        .then((fname) => addToast({ type: 'success', title: 'Report downloaded', message: `Saved ${fname}.` }))
        .catch((err) => addToast({ type: 'error', title: 'Download failed', message: err.message }))
        .finally(() => setSearchParams({}));
    }
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  const fetchSideData = useCallback(async (repPage = 1, logPage = 1) => {
    setLoadingSide(true);
    try {
      const [repRes, schedRes, histRes] = await Promise.all([
        reportService.list({ page: repPage, per_page: 10 }),
        reportService.listSchedules(),
        reportService.listHistory({ page: logPage, per_page: 10 }),
      ]);
      setReports(repRes.items);
      setReportsMeta(repRes.meta);
      setSchedules(schedRes || []);
      setDeliveryLogs(histRes.items);
      setLogsMeta(histRes.meta);
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to load reports data', message: err.message });
    } finally {
      setLoadingSide(false);
    }
  }, [addToast]);

  useEffect(() => {
    fetchSideData(reportsMeta.page, logsMeta.page);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleGenerate = async (overrideFormat = null) => {
    const nextFilters = overrideFormat ? { ...filters, exportFormat: overrideFormat } : filters;
    if (overrideFormat) {
      setFilters(nextFilters);
    }
    const errs = validateReportFilters(nextFilters);
    if (Object.keys(errs).length > 0) {
      setFilterErrors(errs);
      return;
    }

    setGenerating(true);
    try {
      const res = await reportService.generate(nextFilters);
      setGeneratedResult(res);
      addToast({
        type: 'success',
        title: `${nextFilters.exportFormat.toUpperCase()} report generated`,
        message: `${res.report.file_name} (${res.report.row_count} records) is ready to download.`,
      });
      await fetchSideData(1, logsMeta.page);
    } catch (err) {
      addToast({ type: 'error', title: 'Report generation failed', message: err.message });
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (report) => {
    setDownloadingId(report.id);
    try {
      const fname = await reportService.download(report.id, report.file_name);
      addToast({ type: 'success', title: 'Download started', message: fname });
    } catch (err) {
      addToast({ type: 'error', title: 'Download failed', message: err.message });
    } finally {
      setDownloadingId('');
    }
  };

  const handleToggleSchedule = async (sched) => {
    try {
      await reportService.updateSchedule(sched.id, {
        reportType: sched.report_type,
        frequency: sched.frequency,
        weekday: sched.weekday,
        dayOfMonth: sched.day_of_month,
        monthOfYear: sched.month_of_year,
        deliveryTime: String(sched.delivery_time || '09:00:00').slice(0, 5),
        timezone: sched.timezone,
        recipientEmail: sched.recipient_email,
        exportFormat: sched.export_format,
        coveragePeriod: sched.coverage_period,
        isEnabled: !sched.is_enabled,
      });
      addToast({
        type: 'info',
        title: sched.is_enabled ? 'Schedule paused' : 'Schedule enabled',
        message: `${sched.recipient_email} updated.`,
      });
      await fetchSideData(reportsMeta.page, logsMeta.page);
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: err.message });
    }
  };

  const handleDeleteSchedule = async () => {
    if (!deleteScheduleTarget) return;
    try {
      await reportService.deleteSchedule(deleteScheduleTarget.id);
      setDeleteScheduleTarget(null);
      addToast({ type: 'success', title: 'Schedule deleted', message: 'Automated report schedule removed.' });
      await fetchSideData(reportsMeta.page, logsMeta.page);
    } catch (err) {
      addToast({ type: 'error', title: 'Delete failed', message: err.message });
    }
  };

  const handleSendTest = async (sched) => {
    setSendingTestId(sched.id);
    try {
      const res = await reportService.sendTestSchedule(sched.id);
      addToast({
        type: 'success',
        title: 'Test email dispatched',
        message: `Delivered ${res.attached ? 'with attachment' : 'with secure download link'} to ${res.recipient_email}.`,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Test delivery failed', message: err.message });
    } finally {
      setSendingTestId('');
    }
  };

  const preview = generatedResult?.preview;
  const currentReportRecord = generatedResult?.report;
  const previewChartData = (preview?.expense_breakdown || []).slice(0, 8).map((c) => ({
    name: c.name,
    amount: Number(c.amount || 0),
  }));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Financial Reports & Automated Emails"
        description="Generate server-filtered PDF statements, multi-sheet Excel workbooks, CSV exports, and recurring Resend email digests."
        actions={
          <Button variant="secondary" size="sm" onClick={() => fetchSideData(reportsMeta.page, logsMeta.page)}>
            <RefreshCw size={14} /> Refresh
          </Button>
        }
      />

      {/* Tabs */}
      <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
        {[
          { id: 'generate', label: 'Generate & Export', icon: FileText },
          { id: 'history', label: `Export Archive (${reportsMeta.total})`, icon: History },
          { id: 'schedules', label: `Scheduled Email Reports (${schedules.length})`, icon: Mail },
        ].map(({ id, label, icon: Icon }) => (
          <Button
            key={id}
            variant={activeTab === id ? 'primary' : 'secondary'}
            size="sm"
            onClick={() => setActiveTab(id)}
          >
            <Icon size={15} /> {label}
          </Button>
        ))}
      </div>

      {/* TAB 1: GENERATE & EXPORT */}
      {activeTab === 'generate' && (
        <>
          <Card title="Report Builder & Server-Side Filters" subtitle="Configure scope, filters, and export format">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
              {/* Report Type */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: 'var(--space-2)' }}>
                {REPORT_TYPES.map((rt) => {
                  const active = filters.reportType === rt.value;
                  return (
                    <button
                      key={rt.value}
                      type="button"
                      onClick={() => setFilters((p) => ({ ...p, reportType: rt.value }))}
                      style={{
                        textAlign: 'left',
                        padding: '10px 12px',
                        borderRadius: 'var(--radius-md)',
                        border: active ? '2px solid var(--color-primary)' : '1px solid var(--border-default)',
                        backgroundColor: active ? 'var(--color-primary-soft)' : 'var(--bg-canvas)',
                        cursor: 'pointer',
                      }}
                    >
                      <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>{rt.label}</div>
                      <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 2 }}>{rt.desc}</div>
                    </button>
                  );
                })}
              </div>

              {/* Period Presets */}
              <div className="ft-segmented" style={{ flexWrap: 'wrap' }} role="group" aria-label="Report Period">
                {REPORT_PERIOD_PRESETS.map((p) => (
                  <button
                    key={p.value}
                    type="button"
                    className={`ft-segmented-btn ${filters.periodPreset === p.value ? 'active' : ''}`}
                    onClick={() => {
                      setFilters((prev) => ({ ...prev, periodPreset: p.value }));
                      setFilterErrors({});
                    }}
                  >
                    {p.label}
                  </button>
                ))}
              </div>

              {/* Filter Grid */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))', gap: 'var(--space-3)' }}>
                {filters.periodPreset === 'custom' && (
                  <>
                    <Input
                      label="Start Date"
                      type="date"
                      value={filters.startDate}
                      onChange={(e) => {
                        setFilters((p) => ({ ...p, startDate: e.target.value }));
                        setFilterErrors((e2) => ({ ...e2, startDate: undefined, endDate: undefined }));
                      }}
                      error={filterErrors.startDate}
                    />
                    <Input
                      label="End Date"
                      type="date"
                      value={filters.endDate}
                      onChange={(e) => {
                        setFilters((p) => ({ ...p, endDate: e.target.value }));
                        setFilterErrors((e2) => ({ ...e2, endDate: undefined }));
                      }}
                      error={filterErrors.endDate}
                    />
                  </>
                )}

                {filters.reportType === 'complete' && (
                  <Select
                    label="Transaction Type"
                    placeholder="All Types"
                    value={filters.transactionType}
                    onChange={(e) => setFilters((p) => ({ ...p, transactionType: e.target.value }))}
                    options={TRANSACTION_TYPES}
                  />
                )}

                <Select
                  label="Category"
                  placeholder="All Categories"
                  value={filters.categoryId}
                  onChange={(e) => setFilters((p) => ({ ...p, categoryId: e.target.value }))}
                  options={categories.map((c) => ({ value: c.id, label: c.name }))}
                />

                <Select
                  label="Payment Method"
                  placeholder="All Methods"
                  value={filters.paymentMethod}
                  onChange={(e) => setFilters((p) => ({ ...p, paymentMethod: e.target.value }))}
                  options={PAYMENT_METHODS}
                />

                <Select
                  label="Channel"
                  placeholder="All Channels"
                  value={filters.transactionChannel}
                  onChange={(e) => setFilters((p) => ({ ...p, transactionChannel: e.target.value }))}
                  options={TRANSACTION_CHANNELS}
                />

                <Input
                  label="Min Amount"
                  type="number"
                  min="0"
                  step="0.01"
                  placeholder="0.00"
                  value={filters.minAmount}
                  onChange={(e) => setFilters((p) => ({ ...p, minAmount: e.target.value }))}
                  error={filterErrors.minAmount}
                />

                <Input
                  label="Max Amount"
                  type="number"
                  min="0"
                  step="0.01"
                  placeholder="No limit"
                  value={filters.maxAmount}
                  onChange={(e) => setFilters((p) => ({ ...p, maxAmount: e.target.value }))}
                  error={filterErrors.maxAmount}
                />

                <Select
                  label="Export Format"
                  value={filters.exportFormat}
                  onChange={(e) => setFilters((p) => ({ ...p, exportFormat: e.target.value }))}
                  options={REPORT_EXPORT_FORMATS}
                />
              </div>

              <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', alignItems: 'center' }}>
                <Button variant="primary" disabled={generating} onClick={() => handleGenerate()}>
                  <FileDown size={16} />
                  {generating ? 'Generating Report...' : `Generate ${filters.exportFormat.toUpperCase()} Report`}
                </Button>
                <Button variant="secondary" disabled={generating} onClick={() => handleGenerate('pdf')}>
                  <FileText size={15} /> Export PDF
                </Button>
                <Button variant="secondary" disabled={generating} onClick={() => handleGenerate('excel')}>
                  <FileSpreadsheet size={15} /> Export Excel
                </Button>
                <Button variant="secondary" disabled={generating} onClick={() => handleGenerate('csv')}>
                  <FileDown size={15} /> Export CSV
                </Button>
              </div>
            </div>
          </Card>

          {/* Preview Results */}
          {preview && currentReportRecord && (
            <>
              <Card
                title={preview.report_title}
                subtitle={`${formatDate(preview.period_start, preferences.dateFormat)} – ${formatDate(preview.period_end, preferences.dateFormat)} • ${currentReportRecord.file_name}`}
                action={
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={downloadingId === currentReportRecord.id}
                    onClick={() => handleDownload(currentReportRecord)}
                  >
                    <Download size={14} />
                    {downloadingId === currentReportRecord.id ? 'Downloading...' : `Download ${currentReportRecord.export_format.toUpperCase()}`}
                  </Button>
                }
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
                  <section className="grid-kpi-5">
                    {['complete', 'income'].includes(filters.reportType) && (
                      <StatCard label="Total Income" value={formatCurrency(preview.summary.total_income, preferences.currency)} accentTone="success" />
                    )}
                    {['complete', 'expense'].includes(filters.reportType) && (
                      <StatCard label="Total Expenses" value={formatCurrency(preview.summary.total_expenses, preferences.currency)} accentTone="error" />
                    )}
                    {filters.reportType === 'complete' && (
                      <>
                        <StatCard label="Net Balance" value={formatCurrency(preview.summary.net_balance, preferences.currency)} accentTone="primary" />
                        <StatCard label="Savings Rate" value={`${preview.summary.savings_rate}%`} accentTone="neutral" />
                      </>
                    )}
                    <StatCard label="Matching Records" value={String(preview.summary.row_count)} accentTone="neutral" />
                  </section>

                  {previewChartData.length > 0 && (
                    <div style={{ width: '100%', height: 240 }}>
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={previewChartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" />
                          <XAxis dataKey="name" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                          <YAxis
                            tickFormatter={(v) => formatCurrency(v, preferences.currency, { compact: true })}
                            tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                            axisLine={false}
                            tickLine={false}
                            width={60}
                          />
                          <Tooltip content={<ChartTooltip currency={preferences.currency} />} />
                          <Bar dataKey="amount" name="Expenses" fill="#0F766E" radius={[4, 4, 0, 0]} maxBarSize={36} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}

                  {preview.transactions?.length > 0 && (
                    <div className="ft-table-wrap">
                      <table className="ft-table">
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Title</th>
                            <th>Category</th>
                            <th>Method</th>
                            <th style={{ textAlign: 'right' }}>Amount</th>
                          </tr>
                        </thead>
                        <tbody>
                          {preview.transactions.slice(0, 25).map((t) => {
                            const isInc = t.transaction_type === 'income';
                            return (
                              <tr key={t.id}>
                                <td className="tabular-nums">{formatDate(t.transaction_date, preferences.dateFormat)}</td>
                                <td style={{ fontWeight: 500 }}>{t.title}</td>
                                <td>{(t.category || {}).name || 'Other'}</td>
                                <td>
                                  <Badge variant="neutral">{getPaymentMethodLabel(t.payment_method)}</Badge>{' '}
                                  <Badge variant={t.transaction_channel === 'online' ? 'info' : 'neutral'}>
                                    {getChannelLabel(t.transaction_channel)}
                                  </Badge>
                                </td>
                                <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600, color: isInc ? 'var(--color-success)' : 'var(--text-primary)' }}>
                                  {formatCurrency(t.amount, preferences.currency, { showSign: isInc })}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </Card>
            </>
          )}
        </>
      )}

      {/* TAB 2: EXPORT ARCHIVE */}
      {activeTab === 'history' && (
        <Card title="Generated Report Archive" subtitle="Privately stored reports scoped exclusively to your account">
          {loadingSide && reports.length === 0 ? (
            <Skeleton width="100%" height={140} />
          ) : reports.length === 0 ? (
            <EmptyState
              icon={FileText}
              title="No reports generated yet"
              description="Generate a PDF, Excel, or CSV statement to view and download it here anytime."
              action={
                <Button variant="primary" size="sm" onClick={() => setActiveTab('generate')}>
                  Open Report Builder
                </Button>
              }
            />
          ) : (
            <>
              <div className="ft-table-wrap">
                <table className="ft-table">
                  <thead>
                    <tr>
                      <th>File Name</th>
                      <th>Type</th>
                      <th>Format</th>
                      <th>Period</th>
                      <th>Records</th>
                      <th style={{ textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reports.map((r) => (
                      <tr key={r.id}>
                        <td style={{ fontWeight: 600 }}>{r.file_name}</td>
                        <td>{r.report_type}</td>
                        <td>
                          <Badge variant="primary">{r.export_format.toUpperCase()}</Badge>
                        </td>
                        <td className="tabular-nums" style={{ fontSize: 'var(--text-xs)' }}>
                          {r.period_start} → {r.period_end}
                        </td>
                        <td className="tabular-nums">{r.row_count}</td>
                        <td style={{ textAlign: 'right' }}>
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={downloadingId === r.id}
                            onClick={() => handleDownload(r)}
                          >
                            <Download size={14} /> Download
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={reportsMeta.page}
                totalPages={reportsMeta.total_pages}
                totalItems={reportsMeta.total}
                pageSize={reportsMeta.per_page}
                onPageChange={(p) => fetchSideData(p, logsMeta.page)}
              />
            </>
          )}
        </Card>
      )}

      {/* TAB 3: SCHEDULED EMAIL REPORTS */}
      {activeTab === 'schedules' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
          <Card
            title="Automated Email Report Schedules"
            subtitle="Configure weekly, monthly, or yearly Resend deliveries in your chosen timezone"
            action={
              <Button
                variant="primary"
                size="sm"
                onClick={() => {
                  setEditingSchedule(null);
                  setScheduleModalOpen(true);
                }}
              >
                <Plus size={14} /> New Schedule
              </Button>
            }
          >
            {schedules.length === 0 ? (
              <EmptyState
                icon={Mail}
                title="No automated email schedules configured"
                description="Schedule weekly, monthly, or yearly PDF/Excel/CSV statements delivered automatically via Resend."
                action={
                  <Button
                    variant="primary"
                    onClick={() => {
                      setEditingSchedule(null);
                      setScheduleModalOpen(true);
                    }}
                  >
                    <Plus size={15} /> Create First Schedule
                  </Button>
                }
              />
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                {schedules.map((s) => {
                  const weekdayName = WEEKDAY_OPTIONS.find((w) => w.value === s.weekday)?.label;
                  return (
                    <div
                      key={s.id}
                      style={{
                        padding: 'var(--space-4)',
                        borderRadius: 'var(--radius-md)',
                        border: '1px solid var(--border-default)',
                        backgroundColor: 'var(--bg-canvas)',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: 12,
                        flexWrap: 'wrap',
                      }}
                    >
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <strong>{s.report_type.toUpperCase()} Report ({s.export_format.toUpperCase()})</strong>
                          <Badge variant={s.is_enabled ? 'success' : 'neutral'}>
                            {s.is_enabled ? 'Enabled' : 'Disabled'}
                          </Badge>
                          <Badge variant="info">{s.frequency}</Badge>
                        </div>
                        <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 4 }}>
                          Recipient: <strong>{s.recipient_email}</strong> •{' '}
                          {s.frequency === 'weekly'
                            ? `Every ${weekdayName || 'Monday'}`
                            : s.frequency === 'monthly'
                            ? `Day ${s.day_of_month || 1} monthly`
                            : `Yearly M${s.month_of_year || 1}/D${s.day_of_month || 1}`}{' '}
                          at {String(s.delivery_time || '09:00').slice(0, 5)} ({s.timezone})
                        </div>
                        <div className="tabular-nums" style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                          Next scheduled: {s.next_scheduled_at ? s.next_scheduled_at.slice(0, 16).replace('T', ' ') + ' UTC' : 'Paused'} •{' '}
                          Last sent: {s.last_sent_at ? s.last_sent_at.slice(0, 16).replace('T', ' ') + ' UTC' : 'Never'}
                        </div>
                      </div>

                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={sendingTestId === s.id}
                          onClick={() => handleSendTest(s)}
                        >
                          <Send size={13} /> {sendingTestId === s.id ? 'Sending...' : 'Send Test'}
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => handleToggleSchedule(s)}>
                          <Clock size={13} /> {s.is_enabled ? 'Disable' : 'Enable'}
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setEditingSchedule(s);
                            setScheduleModalOpen(true);
                          }}
                        >
                          <Pencil size={13} /> Edit
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          style={{ color: 'var(--color-error)' }}
                          onClick={() => setDeleteScheduleTarget(s)}
                        >
                          <Trash2 size={13} />
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          <Card title="Email Delivery History" subtitle="Recorded scheduled report runs, Resend status, and retry logs">
            {deliveryLogs.length === 0 ? (
              <EmptyState
                icon={AlertCircle}
                title="No delivery logs yet"
                description="Scheduled email deliveries processed by worker.py will be logged here."
              />
            ) : (
              <>
                <div className="ft-table-wrap">
                  <table className="ft-table">
                    <thead>
                      <tr>
                        <th>Period Covered</th>
                        <th>Format</th>
                        <th>Recipient</th>
                        <th>Status</th>
                        <th>Sent At</th>
                        <th>Details</th>
                      </tr>
                    </thead>
                    <tbody>
                      {deliveryLogs.map((log) => {
                        const lb = LOG_BADGE[log.status] || LOG_BADGE.pending;
                        return (
                          <tr key={log.id}>
                            <td className="tabular-nums">{log.period_start} → {log.period_end}</td>
                            <td>
                              <Badge variant="neutral">{String(log.report_format || '').toUpperCase()}</Badge>
                            </td>
                            <td>{log.recipient_email}</td>
                            <td>
                              <Badge variant={lb.variant}>{lb.label}</Badge>
                            </td>
                            <td className="tabular-nums" style={{ fontSize: 'var(--text-xs)' }}>
                              {log.sent_at ? log.sent_at.slice(0, 16).replace('T', ' ') : '—'}
                            </td>
                            <td style={{ fontSize: 'var(--text-xs)', color: log.error_message ? 'var(--color-error)' : 'var(--text-muted)' }}>
                              {log.error_message || (log.email_provider_message_id ? `Resend ID: ${log.email_provider_message_id}` : '—')}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  page={logsMeta.page}
                  totalPages={logsMeta.total_pages}
                  totalItems={logsMeta.total}
                  pageSize={logsMeta.per_page}
                  onPageChange={(p) => fetchSideData(reportsMeta.page, p)}
                />
              </>
            )}
          </Card>
        </div>
      )}

      <ReportScheduleModal
        open={scheduleModalOpen}
        schedule={editingSchedule}
        onClose={() => {
          setScheduleModalOpen(false);
          setEditingSchedule(null);
        }}
        onSaved={() => fetchSideData(reportsMeta.page, logsMeta.page)}
      />

      <ConfirmDialog
        open={Boolean(deleteScheduleTarget)}
        onClose={() => setDeleteScheduleTarget(null)}
        onConfirm={handleDeleteSchedule}
        title="Delete Report Schedule"
        message={
          deleteScheduleTarget
            ? `Delete automated ${deleteScheduleTarget.frequency} reports to ${deleteScheduleTarget.recipient_email}?`
            : ''
        }
        confirmLabel="Delete Schedule"
      />
    </div>
  );
}
