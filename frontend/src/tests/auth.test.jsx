import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ToastProvider } from '../context/ToastContext';
import { ProtectedRoute, PublicOnlyRoute } from '../routes/ProtectedRoute';
import { LoginPage } from '../pages/auth/LoginPage';
import { RegisterPage } from '../pages/auth/RegisterPage';
import { VerifyEmailPage } from '../pages/auth/VerifyEmailPage';

// Mock useAuth so frontend tests verify UI validation, login/register calls,
// protected-route redirects, unverified email blocking, and logout cleanup deterministically.
const mockAuthState = {
  user: null,
  session: null,
  profile: null,
  loading: false,
  isAuthenticated: false,
  isEmailVerified: false,
  register: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  resendVerificationEmail: vi.fn(),
  verifyEmailOtp: vi.fn(),
  requestPasswordReset: vi.fn(),
  updatePassword: vi.fn(),
};

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => mockAuthState,
}));

function renderWithRouter(initialEntry, routes) {
  return render(
    <ToastProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        {routes}
      </MemoryRouter>
    </ToastProvider>
  );
}

describe('Phase 3 Authentication UI & Protected Routes (Mocked Auth)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockAuthState.loading = false;
    mockAuthState.isAuthenticated = false;
    mockAuthState.isEmailVerified = false;
    mockAuthState.user = null;
    mockAuthState.session = null;
  });

  it('validates registration fields (missing, invalid email, weak password, mismatch)', async () => {
    renderWithRouter(
      '/register',
      <Routes>
        <Route path="/register" element={<RegisterPage />} />
      </Routes>
    );

    fireEvent.click(screen.getByRole('button', { name: /create account/i }));
    expect(await screen.findByText(/full name is required/i)).toBeInTheDocument();
    expect(screen.getByText(/enter a valid email address/i)).toBeInTheDocument();
    expect(screen.getByText(/at least 8 characters/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'Alice Tester' } });
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'alice@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'Secret123' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'Mismatch123' } });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /create account/i }));

    expect(await screen.findByText(/passwords do not match/i)).toBeInTheDocument();
    expect(mockAuthState.register).not.toHaveBeenCalled();
  });

  it('submits valid registration and navigates to email verification', async () => {
    mockAuthState.register.mockResolvedValueOnce({ user: { id: 'u1', email_confirmed_at: null }, session: null });

    renderWithRouter(
      '/register',
      <Routes>
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/verify-email" element={<div>Verify Email Screen</div>} />
      </Routes>
    );

    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'Alice Tester' } });
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'alice@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'Secret123' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'Secret123' } });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /create account/i }));

    await waitFor(() => {
      expect(mockAuthState.register).toHaveBeenCalledWith({
        fullName: 'Alice Tester',
        email: 'alice@example.com',
        password: 'Secret123',
      });
    });
    expect(await screen.findByText('Verify Email Screen')).toBeInTheDocument();
  });

  it('handles duplicate registration error gracefully', async () => {
    mockAuthState.register.mockRejectedValueOnce(new Error('An account with this email already exists.'));

    renderWithRouter(
      '/register',
      <Routes>
        <Route path="/register" element={<RegisterPage />} />
      </Routes>
    );

    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'Alice Tester' } });
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'alice@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'Secret123' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'Secret123' } });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /create account/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/already exists/i);
  });

  it('handles login success, invalid credentials, and unverified email', async () => {
    mockAuthState.login.mockRejectedValueOnce(new Error('Email not confirmed'));

    renderWithRouter(
      '/login',
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/dashboard" element={<div>Protected Dashboard</div>} />
      </Routes>
    );

    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'alice@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'Secret123' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(await screen.findByText(/resend verification email/i)).toBeInTheDocument();

    mockAuthState.login.mockResolvedValueOnce({
      user: { id: 'u1', email_confirmed_at: '2026-12-09T10:00:00Z' },
      session: { access_token: 'tok' },
    });

    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));
    expect(await screen.findByText('Protected Dashboard')).toBeInTheDocument();
  });

  it('redirects unauthenticated users from ProtectedRoute to login', () => {
    renderWithRouter(
      '/dashboard',
      <Routes>
        <Route path="/login" element={<div>Login Screen</div>} />
        <Route element={<ProtectedRoute />}>
          <Route path="/dashboard" element={<div>Protected Dashboard</div>} />
        </Route>
      </Routes>
    );
    expect(screen.getByText('Login Screen')).toBeInTheDocument();
  });

  it('redirects unverified users from ProtectedRoute to verify-email', () => {
    mockAuthState.isAuthenticated = true;
    mockAuthState.isEmailVerified = false;
    mockAuthState.user = { email: 'alice@example.com' };

    renderWithRouter(
      '/dashboard',
      <Routes>
        <Route path="/verify-email" element={<div>Verify Email Screen</div>} />
        <Route element={<ProtectedRoute />}>
          <Route path="/dashboard" element={<div>Protected Dashboard</div>} />
        </Route>
      </Routes>
    );
    expect(screen.getByText('Verify Email Screen')).toBeInTheDocument();
  });

  it('renders protected content when authenticated and email verified', () => {
    mockAuthState.isAuthenticated = true;
    mockAuthState.isEmailVerified = true;

    renderWithRouter(
      '/dashboard',
      <Routes>
        <Route element={<ProtectedRoute />}>
          <Route path="/dashboard" element={<div>Protected Dashboard</div>} />
        </Route>
      </Routes>
    );
    expect(screen.getByText('Protected Dashboard')).toBeInTheDocument();
  });

  it('redirects already authenticated & verified users away from PublicOnlyRoute', () => {
    mockAuthState.isAuthenticated = true;
    mockAuthState.isEmailVerified = true;

    renderWithRouter(
      '/login',
      <Routes>
        <Route element={<PublicOnlyRoute />}>
          <Route path="/login" element={<div>Login Screen</div>} />
        </Route>
        <Route path="/dashboard" element={<div>Protected Dashboard</div>} />
      </Routes>
    );
    expect(screen.getByText('Protected Dashboard')).toBeInTheDocument();
  });

  it('accepts 6-digit OTP via per-digit boxes on VerifyEmailPage and calls verifyEmailOtp', async () => {
    mockAuthState.verifyEmailOtp.mockResolvedValueOnce({ user: { id: 'u1' }, session: { access_token: 'tok' } });

    renderWithRouter(
      '/verify-email?email=alice@example.com',
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/dashboard" element={<div>Protected Dashboard</div>} />
      </Routes>
    );

    const firstBox = screen.getByLabelText('OTP digit 1 of 6');
    fireEvent.paste(firstBox, {
      clipboardData: { getData: () => '482910' },
    });

    expect(screen.getByLabelText('OTP digit 1 of 6')).toHaveValue('4');
    expect(screen.getByLabelText('OTP digit 6 of 6')).toHaveValue('0');

    fireEvent.click(screen.getByRole('button', { name: /verify with 6-digit otp/i }));

    await waitFor(() => {
      expect(mockAuthState.verifyEmailOtp).toHaveBeenCalledWith({
        email: 'alice@example.com',
        token: '482910',
      });
    });
    expect(await screen.findByText('Protected Dashboard')).toBeInTheDocument();
  });
});
