import React, { useEffect, useState } from 'react';
import { AlertTriangle, ShieldAlert, CheckCircle2 } from 'lucide-react';
import { Badge, Button, Input, Modal, OtpInput } from '../common';

/**
 * PHASE 1 VISUAL CONFIRMATION EXPERIENCE ONLY.
 * No OTP dispatch, verification, or destructive deletion occurs in Phase 1.
 * Full backend Resend OTP workflow will be implemented in Phase 7.
 */
export function DeleteAllExpensesModal({ open, onClose, userEmail, expenseCount }) {
  const [step, setStep] = useState(1);
  const [confirmText, setConfirmText] = useState('');

  useEffect(() => {
    if (open) {
      setStep(1);
      setConfirmText('');
    }
  }, [open]);

  const canProceedToOtpPreview = confirmText === 'DELETE';

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Delete All Expenses"
      subtitle={`Step ${step} of 3 — Security Confirmation Flow`}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {step === 3 ? 'Close Preview' : 'Cancel'}
          </Button>
          {step === 1 && (
            <Button variant="danger" onClick={() => setStep(2)}>
              I Understand, Continue
            </Button>
          )}
          {step === 2 && (
            <Button
              variant="danger"
              disabled={!canProceedToOtpPreview}
              onClick={() => setStep(3)}
            >
              Continue to OTP Step
            </Button>
          )}
        </>
      }
    >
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
            <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
              <strong>Permanent Action:</strong> This workflow will permanently erase all{' '}
              <strong>{expenseCount}</strong> expense transactions from your ledger.
            </div>
          </div>

          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
            <strong style={{ color: 'var(--text-primary)' }}>What remains preserved:</strong>
            <ul style={{ margin: '6px 0 0 18px', padding: 0 }}>
              <li>All income transactions</li>
              <li>Your profile, custom categories, and budgets</li>
              <li>Automated email report and notification preferences</li>
            </ul>
          </div>
        </div>
      )}

      {step === 2 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
            To confirm that you want to permanently clear all expense records, type{' '}
            <strong style={{ color: 'var(--color-error)' }}>DELETE</strong> in the field below.
          </p>
          <Input
            label="Type DELETE to continue"
            required
            placeholder="DELETE"
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            helperText="Case-sensitive uppercase confirmation required."
          />
        </div>
      )}

      {step === 3 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div
            style={{
              padding: 'var(--space-4)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-info-bg)',
              border: '1px solid var(--color-info-border)',
              display: 'flex',
              gap: 'var(--space-3)',
              alignItems: 'flex-start',
            }}
          >
            <ShieldAlert size={20} style={{ color: 'var(--color-info)', flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                <strong>OTP Verification (Phase 7)</strong>
                <Badge variant="info">Phase 1 Preview</Badge>
              </div>
              In Phase 7, a single-use 6-digit OTP will be emailed via Resend to{' '}
              <strong>{userEmail}</strong> with a 10-minute expiry and 5-attempt limit.
            </div>
          </div>

          <OtpInput
            label="6-Digit Email OTP (Preview Disabled)"
            length={6}
            value=""
            disabled
            helperText="No OTP was sent and no mock expense data was deleted in Phase 1/3."
          />

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 'var(--text-xs)', color: 'var(--color-success)' }}>
            <CheckCircle2 size={15} />
            <span>Your {expenseCount} demonstration expense records remain untouched.</span>
          </div>
        </div>
      )}
    </Modal>
  );
}
