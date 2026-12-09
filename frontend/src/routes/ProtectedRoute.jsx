import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { TrendingUp } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';

function AuthLoadingScreen() {
  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 'var(--space-3)',
        backgroundColor: 'var(--bg-canvas)',
        color: 'var(--text-secondary)',
      }}
      role="status"
      aria-label="Checking authentication session"
    >
      <span className="brand-icon" style={{ width: 42, height: 42 }}>
        <TrendingUp size={20} strokeWidth={2.5} />
      </span>
      <span style={{ fontSize: 'var(--text-sm)', fontWeight: 500 }}>Verifying session...</span>
    </div>
  );
}

export function ProtectedRoute() {
  const location = useLocation();
  const { loading, isAuthenticated, isEmailVerified, user } = useAuth();

  if (loading) {
    return <AuthLoadingScreen />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (!isEmailVerified) {
    const emailQuery = user?.email ? `?email=${encodeURIComponent(user.email)}` : '';
    return <Navigate to={`/verify-email${emailQuery}`} replace />;
  }

  return <Outlet />;
}

export function PublicOnlyRoute() {
  const { loading, isAuthenticated, isEmailVerified } = useAuth();

  if (loading) {
    return <AuthLoadingScreen />;
  }

  if (isAuthenticated && isEmailVerified) {
    return <Navigate to="/dashboard" replace />;
  }

  return <Outlet />;
}
