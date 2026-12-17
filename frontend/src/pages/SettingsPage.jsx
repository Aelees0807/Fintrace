import React, { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  User,
  Sliders,
  Bell,
  Mail,
  Shield,
  Database,
  Trash2,
  KeyRound,
  Lock,
  ArrowRight,
  Download,
  Upload,
  FileJson,
  FileSpreadsheet,
  FileText,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import { useFinance } from '../hooks/useFinance';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import {
  CURRENCY_OPTIONS,
  DATE_FORMAT_OPTIONS,
} from '../utils/constants';
import { formatCurrency } from '../utils/formatters';
import { Badge, Button, Card, Input, PageHeader, Select, UserAvatar } from '../components/common';
import { DeleteAllExpensesModal } from '../components/security/DeleteAllExpensesModal';
import { NotificationPreferences } from '../components/notifications/NotificationPreferences';
import { securityService } from '../services/securityService';
import {
  dataManagementService,
  parseAndValidateBackupFile,
} from '../services/dataManagementService';

const TABS = [
  { id: 'profile', label: 'Profile', icon: User },
  { id: 'preferences', label: 'Preferences', icon: Sliders },
  { id: 'notifications', label: 'Notifications', icon: Bell },
  { id: 'reports', label: 'Email Reports', icon: Mail },
  { id: 'data', label: 'Data Management', icon: Database },
  { id: 'security', label: 'Security', icon: Shield },
];

export function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    user,
    preferences,
    transactions,
    updateUserProfile,
    updatePreferences,
    bumpDataVersionAndRefresh,
  } = useFinance();
  const { requestPasswordReset } = useAuth();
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
  const [profileForm, setProfileForm] = useState({
    name: user.name,
    email: user.email,
    avatarUrl: user.avatarUrl || '',
  });
  const [prefForm, setPrefForm] = useState(preferences);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);

  // Phase 9 Data Management state
  const [deletionStatus, setDeletionStatus] = useState(null);
  const [statusLoading, setStatusLoading] = useState(false);
  const [exportingFormat, setExportingFormat] = useState(null);
  const [backingUp, setBackingUp] = useState(false);

  const [restoreFileName, setRestoreFileName] = useState('');
  const [restoreBackupObj, setRestoreBackupObj] = useState(null);
  const [restoreConflictMode, setRestoreConflictMode] = useState('skip');
  const [restorePreview, setRestorePreview] = useState(null);
  const [restoreError, setRestoreError] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [restoreResult, setRestoreResult] = useState(null);

  const loadDeletionStatus = useCallback(async () => {
    setStatusLoading(true);
    try {
      const status = await securityService.getDeletionStatus();
      setDeletionStatus(status);
    } catch {
      // Keep UI usable even if status probe fails transiently
    } finally {
      setStatusLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === 'data' || activeTab === 'security') {
      loadDeletionStatus();
    }
  }, [activeTab, loadDeletionStatus]);

  useEffect(() => {
    setProfileForm({
      name: user.name,
      email: user.email,
      avatarUrl: user.avatarUrl || '',
    });
  }, [user]);

  useEffect(() => {
    setPrefForm(preferences);
  }, [preferences]);

  const fallbackExpenseCount = transactions.filter((t) => t.type === 'expense').length;
  const expenseCount = deletionStatus?.counts?.expenses ?? fallbackExpenseCount;
  const incomeCount = deletionStatus?.counts?.income ?? transactions.filter((t) => t.type === 'income').length;

  const handleExportPersonalData = async (fmt) => {
    setExportingFormat(fmt);
    try {
      const fileName = await dataManagementService.exportPersonalData(fmt);
      addToast({
        type: 'success',
        title: 'Personal data exported',
        message: `Downloaded ${fileName}.`,
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Export failed',
        message: err.message || 'Unable to export personal financial data.',
      });
    } finally {
      setExportingFormat(null);
    }
  };

  const handleDownloadBackup = async () => {
    setBackingUp(true);
    try {
      const fileName = await dataManagementService.downloadBackup();
      addToast({
        type: 'success',
        title: 'Backup created',
        message: `Saved encrypted-secret-free JSON backup (${fileName}).`,
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Backup failed',
        message: err.message || 'Unable to generate JSON backup.',
      });
    } finally {
      setBackingUp(false);
    }
  };

  const runBackupPreview = useCallback(
    async (backupObj, mode) => {
      if (!backupObj) return;
      setPreviewLoading(true);
      setRestoreError('');
      setRestorePreview(null);
      setRestoreResult(null);
      try {
        const preview = await dataManagementService.previewRestore(backupObj, mode);
        setRestorePreview(preview);
      } catch (err) {
        setRestoreError(err.message || 'Invalid backup file structure.');
      } finally {
        setPreviewLoading(false);
      }
    },
    []
  );

  const handleBackupFileSelect = async (e) => {
    const file = e.target.files?.[0];
    setRestoreResult(null);
    setRestorePreview(null);
    setRestoreError('');
    setRestoreBackupObj(null);
    setRestoreFileName(file ? file.name : '');
    if (!file) return;

    try {
      const parsed = await parseAndValidateBackupFile(file);
      setRestoreBackupObj(parsed);
      await runBackupPreview(parsed, restoreConflictMode);
    } catch (err) {
      setRestoreError(err.message || 'Unable to read selected backup file.');
    }
  };

  const handleConflictModeChange = async (nextMode) => {
    setRestoreConflictMode(nextMode);
    if (restoreBackupObj) {
      await runBackupPreview(restoreBackupObj, nextMode);
    }
  };

  const handleConfirmRestore = async () => {
    if (!restoreBackupObj || !restorePreview?.valid || restoring) return;
    setRestoring(true);
    setRestoreError('');
    try {
      const outcome = await dataManagementService.executeRestore(restoreBackupObj, {
        conflictMode: restoreConflictMode,
        confirm: true,
      });
      setRestoreResult(outcome);
      await Promise.all([bumpDataVersionAndRefresh(), loadDeletionStatus()]);
      addToast({
        type: 'success',
        title: 'Backup restored',
        message: 'Your Fintrace backup has been imported transactionally.',
      });
    } catch (err) {
      setRestoreError(err.message || 'Backup restoration failed and was safely rolled back.');
      addToast({
        type: 'error',
        title: 'Restore aborted',
        message: err.message || 'Database transaction rolled back safely.',
      });
    } finally {
      setRestoring(false);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    if (!profileForm.name.trim()) {
      addToast({ type: 'error', title: 'Name required', message: 'Display name cannot be empty.' });
      return;
    }
    setSavingProfile(true);
    try {
      await updateUserProfile({
        name: profileForm.name.trim(),
        avatarUrl: profileForm.avatarUrl.trim() || null,
      });
      addToast({ type: 'success', title: 'Profile updated', message: 'Your profile changes were saved to Supabase.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: err.message || 'Could not update profile.' });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSavePreferences = async (e) => {
    e.preventDefault();
    setSavingPrefs(true);
    try {
      await updatePreferences(prefForm);
      addToast({ type: 'success', title: 'Preferences updated', message: 'Formatting and theme preferences saved.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: err.message || 'Could not save preferences.' });
    } finally {
      setSavingPrefs(false);
    }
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
              <UserAvatar name={user.name} initials={user.initials} avatarUrl={profileForm.avatarUrl || null} size={56} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 'var(--text-md)' }}>{user.name}</div>
                <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)' }}>
                  Avatar image URL optional — falls back to your initials automatically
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
              label="Avatar Image URL (Optional)"
              type="url"
              placeholder="https://example.com/avatar.png"
              value={profileForm.avatarUrl}
              onChange={(e) => setProfileForm((p) => ({ ...p, avatarUrl: e.target.value }))}
            />

            <Input
              label="Verified Email Address"
              type="email"
              value={profileForm.email}
              disabled
              helperText="Authenticated identity managed by Supabase Auth."
            />

            <div>
              <Button type="submit" variant="primary" disabled={savingProfile}>
                {savingProfile ? 'Saving...' : 'Save Profile'}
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
              <Button type="submit" variant="primary" disabled={savingPrefs}>
                {savingPrefs ? 'Applying...' : 'Apply Preferences'}
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* 3. NOTIFICATIONS TAB */}
      {activeTab === 'notifications' && <NotificationPreferences />}

      {/* 4. EMAIL REPORTS TAB */}
      {activeTab === 'reports' && (
        <Card
          title="Automated Email Reports"
          subtitle="Manage weekly, monthly, and yearly Resend deliveries from the Reports workspace"
          action={<Badge variant="success">Live Resend Integration</Badge>}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', maxWidth: 580 }}>
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
              Automated email report schedules support multiple frequencies (weekly, monthly, yearly), custom delivery times
              and timezones (default <code>Asia/Kolkata</code>), PDF/Excel/CSV attachments via Resend, and delivery history logs.
            </p>
            <div>
              <Link to="/reports?tab=schedules">
                <Button variant="primary">
                  <Mail size={15} />
                  Configure Scheduled Email Reports
                  <ArrowRight size={15} />
                </Button>
              </Link>
            </div>
          </div>
        </Card>
      )}

      {/* 4. DATA MANAGEMENT TAB */}
      {activeTab === 'data' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)', maxWidth: 820 }}>
          {/* A. Personal Data Export */}
          <Card
            title="Personal Financial Data Export"
            subtitle="Download your personal transactions, categories, budgets, recurring schedules, and report settings"
            action={<Badge variant="info">Authenticated Account Only</Badge>}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
              <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
                Export your Fintrace ledger and settings cleanly. Credentials, passwords, session tokens, and OTP hashes are never included.
              </p>
              <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(exportingFormat)}
                  onClick={() => handleExportPersonalData('json')}
                >
                  <FileJson size={15} />
                  {exportingFormat === 'json' ? 'Exporting JSON...' : 'Export JSON'}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(exportingFormat)}
                  onClick={() => handleExportPersonalData('csv')}
                >
                  <FileText size={15} />
                  {exportingFormat === 'csv' ? 'Exporting CSV...' : 'Export CSV Ledger'}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(exportingFormat)}
                  onClick={() => handleExportPersonalData('excel')}
                >
                  <FileSpreadsheet size={15} />
                  {exportingFormat === 'excel' ? 'Exporting Excel...' : 'Export Excel (.xlsx)'}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(exportingFormat)}
                  onClick={() => handleExportPersonalData('pdf')}
                >
                  <Download size={15} />
                  {exportingFormat === 'pdf' ? 'Generating PDF...' : 'Export PDF Statement'}
                </Button>
              </div>
            </div>
          </Card>

          {/* B. Structured JSON Backup */}
          <Card
            title="Full Financial Backup"
            subtitle="Create a versioned JSON snapshot before clearing expenses or migrating records"
            action={<Badge variant="success">Version 1.0 JSON</Badge>}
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
              <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', maxWidth: 520, lineHeight: 1.55 }}>
                Includes income transactions, expense transactions, categories, budgets, recurring schedules, report schedules,
                and currency/timezone preferences. Excludes authentication credentials and OTP hashes.
              </div>
              <Button variant="primary" disabled={backingUp} onClick={handleDownloadBackup}>
                <Download size={15} />
                {backingUp ? 'Preparing Backup...' : 'Download JSON Backup'}
              </Button>
            </div>
          </Card>

          {/* C. Backup Restore */}
          <Card
            title="Restore from Backup"
            subtitle="Validate, preview conflicts, and atomically import a previous Fintrace JSON backup"
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
                  gap: 'var(--space-4)',
                  alignItems: 'end',
                }}
              >
                <div className="ft-field">
                  <label htmlFor="ft-backup-upload" className="ft-label">
                    Select Fintrace Backup File (.json, max 5 MB)
                  </label>
                  <input
                    id="ft-backup-upload"
                    type="file"
                    accept=".json,application/json"
                    onChange={handleBackupFileSelect}
                    className="ft-input"
                    style={{ padding: '8px 10px' }}
                  />
                  {restoreFileName && (
                    <span className="ft-helper-text">Selected: {restoreFileName}</span>
                  )}
                </div>

                <Select
                  label="Duplicate Record Handling"
                  value={restoreConflictMode}
                  onChange={(e) => handleConflictModeChange(e.target.value)}
                  options={[
                    { value: 'skip', label: 'Skip Existing Duplicates Safely (Recommended)' },
                    { value: 'error', label: 'Abort Restore If Any Duplicate Exists' },
                  ]}
                  helperText="Existing records are never silently overwritten."
                />
              </div>

              {previewLoading && (
                <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
                  Validating backup schema, monetary amounts, and category references...
                </div>
              )}

              {restoreError && (
                <div
                  role="alert"
                  style={{
                    padding: 'var(--space-3)',
                    borderRadius: 'var(--radius-md)',
                    backgroundColor: 'var(--color-error-bg)',
                    border: '1px solid var(--color-error-border)',
                    color: 'var(--color-error)',
                    fontSize: 'var(--text-sm)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <AlertCircle size={16} />
                  <span>{restoreError}</span>
                </div>
              )}

              {restorePreview?.valid && (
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
                  <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                    <strong>Restore Preview Summary</strong>
                    <Badge variant="info">
                      Backup v{restorePreview.backup_version} ({restorePreview.schema_version})
                    </Badge>
                  </div>

                  <div
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
                      gap: 'var(--space-3)',
                    }}
                  >
                    {[
                      { key: 'categories', label: 'Categories' },
                      { key: 'budgets', label: 'Budgets' },
                      { key: 'recurring_transactions', label: 'Recurring' },
                      { key: 'transactions', label: 'Transactions' },
                      { key: 'report_preferences', label: 'Report Schedules' },
                    ].map(({ key, label }) => {
                      const row = restorePreview.summary?.[key] || { total: 0, to_import: 0, duplicates_skipped: 0 };
                      return (
                        <div
                          key={key}
                          style={{
                            padding: 'var(--space-3)',
                            borderRadius: 'var(--radius-sm)',
                            backgroundColor: 'var(--bg-surface)',
                            border: '1px solid var(--border-subtle)',
                          }}
                        >
                          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>{label}</div>
                          <div style={{ fontWeight: 700, fontSize: 'var(--text-md)', marginTop: 2 }}>
                            +{row.to_import} to import
                          </div>
                          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                            {row.duplicates_skipped} duplicate(s) skipped
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {restorePreview.sample_transactions?.length > 0 && (
                    <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                      <strong>Sample Transactions in Backup:</strong>
                      <ul style={{ margin: '4px 0 0 18px', padding: 0 }}>
                        {restorePreview.sample_transactions.map((txn, idx) => (
                          <li key={idx}>
                            {txn.transaction_date} — {txn.title} ({txn.transaction_type}) —{' '}
                            {formatCurrency(txn.amount, preferences.currency)}{' '}
                            {txn.duplicate ? '[Duplicate]' : '[New]'}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {restorePreview.warnings?.length > 0 && (
                    <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-warning)' }}>
                      {restorePreview.warnings.map((w, idx) => (
                        <div key={idx}>{w}</div>
                      ))}
                    </div>
                  )}

                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 'var(--space-3)' }}>
                    <Button
                      variant="primary"
                      disabled={restoring || (restoreConflictMode === 'error' && restorePreview.total_duplicates > 0)}
                      onClick={handleConfirmRestore}
                    >
                      <Upload size={15} />
                      {restoring ? 'Importing Transactionally...' : `Confirm & Restore (${restorePreview.total_to_import} new)`}
                    </Button>
                  </div>
                </div>
              )}

              {restoreResult?.restored && (
                <div
                  style={{
                    padding: 'var(--space-3)',
                    borderRadius: 'var(--radius-md)',
                    backgroundColor: 'var(--color-success-bg)',
                    border: '1px solid var(--color-success-border)',
                    color: 'var(--color-success)',
                    fontSize: 'var(--text-sm)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <CheckCircle2 size={16} />
                  <span>Backup import committed atomically. All workspace screens have been refreshed.</span>
                </div>
              )}
            </div>
          </Card>

          {/* D. Delete All Expenses (OTP Protected) */}
          <Card
            title="Delete All Expenses"
            subtitle="OTP-verified atomic removal of all expense transactions"
            action={<Badge variant="error">OTP Required</Badge>}
            style={{ borderColor: 'var(--color-error-border)' }}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 'var(--space-4)',
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ maxWidth: 540 }}>
                  <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                    Permanently deletes all{' '}
                    <strong>{statusLoading ? '...' : expenseCount}</strong> expense transactions (including previously
                    generated recurring expense entries). Your <strong>{incomeCount}</strong> income transactions,
                    categories, budgets, recurring schedules, and email report settings remain untouched.
                  </p>
                  {deletionStatus?.last_deletion?.consumed_at && (
                    <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                      Last expense reset: {String(deletionStatus.last_deletion.consumed_at).slice(0, 10)} (
                      {deletionStatus.last_deletion.deleted_expense_count ?? 0} expenses removed)
                    </div>
                  )}
                </div>
                <Button variant="danger" onClick={() => setDeleteModalOpen(true)}>
                  <Trash2 size={15} />
                  Delete All Expenses
                </Button>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* 5. SECURITY TAB */}
      {activeTab === 'security' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)', maxWidth: 680 }}>
          <Card
            title="Password & Account Security"
            subtitle="Authentication & session protection controls"
            action={<Badge variant="success">Supabase Auth Active</Badge>}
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
                      Send a password recovery link to {user.email}
                    </div>
                  </div>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={async () => {
                    try {
                      await requestPasswordReset(user.email);
                      addToast({
                        type: 'success',
                        title: 'Password reset link sent',
                        message: `Check ${user.email} to update your password.`,
                      });
                    } catch (err) {
                      addToast({
                        type: 'error',
                        title: 'Reset failed',
                        message: err.message || 'Unable to send reset email.',
                      });
                    }
                  }}
                >
                  <Lock size={14} /> Send Reset Link
                </Button>
              </div>
            </div>
          </Card>

          <Card
            title="Danger Zone"
            subtitle="Irreversible ledger operations protected by 6-digit Resend OTP verification"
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
                  Removes all {expenseCount} expense transactions while preserving {incomeCount} income records, categories, budgets, and recurring schedules.
                </p>
              </div>
              <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
                <Button variant="secondary" size="sm" onClick={() => switchTab('data')}>
                  Open Data Management
                </Button>
                <Button variant="danger" onClick={() => setDeleteModalOpen(true)}>
                  <Trash2 size={15} />
                  Delete All Expenses
                </Button>
              </div>
            </div>
          </Card>
        </div>
      )}

      <DeleteAllExpensesModal
        open={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        userEmail={user.email}
        expenseCount={expenseCount}
        incomeCount={incomeCount}
        onSuccess={async (res) => {
          await Promise.all([bumpDataVersionAndRefresh(), loadDeletionStatus()]);
          addToast({
            type: 'success',
            title: 'Expenses deleted',
            message: res?.message || 'All expense transactions have been successfully deleted.',
          });
        }}
      />
    </div>
  );
}
