import React, { useEffect, useState } from 'react';
import { AlertCircle } from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import {
  COVERAGE_PERIOD_OPTIONS,
  MONTH_OPTIONS,
  REPORT_EXPORT_FORMATS,
  REPORT_TYPES,
  reportService,
  SCHEDULE_FREQUENCIES,
  TIMEZONE_OPTIONS,
  validateScheduleForm,
  WEEKDAY_OPTIONS,
} from '../../services/reportService';
import { Button, Input, Modal, Select } from '../common';

export function ReportScheduleModal({ open, schedule = null, onClose, onSaved }) {
  const { user } = useFinance();
  const { addToast } = useToast();
  const isEditing = Boolean(schedule?.id);

  const [form, setForm] = useState({
    reportType: 'complete',
    frequency: 'monthly',
    weekday: 1,
    dayOfMonth: 1,
    monthOfYear: 1,
    deliveryTime: '09:00',
    timezone: 'Asia/Kolkata',
    recipientEmail: '',
    exportFormat: 'pdf',
    coveragePeriod: 'previous_period',
    isEnabled: true,
  });
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setErrors({});
    setServerError('');

    if (schedule) {
      setForm({
        reportType: schedule.report_type || 'complete',
        frequency: schedule.frequency || 'monthly',
        weekday: schedule.weekday || 1,
        dayOfMonth: schedule.day_of_month || 1,
        monthOfYear: schedule.month_of_year || 1,
        deliveryTime: String(schedule.delivery_time || '09:00:00').slice(0, 5),
        timezone: schedule.timezone || 'Asia/Kolkata',
        recipientEmail: schedule.recipient_email || user.email || '',
        exportFormat: schedule.export_format || 'pdf',
        coveragePeriod: schedule.coverage_period || 'previous_period',
        isEnabled: Boolean(schedule.is_enabled),
      });
    } else {
      setForm({
        reportType: 'complete',
        frequency: 'monthly',
        weekday: 1,
        dayOfMonth: 1,
        monthOfYear: 1,
        deliveryTime: '09:00',
        timezone: user.timezone || 'Asia/Kolkata',
        recipientEmail: user.email || '',
        exportFormat: 'pdf',
        coveragePeriod: 'previous_period',
        isEnabled: true,
      });
    }
  }, [open, schedule, user.email, user.timezone]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError('');
    const vErrors = validateScheduleForm(form);
    if (Object.keys(vErrors).length > 0) {
      setErrors(vErrors);
      return;
    }

    setSubmitting(true);
    try {
      const saved = isEditing
        ? await reportService.updateSchedule(schedule.id, form)
        : await reportService.createSchedule(form);
      addToast({
        type: 'success',
        title: isEditing ? 'Report schedule updated' : 'Report schedule created',
        message: `Scheduled ${saved.frequency} ${saved.export_format.toUpperCase()} reports to ${saved.recipient_email}.`,
      });
      onSaved?.(saved);
      onClose?.();
    } catch (err) {
      setServerError(err.message || 'Unable to save report schedule.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={() => !submitting && onClose?.()}
      size="lg"
      title={isEditing ? 'Edit Automated Report Schedule' : 'Schedule Automated Email Report'}
      subtitle="Fintrace delivers your generated financial statement directly to your inbox via Resend."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="ft-report-sched-form" variant="primary" disabled={submitting}>
            {submitting ? 'Saving...' : isEditing ? 'Save Schedule' : 'Create Schedule'}
          </Button>
        </>
      }
    >
      <form
        id="ft-report-sched-form"
        onSubmit={handleSubmit}
        style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
        noValidate
      >
        {serverError && (
          <div
            role="alert"
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: 8,
              padding: '10px 12px',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-error-bg)',
              color: 'var(--color-error)',
              fontSize: 'var(--text-sm)',
            }}
          >
            <AlertCircle size={16} style={{ marginTop: 2, flexShrink: 0 }} />
            <span>{serverError}</span>
          </div>
        )}

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Select
            label="Report Type"
            value={form.reportType}
            onChange={(e) => setForm((p) => ({ ...p, reportType: e.target.value }))}
            options={REPORT_TYPES.map((r) => ({ value: r.value, label: r.label }))}
          />
          <Select
            label="Export Format"
            value={form.exportFormat}
            onChange={(e) => setForm((p) => ({ ...p, exportFormat: e.target.value }))}
            options={REPORT_EXPORT_FORMATS}
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Select
            label="Frequency"
            value={form.frequency}
            onChange={(e) => setForm((p) => ({ ...p, frequency: e.target.value }))}
            options={SCHEDULE_FREQUENCIES}
          />
          {form.frequency === 'weekly' ? (
            <Select
              label="Day of Week"
              value={form.weekday}
              onChange={(e) => setForm((p) => ({ ...p, weekday: Number(e.target.value) }))}
              options={WEEKDAY_OPTIONS}
            />
          ) : form.frequency === 'monthly' ? (
            <Input
              label="Day of Month (1–31)"
              type="number"
              min="1"
              max="31"
              value={form.dayOfMonth}
              onChange={(e) => setForm((p) => ({ ...p, dayOfMonth: Number(e.target.value) || 1 }))}
              helperText="Short months clamp automatically to their last day."
            />
          ) : (
            <div className="grid-2-col" style={{ gap: 'var(--space-2)' }}>
              <Select
                label="Month"
                value={form.monthOfYear}
                onChange={(e) => setForm((p) => ({ ...p, monthOfYear: Number(e.target.value) }))}
                options={MONTH_OPTIONS}
              />
              <Input
                label="Day (1–31)"
                type="number"
                min="1"
                max="31"
                value={form.dayOfMonth}
                onChange={(e) => setForm((p) => ({ ...p, dayOfMonth: Number(e.target.value) || 1 }))}
              />
            </div>
          )}
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Preferred Delivery Time"
            required
            type="time"
            value={form.deliveryTime}
            onChange={(e) => setForm((p) => ({ ...p, deliveryTime: e.target.value }))}
            error={errors.deliveryTime}
          />
          <Select
            label="Timezone"
            value={form.timezone}
            onChange={(e) => setForm((p) => ({ ...p, timezone: e.target.value }))}
            options={TIMEZONE_OPTIONS}
          />
        </div>

        <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
          <Input
            label="Recipient Email"
            required
            type="email"
            value={form.recipientEmail}
            onChange={(e) => {
              setForm((p) => ({ ...p, recipientEmail: e.target.value }));
              setErrors((p) => ({ ...p, recipientEmail: undefined }));
            }}
            error={errors.recipientEmail}
          />
          <Select
            label="Date Coverage Window"
            value={form.coveragePeriod}
            onChange={(e) => setForm((p) => ({ ...p, coveragePeriod: e.target.value }))}
            options={COVERAGE_PERIOD_OPTIONS}
          />
        </div>

        <label
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '10px 12px',
            borderRadius: 'var(--radius-md)',
            border: '1px solid var(--border-default)',
            backgroundColor: 'var(--bg-canvas)',
            cursor: 'pointer',
          }}
        >
          <div>
            <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)' }}>Enable Schedule</div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
              Active schedules run automatically at the scheduled time via worker.py
            </div>
          </div>
          <input
            type="checkbox"
            checked={form.isEnabled}
            onChange={(e) => setForm((p) => ({ ...p, isEnabled: e.target.checked }))}
            style={{ width: 18, height: 18, accentColor: 'var(--color-primary)' }}
          />
        </label>
      </form>
    </Modal>
  );
}
