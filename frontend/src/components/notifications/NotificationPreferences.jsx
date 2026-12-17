import React, { useEffect, useState } from 'react';
import { Bell, Clock, Globe, Lock, Mail, Send, ShieldCheck } from 'lucide-react';
import { Badge, Button, Card, Input, Select, Skeleton } from '../common';
import { useFinance } from '../../hooks/useFinance';
import { useToast } from '../../hooks/useToast';
import { TIMEZONE_OPTIONS } from '../../services/reportService';
import {
  LANGUAGE_OPTIONS,
  RETENTION_OPTIONS,
  notificationPreferenceService,
} from '../../services/notificationPreferenceService';
import { ReminderSettings } from './ReminderSettings';

function ToggleRow({ id, label, description, checked, disabled = false, lockedBadge, onChange }) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 'var(--space-4)',
        padding: '10px 0',
        borderBottom: '1px solid var(--border-subtle)',
      }}
    >
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <label htmlFor={id} style={{ fontWeight: 600, fontSize: 'var(--text-sm)', cursor: disabled ? 'default' : 'pointer' }}>
            {label}
          </label>
          {lockedBadge && <Badge variant="warning">{lockedBadge}</Badge>}
        </div>
        {description && (
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 2 }}>
            {description}
          </div>
        )}
      </div>
      <input
        id={id}
        type="checkbox"
        checked={Boolean(checked)}
        disabled={disabled}
        onChange={(e) => onChange?.(e.target.checked)}
        style={{ width: 18, height: 18, cursor: disabled ? 'not-allowed' : 'pointer' }}
      />
    </div>
  );
}

export function NotificationPreferences() {
  const { notificationPrefs, updateNotificationPreferences, sendTestNotification } = useFinance();
  const { addToast } = useToast();

  const [form, setForm] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const remote = await notificationPreferenceService.get();
        if (active) setForm(remote);
      } catch {
        if (active && notificationPrefs) setForm(notificationPrefs);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [notificationPrefs]);

  if (loading || !form) {
    return (
      <Card title="Notification Preferences">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <Skeleton height={48} />
          <Skeleton height={48} />
          <Skeleton height={48} />
        </div>
      </Card>
    );
  }

  const updateField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        in_app_enabled: Boolean(form.in_app_enabled),
        email_enabled: Boolean(form.email_enabled),
        transaction_notifications: Boolean(form.transaction_notifications),
        budget_alerts: Boolean(form.budget_alerts),
        recurring_reminders: Boolean(form.recurring_reminders),
        report_notifications: Boolean(form.report_notifications),
        security_notifications: true,
        optional_activity_notifications: Boolean(form.optional_activity_notifications),
        email_budget_alerts: Boolean(form.email_budget_alerts),
        email_recurring_reminders: Boolean(form.email_recurring_reminders),
        email_report_notifications: Boolean(form.email_report_notifications),
        email_security_events: true,
        reminder_days_before: form.reminder_days_before || [0, 1, 3],
        timezone: form.timezone || 'Asia/Kolkata',
        preferred_language: form.preferred_language || 'en',
        quiet_hours_enabled: Boolean(form.quiet_hours_enabled),
        quiet_hours_start: String(form.quiet_hours_start || '22:00:00').slice(0, 5),
        quiet_hours_end: String(form.quiet_hours_end || '07:00:00').slice(0, 5),
        retention_days: Number(form.retention_days || 90),
      };
      const updated = await updateNotificationPreferences(payload);
      if (updated) setForm(updated);
      addToast({
        type: 'success',
        title: 'Notification preferences saved',
        message: 'Channel toggles, reminder timings, timezone, and quiet hours updated.',
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Save failed',
        message: err.message || 'Unable to save notification preferences.',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleSendTest = async () => {
    setTesting(true);
    try {
      const res = await sendTestNotification(form.email_enabled ? 'both' : 'in_app', 'budgets');
      addToast({
        type: 'success',
        title: 'Test notification dispatched',
        message:
          res?.email_status === 'sent'
            ? 'Sent in-app alert and test email via Resend.'
            : res?.email_status === 'deferred'
              ? 'Created in-app alert; email deferred until quiet hours end.'
              : 'Created in-app alert cleanly.',
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Test failed',
        message: err.message || 'Could not dispatch test notification.',
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)', maxWidth: 820 }}>
      {/* In-App Notifications */}
      <Card
        title="In-App Notification Channels"
        subtitle="Control alerts displayed inside the Fintrace Notification Bell and Notification Center"
        action={<Bell size={18} style={{ color: 'var(--color-primary)' }} />}
      >
        <ToggleRow
          id="pref-in-app-master"
          label="Enable In-App Notifications"
          description="Master switch for optional in-app feed notifications (mandatory security alerts still record safely)."
          checked={form.in_app_enabled}
          onChange={(v) => updateField('in_app_enabled', v)}
        />
        <ToggleRow
          id="pref-txn-notif"
          label="Transaction Activity"
          description="Notify when expenses, income, or recurring entries are recorded."
          checked={form.transaction_notifications}
          disabled={!form.in_app_enabled}
          onChange={(v) => updateField('transaction_notifications', v)}
        />
        <ToggleRow
          id="pref-budget-alerts"
          label="Budget Utilization Alerts (70% / 90% / 100% / Exceeded)"
          description="Real-time alerts when spending crosses budget thresholds."
          checked={form.budget_alerts}
          disabled={!form.in_app_enabled}
          onChange={(v) => updateField('budget_alerts', v)}
        />
        <ToggleRow
          id="pref-rec-rem"
          label="Recurring Reminders & Occurrence Outcomes"
          description="Upcoming recurring payments, income, skipped items, and generation failures."
          checked={form.recurring_reminders}
          disabled={!form.in_app_enabled}
          onChange={(v) => updateField('recurring_reminders', v)}
        />
        <ToggleRow
          id="pref-report-notif"
          label="Financial Report Notifications"
          description="Ready-to-download reports, scheduled delivery confirmations, and failures."
          checked={form.report_notifications}
          disabled={!form.in_app_enabled}
          onChange={(v) => updateField('report_notifications', v)}
        />
        <ToggleRow
          id="pref-optional-activity"
          label="Optional Edit & Delete Activity Logs"
          description="Notify on minor transaction edits and single-row deletions."
          checked={form.optional_activity_notifications}
          disabled={!form.in_app_enabled}
          onChange={(v) => updateField('optional_activity_notifications', v)}
        />
        <ToggleRow
          id="pref-security-inapp"
          label="Security & Expense Deletion Alerts"
          description="OTP verification events, backup restores, and expense reset logs remain protected."
          checked={true}
          disabled={true}
          lockedBadge="Required"
        />
      </Card>

      {/* Email Notifications */}
      <Card
        title="Email Notifications (Resend)"
        subtitle="Configure automated email alerts; mandatory verification OTP emails remain active"
        action={<Mail size={18} style={{ color: 'var(--color-primary)' }} />}
      >
        <ToggleRow
          id="pref-email-master"
          label="Enable Email Notifications"
          description="When turned off, optional alert emails stop; mandatory security OTP emails stay enabled."
          checked={form.email_enabled}
          onChange={(v) => updateField('email_enabled', v)}
        />
        <ToggleRow
          id="pref-email-budget"
          label="Budget Warnings & Exceeded Alerts"
          description="Receive branded email alerts when a budget crosses 70%, 90%, or 100%."
          checked={form.email_budget_alerts}
          disabled={!form.email_enabled}
          onChange={(v) => updateField('email_budget_alerts', v)}
        />
        <ToggleRow
          id="pref-email-rec"
          label="Upcoming Recurring Payments & Reminders"
          description="Receive email reminders according to your selected reminder days and timezone."
          checked={form.email_recurring_reminders}
          disabled={!form.email_enabled}
          onChange={(v) => updateField('email_recurring_reminders', v)}
        />
        <ToggleRow
          id="pref-email-rep"
          label="Scheduled Reports & Delivery Failures"
          description="Email confirmations and failure warnings for automated reports."
          checked={form.email_report_notifications}
          disabled={!form.email_enabled}
          onChange={(v) => updateField('email_report_notifications', v)}
        />
        <ToggleRow
          id="pref-email-sec"
          label="Mandatory Security Verification & High-Risk Alerts"
          description="OTP verification codes, all-expense deletion confirmations, and backup restore alerts."
          checked={true}
          disabled={true}
          lockedBadge="Always Active"
        />
      </Card>

      {/* Reminder Timing, Timezone & Quiet Hours */}
      <Card
        title="Reminder Schedule, Quiet Hours & General Preferences"
        subtitle="Customize timezone (default Asia/Kolkata), quiet hours, language, and notification retention"
        action={<Clock size={18} style={{ color: 'var(--color-primary)' }} />}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
          <ReminderSettings
            selectedDays={form.reminder_days_before}
            onChange={(days) => updateField('reminder_days_before', days)}
          />

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: 'var(--space-4)',
            }}
          >
            <Select
              label="Preferred Timezone"
              value={form.timezone || 'Asia/Kolkata'}
              onChange={(e) => updateField('timezone', e.target.value)}
              options={TIMEZONE_OPTIONS}
              helperText="Used for quiet hours and daily due-date reminder windows."
            />

            <Select
              label="Preferred Language"
              value={form.preferred_language || 'en'}
              onChange={(e) => updateField('preferred_language', e.target.value)}
              options={LANGUAGE_OPTIONS}
            />

            <Select
              label="Notification Retention Period"
              value={String(form.retention_days || 90)}
              onChange={(e) => updateField('retention_days', Number(e.target.value))}
              options={RETENTION_OPTIONS.map((o) => ({ value: String(o.value), label: o.label }))}
              helperText="Older notifications expire cleanly during worker maintenance."
            />
          </div>

          <div
            style={{
              padding: 'var(--space-4)',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-subtle)',
              backgroundColor: 'var(--bg-subtle)',
              display: 'flex',
              flexDirection: 'column',
              gap: 'var(--space-3)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)' }}>Quiet Hours (Do Not Disturb)</div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                  Defer non-critical email notifications during these local hours; delivery resumes automatically afterward.
                </div>
              </div>
              <input
                type="checkbox"
                aria-label="Enable Quiet Hours"
                checked={Boolean(form.quiet_hours_enabled)}
                onChange={(e) => updateField('quiet_hours_enabled', e.target.checked)}
                style={{ width: 18, height: 18 }}
              />
            </div>

            {form.quiet_hours_enabled && (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: 'var(--space-3)',
                }}
              >
                <Input
                  label="Quiet Hours Start"
                  type="time"
                  value={String(form.quiet_hours_start || '22:00').slice(0, 5)}
                  onChange={(e) => updateField('quiet_hours_start', e.target.value)}
                />
                <Input
                  label="Quiet Hours End"
                  type="time"
                  value={String(form.quiet_hours_end || '07:00').slice(0, 5)}
                  onChange={(e) => updateField('quiet_hours_end', e.target.value)}
                />
              </div>
            )}
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 12,
              flexWrap: 'wrap',
              paddingTop: 4,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
              <ShieldCheck size={14} style={{ color: 'var(--color-primary)' }} />
              <span>Mandatory security OTP emails always bypass quiet hours and opt-outs.</span>
            </div>
            <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
              <Button type="button" variant="secondary" disabled={testing} onClick={handleSendTest}>
                <Send size={14} />
                {testing ? 'Sending Test...' : 'Send Test Notification'}
              </Button>
              <Button type="submit" variant="primary" disabled={saving}>
                <Globe size={14} />
                {saving ? 'Saving...' : 'Save Preferences'}
              </Button>
            </div>
          </div>
        </div>
      </Card>
    </form>
  );
}
