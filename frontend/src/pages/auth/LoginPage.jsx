import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, AlertCircle, LogIn } from 'lucide-react';
import { useAuth } from '../../hooks/useAuth';
import { useToast } from '../../hooks/useToast';
import { AuthLayout } from '../../layouts/AuthLayout';
import { Button, Input } from '../../components/common';

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, logout } = useAuth();
  const { addToast } = useToast();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState('');
  const [unverifiedEmail, setUnverifiedEmail] = useState(false);

  const from = location.state?.from?.pathname || '/dashboard';

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');
    setUnverifiedEmail(false);

    if (!email.trim() || !password) {
      setFormError('Email and password are required.');
      return;
    }

    setSubmitting(true);
    try {
      const data = await login({ email, password });
      const loggedInUser = data?.user;
      if (loggedInUser && !loggedInUser.email_confirmed_at) {
        await logout();
        setUnverifiedEmail(true);
        setFormError('Please verify your email address with the 6-digit OTP before accessing Fintrace.');
        return;
      }

      addToast({
        type: 'success',
        title: 'Welcome back',
        message: 'Signed in securely.',
      });
      navigate(from, { replace: true });
    } catch (err) {
      const msg = err.message || 'Unable to sign in.';
      if (msg.toLowerCase().includes('email not confirmed')) {
        setUnverifiedEmail(true);
        setFormError('Your email address has not been verified yet.');
      } else {
        setFormError(msg);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Sign in to Fintrace"
      subtitle="Access your personal finance dashboard securely"
      footer={
        <span>
          New to Fintrace?{' '}
          <Link to="/register" style={{ color: 'var(--color-primary)', fontWeight: 600 }}>
            Create an account
          </Link>
        </span>
      }
    >
      <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }} noValidate>
        {formError && (
          <div
            role="alert"
            style={{
              padding: '10px 12px',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-error-bg)',
              border: '1px solid var(--color-error-border)',
              color: 'var(--color-error)',
              fontSize: 'var(--text-sm)',
              display: 'flex',
              flexDirection: 'column',
              gap: 6,
            }}
          >
            <div style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
              <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <span>{formError}</span>
            </div>
            {unverifiedEmail && (
              <Link
                to={`/verify-email?email=${encodeURIComponent(email.trim())}`}
                style={{ fontWeight: 600, textDecoration: 'underline', marginLeft: 24 }}
              >
                Resend verification email
              </Link>
            )}
          </div>
        )}

        <Input
          label="Email Address"
          required
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />

        <div className="ft-field">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <label htmlFor="login-password" className="ft-label">
              Password<span className="ft-required">*</span>
            </label>
            <Link
              to="/forgot-password"
              style={{ fontSize: 'var(--text-xs)', color: 'var(--color-primary)', fontWeight: 500 }}
            >
              Forgot password?
            </Link>
          </div>
          <div style={{ position: 'relative' }}>
            <input
              id="login-password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              placeholder="Enter your password"
              className="ft-input"
              style={{ paddingRight: 40 }}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button
              type="button"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              style={{
                position: 'absolute',
                right: 10,
                top: '50%',
                transform: 'translateY(-50%)',
                border: 'none',
                background: 'transparent',
                color: 'var(--text-muted)',
                cursor: 'pointer',
                display: 'inline-flex',
              }}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
        </div>

        <Button type="submit" variant="primary" size="lg" disabled={submitting} style={{ width: '100%', marginTop: 4 }}>
          <LogIn size={16} />
          {submitting ? 'Signing in...' : 'Sign In'}
        </Button>
      </form>
    </AuthLayout>
  );
}
