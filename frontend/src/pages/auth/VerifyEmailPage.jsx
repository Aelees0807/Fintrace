import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { MailCheck, RefreshCw, AlertTriangle, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../hooks/useAuth';
import { useToast } from '../../hooks/useToast';
import { AuthLayout } from '../../layouts/AuthLayout';
import { Button, Input, OtpInput } from '../../components/common';

const COOLDOWN_SECONDS = 60;

export function VerifyEmailPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user, resendVerificationEmail, verifyEmailOtp, isEmailVerified } = useAuth();
  const { addToast } = useToast();

  const initialEmail = searchParams.get('email') || user?.email || '';
  const urlError = searchParams.get('error_description') || searchParams.get('error') || '';

  const [email, setEmail] = useState(initialEmail);
  const [otpCode, setOtpCode] = useState('');
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    if (!email.trim()) {
      addToast({ type: 'error', title: 'Email required', message: 'Enter your registered email address.' });
      return;
    }
    if (!/^\d{6}$/.test(otpCode.trim())) {
      addToast({ type: 'error', title: 'Invalid code', message: 'Enter all 6 digits of the verification OTP from your email.' });
      return;
    }

    setVerifyingOtp(true);
    try {
      await verifyEmailOtp({ email, token: otpCode });
      addToast({
        type: 'success',
        title: 'Email verified',
        message: 'Your account is confirmed. Welcome to Fintrace!',
      });
      navigate('/dashboard', { replace: true });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Verification failed',
        message: err.message || 'The OTP code is invalid or expired.',
      });
    } finally {
      setVerifyingOtp(false);
    }
  };

  const handleResend = async (e) => {
    e.preventDefault();
    if (!email.trim()) {
      addToast({ type: 'error', title: 'Email required', message: 'Enter your registered email address.' });
      return;
    }

    setSending(true);
    try {
      await resendVerificationEmail(email);
      setCooldown(COOLDOWN_SECONDS);
      addToast({
        type: 'success',
        title: 'Verification email resent',
        message: `Check ${email.trim()} for your new verification link.`,
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Unable to resend',
        message: err.message || 'Please wait and try again.',
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <AuthLayout
      title={isEmailVerified ? 'Email verified' : 'Verify your email address'}
      subtitle="Email confirmation protects your Fintrace financial workspace"
      footer={
        <Link to="/login" style={{ color: 'var(--color-primary)', fontWeight: 600 }}>
          Back to Sign In
        </Link>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
        {urlError && (
          <div
            role="alert"
            style={{
              padding: '10px 12px',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-warning-bg)',
              border: '1px solid var(--color-warning-border)',
              color: 'var(--color-warning)',
              fontSize: 'var(--text-sm)',
              display: 'flex',
              gap: 8,
            }}
          >
            <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{urlError} Request a fresh verification link below.</span>
          </div>
        )}

        {isEmailVerified ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            <div style={{ display: 'flex', gap: 10, alignItems: 'center', color: 'var(--color-success)' }}>
              <MailCheck size={22} />
              <span style={{ fontWeight: 600 }}>Your email is verified and ready!</span>
            </div>
            <Link to="/dashboard">
              <Button variant="primary" style={{ width: '100%' }}>
                Continue to Dashboard
              </Button>
            </Link>
          </div>
        ) : (
          <>
            <div
              style={{
                padding: 'var(--space-4)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--color-primary-soft)',
                border: '1px solid var(--color-primary-border)',
                display: 'flex',
                gap: 'var(--space-3)',
                alignItems: 'flex-start',
              }}
            >
              <MailCheck size={20} style={{ color: 'var(--color-primary)', flexShrink: 0, marginTop: 2 }} />
              <div style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)', lineHeight: 1.55 }}>
                We sent a confirmation link and 6-digit OTP to <strong>{email || 'your email address'}</strong>.
                Click the button in your email or enter the 6-digit code below.
              </div>
            </div>

            <form onSubmit={handleVerifyOtp} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
              <Input
                label="Registered Email"
                type="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <OtpInput
                label="6-Digit Verification OTP"
                length={6}
                value={otpCode}
                onChange={setOtpCode}
                helperText="Paste or type the 6-digit code from your email."
              />
              <Button type="submit" variant="primary" disabled={verifyingOtp} style={{ width: '100%' }}>
                <ShieldCheck size={16} />
                {verifyingOtp ? 'Verifying OTP...' : 'Verify with 6-Digit OTP'}
              </Button>
            </form>

            <div style={{ height: 1, backgroundColor: 'var(--border-default)' }} />

            <form onSubmit={handleResend}>
              <Button
                type="submit"
                variant="secondary"
                disabled={sending || cooldown > 0}
                style={{ width: '100%' }}
              >
                <RefreshCw size={15} />
                {cooldown > 0
                  ? `Resend available in ${cooldown}s`
                  : sending
                  ? 'Sending link...'
                  : 'Resend Verification Email'}
              </Button>
            </form>
          </>
        )}
      </div>
    </AuthLayout>
  );
}
