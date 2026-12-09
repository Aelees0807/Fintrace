import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { User, Sliders, Mail, Shield, Trash2, KeyRound, Lock } from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useToast } from '../hooks/useToast';
import {
  CURRENCY_OPTIONS,
  DATE_FORMAT_OPTIONS,
  REPORT_FORMATS,
  REPORT_FREQUENCIES,
} from '../utils/constants';
import { Badge, Button, Card, Input, PageHeader, Select } from '../components/common';
import { DeleteAllExpensesModal } from '../components/security/DeleteAllExpensesModal';

const TABS = [
  { id: 'profile', label: 'Profile', icon: User },
  { id: 'preferences', label: 'Preferences', icon: Sliders },
  { id: 'reports', label: 'Email Reports', icon: Mail },
  { id: 'security', label: 'Security', icon: Shield },
];

export function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    user,
    preferences,
    emailReportSettings,
    transactions,
    updateUserProfile,
    updatePreferences,
    updateEmailReportSettings,
  } = useFinance();
  const { addToast } = useToast();

  const initialTab = searchParams.get('tab');
  const [activeTab, setActiveTab] = useState(
    TABS.some((t) => t.id === initialTab) ? initialTab : 'profile'
  );

  useEffect(() => {
    const tab = searchParams.get('tab');
    if (tab && TABS.some((t) => t.id === tab)) {
      setActiveTab(tab);
    }
  }, [searchParams]);

  const switchTab = (tabId) => {
    setActiveTab(tabId);
    setSearchParams({ tab: tabId });
  };

  // Local controlled form states
  const [profileForm, setProfileForm] = useState({ name: user.name, email: user.email });
  const [prefForm, setPrefForm] = useState(preferences);
  const [reportForm, setReportForm] = useState(emailReportSettings);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);

  useEffect(() => {
    setPrefForm(preferences);
  }, [preferences]);

  const expenseCount = transactions.filter((t) => t.type === 'expense').length;

  const handleSaveProfile = (e) => {
    e.preventDefault();
    if (!profileForm.name.trim()) {
      addToast({ type: 'error', title: 'Name required', message: 'Display name cannot be empty.' });
      return;
    }
    updateUserProfile({ name: profileForm.name.trim(), email: profileForm.email.trim() });
    addToast({ type: 'success', title: 'Profile updated', message: 'Your demo profile changes were saved.' });
  };

  const handleSavePreferences = (e) => {
    e.preventDefault();
    updatePreferences(prefForm);
    addToast({ type: 'success', title: 'Preferences updated', message: 'Formatting and theme preferences applied.' });
  };

  const handleSaveEmailReports = (e) => {
    e.preventDefault();
    updateEmailReportSettings(reportForm);
    addToast({
      type: 'success',
      title: 'Report schedule saved',
      message: 'Automated email delivery activates via Resend in Phase 8.',
    });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <PageHeader
        title="Settings"
        description="Manage your profile, display preferences, scheduled email report settings, and security."
      />

      {/* Section Tabs */}
      <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
        {TABS.map(({ id, label, icon: Icon }) => (
          <Button
            key={id}
            variant={activeTab === id ? 'primary' : 'secondary'}
            size="sm"
            onClick={() => switchTab(id)}
          >
            <Icon size={15} />
            {label}
          </Button>
        ))}
      </div>

      {/* 1. PROFILE TAB */}
      {activeTab === 'profile' && (
        <Card title="Profile Information" subtitle="Account details shown across the Fintrace workspace">
          <form onSubmit={handleSaveProfile} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)', maxWidth: 560 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-4)' }}>
              <span
                className="user-avatar"
                style={{ width: 56, height: 56, fontSize: 'var(--text-lg)' }}
              >
                {user.initials}
              </span>
              <div>
                <div style={{ fontWeight: 600, fontSize: 'var(--text-md)' }}>{user.name}</div>
                <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)' }}>
                  Avatar initials update automatically from your display name
                </div>
              </div>
            </div>

            <Input
              label="Full Name"
              required
              value={profileForm.name}
              onChange={(e) => setProfileForm((p) => ({ ...p, name: e.target.value }))}
            />

            <Input
              label="Email Address"
              type="email"
              required
              value={profileForm.email}
              onChange={(e) => setProfileForm((p) => ({ ...p, email: e.target.value }))}
              helperText="In Phase 3, email changes will be verified through Supabase Auth."
            />

            <div>
              <Button type="submit" variant="primary">
                Save Profile
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* 2. PREFERENCES TAB */}
      {activeTab === 'preferences' && (
        <Card title="Display & Formatting Preferences" subtitle="Customize currency, date formatting, and visual theme">
          <form onSubmit={handleSavePreferences} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', maxWidth: 560 }}>
            <Select
              label="Display Currency"
              value={prefForm.currency}
              onChange={(e) => setPrefForm((p) => ({ ...p, currency: e.target.value }))}
              options={CURRENCY_OPTIONS.map((c) => ({ value: c.value, label: c.label }))}
              helperText="Updates currency symbol and number formatting across all screens immediately."
            />

            <Select
              label="Date Format"
              value={prefForm.dateFormat}
              onChange={(e) => setPrefForm((p) => ({ ...p, dateFormat: e.target.value }))}
              options={DATE_FORMAT_OPTIONS}
            />

            <div className="ft-field">
              <span className="ft-label">Color Theme</span>
              <div className="ft-segmented" role="group" aria-label="Color Theme">
                <button
                  type="button"
                  className={`ft-segmented-btn ${prefForm.theme === 'light' ? 'active' : ''}`}
                  onClick={() => setPrefForm((p) => ({ ...p, theme: 'light' }))}
                >
                  Light (Default)
                </button>
                <button
                  type="button"
                  className={`ft-segmented-btn ${prefForm.theme === 'dark' ? 'active' : ''}`}
                  onClick={() => setPrefForm((p) => ({ ...p, theme: 'dark' }))}
                >
                  Slate Dark
                </button>
              </div>
            </div>

            <div>
              <Button type="submit" variant="primary">
                Apply Preferences
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* 3. EMAIL REPORTS TAB */}
      {activeTab === 'reports' && (
        <Card
          title="Automated Email Reports"
          subtitle="Configure recurring financial summaries delivered to your inbox"
          action={<Badge variant="info">Scheduled Delivery in Phase 8</Badge>}
        >
          <form onSubmit={handleSaveEmailReports} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', maxWidth: 580 }}>
            <label
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '12px 14px',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-default)',
                backgroundColor: 'var(--bg-canvas)',
                cursor: 'pointer',
              }}
            >
              <div>
                <div style={{ fontWeight: 600, fontSize: 'var(--text-base)' }}>Enable Automated Email Reports</div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                  Receive periodic income, expense, and savings digests via Resend
                </div>
              </div>
              <input
                type="checkbox"
                checked={reportForm.enabled}
                onChange={(e) => setReportForm((p) => ({ ...p, enabled: e.target.checked }))}
                style={{ width: 18, height: 18, accentColor: 'var(--color-primary)' }}
              />
            </label>

            <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
              <Select
                label="Report Frequency"
                value={reportForm.frequency}
                onChange={(e) => setReportForm((p) => ({ ...p, frequency: e.target.value }))}
                options={REPORT_FREQUENCIES}
                disabled={!reportForm.enabled}
              />
              <Select
                label="Attachment Format"
                value={reportForm.format}
                onChange={(e) => setReportForm((p) => ({ ...p, format: e.target.value }))}
                options={REPORT_FORMATS}
                disabled={!reportForm.enabled}
              />
            </div>

            <div className="grid-2-col" style={{ gap: 'var(--space-3)' }}>
              <Input
                label="Preferred Delivery Time"
                type="time"
                value={reportForm.preferredTime}
                onChange={(e) => setReportForm((p) => ({ ...p, preferredTime: e.target.value }))}
                disabled={!reportForm.enabled}
              />
              <Input
                label="Recipient Email Address"
                type="email"
                value={reportForm.email}
                onChange={(e) => setReportForm((p) => ({ ...p, email: e.target.value }))}
                disabled={!reportForm.enabled}
              />
            </div>

            <div>
              <Button type="submit" variant="primary">
                Save Report Settings
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* 4. SECURITY TAB */}
      {activeTab === 'security' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)', maxWidth: 680 }}>
          <Card
            title="Password & Account Security"
            subtitle="Authentication & session protection controls"
            action={<Badge variant="neutral">Phase 3 Integration</Badge>}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                  <span
                    style={{
                      width: 38,
                      height: 38,
                      borderRadius: 'var(--radius-md)',
                      backgroundColor: 'var(--bg-subtle)',
                      color: 'var(--text-primary)',
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <KeyRound size={18} />
                  </span>
                  <div>
                    <div style={{ fontWeight: 600 }}>Account Password</div>
                    <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                      Managed by Supabase Authentication in Phase 3
                    </div>
                  </div>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    addToast({
                      type: 'info',
                      title: 'Password management in Phase 3',
                      message: 'Supabase Auth password reset & session controls connect in Phase 3.',
                    })
                  }
                >
                  <Lock size={14} /> Reset Password
                </Button>
              </div>
            </div>
          </Card>

          <Card
            title="Danger Zone"
            subtitle="Irreversible ledger operations protected by multi-step OTP verification"
            style={{ borderColor: 'var(--color-error-border)' }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 'var(--space-4)',
                flexWrap: 'wrap',
              }}
            >
              <div>
                <div style={{ fontWeight: 600, color: 'var(--color-error)' }}>Delete All Expenses</div>
                <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 2 }}>
                  Removes all {expenseCount} expense transactions while preserving income, categories, and settings.
                </p>
              </div>
              <Button variant="danger" onClick={() => setDeleteModalOpen(true)}>
                <Trash2 size={15} />
                Delete All Expenses
              </Button>
            </div>
          </Card>
        </div>
      )}

      <DeleteAllExpensesModal
        open={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        userEmail={user.email}
        expenseCount={expenseCount}
      />
    </div>
  );
}
