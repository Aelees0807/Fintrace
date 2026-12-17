import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  LockKeyhole,
  MailCheck,
  RefreshCw,
  ShieldAlert,
  Trash2,
} from 'lucide-react';
import { Badge, Button, Input, Modal, OtpInput } from '../common';
import { securityService } from '../../services/securityService';

function formatCountdown(seconds) {
  const safe = Math.max(0, Number(seconds) || 0);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${mins}:${String(secs).padStart(2, '0')}`;
}

/**
 * Phase 9 Multi-Step Expense Deletion Workflow:
 * Step 1: Initial Warning + Typed "DELETE" confirmation
 * Step 2: Request & Verify 6-digit email OTP (5-min expiry, 60s resend cooldown, 5 max attempts)
 * Step 3: Final Deletion Confirmation using server-issued short-lived authorization_id (in-memory only)
 * Step 4: Success screen + workspace data refresh
 */
export function DeleteAllExpensesModal({
  open,
  onClose,
  userEmail,
  expenseCount = 0,
  incomeCount = 0,
  onSuccess,
}) {
  const [step, setStep] = useState(1); // 1: Warning+DELETE, 2: OTP, 3: Final Confirm, 4: Success
  const [confirmText, setConfirmText] = useState('');
  const [otpValue, setOtpValue] = useState('');

  // Server-bound challenge & authorization state kept strictly in memory (never storage)
  const [challengeId, setChallengeId] = useState(null);
  const [maskedEmail, setMaskedEmail] = useState('');
  const [authorizationId, setAuthorizationId] = useState(null);

  const [expirySeconds, setExpirySeconds] = useState(0);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);
  const [attemptsRemaining, setAttemptsRemaining] = useState(5);
  const [resendsRemaining, setResendsRemaining] = useState(3);

  const [requestingOtp, setRequestingOtp] = useState(false);
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  const [deletingExpenses, setDeletingExpenses] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [resultSummary, setResultSummary] = useState(null);

  useEffect(() => {
    if (!open) return;
    setStep(1);
    setConfirmText('');
    setOtpValue('');
    setChallengeId(null);
    setMaskedEmail('');
    setAuthorizationId(null);
    setExpirySeconds(0);
    setCooldownSeconds(0);
    setAttemptsRemaining(5);
    setResendsRemaining(3);
    setRequestingOtp(false);
    setVerifyingOtp(false);
    setDeletingExpenses(false);
    setErrorMsg('');
    setResultSummary(null);
  }, [open]);

  const timersActive = open && step === 2 && (expirySeconds > 0 || cooldownSeconds > 0);

  // Countdown tick for OTP expiry (5 min) and resend cooldown (60s)
  useEffect(() => {
    if (!timersActive) return undefined;
    const timer = window.setInterval(() => {
      setExpirySeconds((prev) => (prev > 0 ? prev - 1 : 0));
      setCooldownSeconds((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [timersActive]);

  const canRequestOtp = confirmText === 'DELETE' && !requestingOtp;
  const otpReady = /^\d{6}$/.test(otpValue) && !verifyingOtp && expirySeconds > 0 && attemptsRemaining > 0;
  const busy = requestingOtp || verifyingOtp || deletingExpenses;

  const handleRequestOtp = async () => {
    if (requestingOtp) return;
    setErrorMsg('');
    setRequestingOtp(true);
    try {
      const data = await securityService.requestOtp('DELETE_ALL_EXPENSES');
      setChallengeId(data.challenge_id);
      setMaskedEmail(data.masked_email || userEmail || '');
      setExpirySeconds(Number(data.expires_in_seconds ?? 300));
      setCooldownSeconds(Number(data.resend_cooldown_seconds ?? 60));
      setAttemptsRemaining(Number(data.attempts_remaining ?? 5));
      setResendsRemaining(Number(data.resends_remaining ?? 0));
      setOtpValue('');
      setAuthorizationId(null);
      setStep(2);
    } catch (err) {
      if (err?.details?.retry_after_seconds) {
        setCooldownSeconds(Number(err.details.retry_after_seconds));
      }
      setErrorMsg(err?.message || 'Unable to send security verification OTP. Please try again.');
    } finally {
      setRequestingOtp(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    if (e) e.preventDefault();
    if (!challengeId || !/^\d{6}$/.test(otpValue) || verifyingOtp) return;
    setErrorMsg('');
    setVerifyingOtp(true);
    try {
      const data = await securityService.verifyOtp({
        challengeId,
        otp: otpValue,
        purpose: 'DELETE_ALL_EXPENSES',
      });
      if (!data?.verified || !data?.authorization_id) {
        throw new Error('Verification did not return a valid server authorization.');
      }
      setAuthorizationId(data.authorization_id);
      setStep(3);
    } catch (err) {
      if (err?.details?.attempts_remaining !== undefined) {
        setAttemptsRemaining(Number(err.details.attempts_remaining));
      } else if (err?.code === 'MAX_ATTEMPTS_EXCEEDED') {
        setAttemptsRemaining(0);
      }
      setErrorMsg(err?.message || 'OTP verification failed. Please check the 6-digit code.');
    } finally {
      setVerifyingOtp(false);
    }
  };

  const handleConfirmDeletion = async () => {
    if (!authorizationId || deletingExpenses) return;
    setErrorMsg('');
    setDeletingExpenses(true);
    try {
      const res = await securityService.deleteAllExpenses(authorizationId);
      setAuthorizationId(null); // clear consumed single-use token from memory immediately
      setChallengeId(null);
      setResultSummary(res);
      setStep(4);
      if (onSuccess) {
        await onSuccess(res);
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to delete expense transactions. Please try again.');
    } finally {
      setDeletingExpenses(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={busy ? undefined : onClose}
      title="Delete All Expenses"
      subtitle={
        step === 1
          ? 'Step 1 of 4 — Warning & Confirmation'
          : step === 2
            ? 'Step 2 of 4 — Email OTP Verification'
            : step === 3
              ? 'Step 3 of 4 — Final Deletion Authorization'
              : 'Step 4 of 4 — Deletion Complete'
      }
      size="sm"
      footer={
        <>
          {step < 4 && (
            <Button variant="secondary" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
          )}
          {step === 1 && (
            <Button
              variant="danger"
              disabled={!canRequestOtp}
              onClick={handleRequestOtp}
            >
              {requestingOtp ? 'Sending OTP...' : 'Send Verification Code'}
            </Button>
          )}
          {step === 2 && (
            <Button
              variant="primary"
              disabled={!otpReady}
              onClick={handleVerifyOtp}
            >
              {verifyingOtp ? 'Verifying...' : 'Verify 6-Digit OTP'}
            </Button>
          )}
          {step === 3 && (
            <Button
              variant="danger"
              disabled={deletingExpenses || !authorizationId}
              onClick={handleConfirmDeletion}
            >
              <Trash2 size={15} />
              {deletingExpenses ? 'Deleting Expenses...' : 'Permanently Delete All Expenses'}
            </Button>
          )}
          {step === 4 && (
            <Button variant="primary" onClick={onClose}>
              Done
            </Button>
          )}
        </>
      }
    >
      {/* STEP 1: Initial Warning + Typed DELETE confirmation */}
      {step === 1 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div
            style={{
              padding: 'var(--space-3)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-error-bg)',
              border: '1px solid var(--color-error-border)',
              display: 'flex',
              gap: 'var(--space-3)',
              alignItems: 'flex-start',
            }}
          >
            <AlertTriangle size={20} style={{ color: 'var(--color-error)', flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)', lineHeight: 1.5 }}>
              <strong>Irreversible Destructive Action:</strong> This will permanently erase all{' '}
              <strong>{expenseCount}</strong> expense transactions from your Fintrace ledger (including past
              recurring expense entries).
            </div>
          </div>

          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
            <strong style={{ color: 'var(--text-primary)' }}>Impact &amp; Preserved Records:</strong>
            <ul style={{ margin: '6px 0 0 18px', padding: 0 }}>
              <li>
                <strong>Preserved:</strong> All {incomeCount} income transactions remain untouched.
              </li>
              <li>
                <strong>Preserved:</strong> User profile, categories, budget configs, recurring schedules, and email report settings.
              </li>
              <li>
                <strong>Updated:</strong> Budget utilization and analytics charts will recalculate without deleted expenses; existing financial reports may no longer match prior totals.
              </li>
              <li>
                <strong>Undone only via backup:</strong> Export a JSON backup in Data Management first if needed.
              </li>
            </ul>
          </div>

          <Input
            label="Type DELETE to confirm and send email OTP"
            required
            placeholder="DELETE"
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            helperText="Exact uppercase word DELETE required before OTP dispatch."
          />

          {errorMsg && (
            <div className="ft-error-text" role="alert">
              {errorMsg}
            </div>
          )}
        </div>
      )}

      {/* STEP 2: 6-Digit OTP Verification */}
      {step === 2 && (
        <form onSubmit={handleVerifyOtp} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div
            style={{
              padding: 'var(--space-3)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-info-bg)',
              border: '1px solid var(--color-info-border)',
              display: 'flex',
              gap: 'var(--space-3)',
              alignItems: 'flex-start',
            }}
          >
            <MailCheck size={20} style={{ color: 'var(--color-info)', flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)', lineHeight: 1.5 }}>
              <div>
                We sent a 6-digit security verification code to <strong>{maskedEmail}</strong>.
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 6, alignItems: 'center' }}>
                <Badge variant={expirySeconds > 0 ? 'info' : 'error'}>
                  <Clock size={12} style={{ marginRight: 4 }} />
                  {expirySeconds > 0 ? `Expires in ${formatCountdown(expirySeconds)}` : 'Code Expired'}
                </Badge>
                <span style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                  Attempts remaining: <strong>{attemptsRemaining}</strong>
                </span>
              </div>
            </div>
          </div>

          <OtpInput
            label="Enter 6-Digit Security Code"
            length={6}
            value={otpValue}
            onChange={(val) => {
              setOtpValue(val);
              if (errorMsg) setErrorMsg('');
            }}
            disabled={verifyingOtp || attemptsRemaining <= 0 || expirySeconds <= 0}
            error={errorMsg || undefined}
            helperText="Paste all 6 digits or enter each digit. Valid for 5 minutes."
          />

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
              flexWrap: 'wrap',
              fontSize: 'var(--text-xs)',
              color: 'var(--text-secondary)',
            }}
          >
            <span>Resends remaining: {resendsRemaining}</span>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={cooldownSeconds > 0 || requestingOtp || resendsRemaining <= 0}
              onClick={handleRequestOtp}
            >
              <RefreshCw size={13} />
              {requestingOtp
                ? 'Sending...'
                : cooldownSeconds > 0
                  ? `Resend in ${cooldownSeconds}s`
                  : 'Resend OTP'}
            </Button>
          </div>
        </form>
      )}

      {/* STEP 3: Final Atomic Confirmation */}
      {step === 3 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div
            style={{
              padding: 'var(--space-4)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-warning-bg)',
              border: '1px solid var(--color-warning-border)',
              display: 'flex',
              gap: 'var(--space-3)',
              alignItems: 'flex-start',
            }}
          >
            <LockKeyhole size={20} style={{ color: 'var(--color-warning)', flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)', lineHeight: 1.55 }}>
              <strong>OTP Verified — Ready for Final Confirmation</strong>
              <p style={{ margin: '6px 0 0 0', color: 'var(--text-secondary)' }}>
                Click <strong>Permanently Delete All Expenses</strong> below to execute the single atomic database
                transaction deleting all expense records while preserving your {incomeCount} income transactions,
                categories, budgets, recurring schedules, and preferences.
              </p>
            </div>
          </div>

          {errorMsg && (
            <div
              style={{
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--color-error-bg)',
                border: '1px solid var(--color-error-border)',
                color: 'var(--color-error)',
                fontSize: 'var(--text-sm)',
              }}
              role="alert"
            >
              <ShieldAlert size={15} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
              {errorMsg}
            </div>
          )}
        </div>
      )}

      {/* STEP 4: Success */}
      {step === 4 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div
            style={{
              padding: 'var(--space-4)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-success-bg)',
              border: '1px solid var(--color-success-border)',
              display: 'flex',
              gap: 'var(--space-3)',
              alignItems: 'flex-start',
            }}
          >
            <CheckCircle2 size={22} style={{ color: 'var(--color-success)', flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)', lineHeight: 1.55 }}>
              <strong>
                {resultSummary?.message || 'All expense transactions have been successfully deleted.'}
              </strong>
              <ul style={{ margin: '8px 0 0 18px', padding: 0, color: 'var(--text-secondary)' }}>
                <li>
                  Expenses removed: <strong>{resultSummary?.deleted_expenses_count ?? expenseCount}</strong>
                </li>
                <li>
                  Income records preserved:{' '}
                  <strong>{resultSummary?.preserved_income_count ?? incomeCount}</strong>
                </li>
                <li>Categories, budgets, and recurring schedules remain intact.</li>
              </ul>
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
}
