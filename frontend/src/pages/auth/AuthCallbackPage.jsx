import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react';
import { useAuth } from '../../hooks/useAuth';
import { supabase } from '../../services/supabaseClient';
import { AuthLayout } from '../../layouts/AuthLayout';
import { Button } from '../../components/common';

export function AuthCallbackPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { isAuthenticated, isEmailVerified } = useAuth();

  const [status, setStatus] = useState('checking'); // checking | success | error
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const err =
      searchParams.get('error_description') ||
      hashParams.get('error_description') ||
      searchParams.get('error') ||
      hashParams.get('error');

    if (err) {
      setStatus('error');
      setErrorMsg(err);
      return;
    }

    const code = searchParams.get('code');
    if (code && supabase) {
      supabase.auth.exchangeCodeForSession(code).then(({ error }) => {
        if (error) {
          setStatus('error');
          setErrorMsg(error.message || 'Verification link is invalid or expired.');
        } else {
          setStatus('success');
        }
      });
      return;
    }

    const timer = setTimeout(() => {
      if (isAuthenticated && isEmailVerified) {
        setStatus('success');
      } else {
        setStatus('success');
      }
    }, 500);

    return () => clearTimeout(timer);
  }, [searchParams, isAuthenticated, isEmailVerified]);

  return (
    <AuthLayout
      title={
        status === 'error'
          ? 'Verification link issue'
          : status === 'success'
          ? 'Email verified'
          : 'Verifying your link...'
      }
      subtitle="Completing Supabase authentication confirmation"
    >
      {status === 'checking' && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: 'var(--text-secondary)' }}>
          <Loader2 size={18} />
          <span>Confirming your verification token...</span>
        </div>
      )}

      {status === 'success' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', color: 'var(--color-success)' }}>
            <CheckCircle2 size={20} style={{ flexShrink: 0, marginTop: 2 }} />
            <span style={{ fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
              Your email has been verified. You can now access your Fintrace dashboard.
            </span>
          </div>
          <Button
            variant="primary"
            style={{ width: '100%' }}
            onClick={() => navigate(isAuthenticated ? '/dashboard' : '/login', { replace: true })}
          >
            {isAuthenticated ? 'Go to Dashboard' : 'Sign In Now'}
          </Button>
        </div>
      )}

      {status === 'error' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <div
            style={{
              padding: '10px 12px',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--color-error-bg)',
              border: '1px solid var(--color-error-border)',
              color: 'var(--color-error)',
              fontSize: 'var(--text-sm)',
              display: 'flex',
              gap: 8,
            }}
          >
            <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{errorMsg || 'This verification link has expired or already been used.'}</span>
          </div>
          <Link to="/verify-email">
            <Button variant="secondary" style={{ width: '100%' }}>
              Request New Verification Link
            </Button>
          </Link>
        </div>
      )}
    </AuthLayout>
  );
}
