import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { isSupabaseConfigured, supabase } from '../services/supabaseClient';
import { ApiError, usersApi } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [session, setSession] = useState(null);
  const [user, setUser] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState(null);

  const isEmailVerified = Boolean(user?.email_confirmed_at || user?.confirmed_at);
  const isAuthenticated = Boolean(session?.access_token && user);

  const loadUserProfile = useCallback(async (activeSession) => {
    if (!activeSession?.access_token) {
      setProfile(null);
      setProfileError(null);
      return null;
    }

    setProfileLoading(true);
    setProfileError(null);
    try {
      const data = await usersApi.getMe();
      setProfile(data);
      return data;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setProfile(null);
      }
      setProfileError(err.message || 'Unable to load profile from backend.');
      return null;
    } finally {
      setProfileLoading(false);
    }
  }, []);

  useEffect(() => {
    let mounted = true;

    if (!isSupabaseConfigured || !supabase) {
      setLoading(false);
      return undefined;
    }

    const initialize = async () => {
      try {
        const { data, error } = await supabase.auth.getSession();
        if (!mounted) return;
        if (!error && data?.session) {
          setSession(data.session);
          setUser(data.session.user ?? null);
          if (data.session.user?.email_confirmed_at || data.session.user?.confirmed_at) {
            await loadUserProfile(data.session);
          }
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };

    initialize();

    const { data: subscriptionWrapper } = supabase.auth.onAuthStateChange(
      async (event, nextSession) => {
        if (!mounted) return;
        setSession(nextSession ?? null);
        setUser(nextSession?.user ?? null);

        if (event === 'SIGNED_OUT' || !nextSession) {
          setProfile(null);
          setProfileError(null);
          return;
        }

        if (
          (event === 'SIGNED_IN' || event === 'TOKEN_REFRESHED' || event === 'USER_UPDATED') &&
          (nextSession.user?.email_confirmed_at || nextSession.user?.confirmed_at)
        ) {
          await loadUserProfile(nextSession);
        }
      }
    );

    return () => {
      mounted = false;
      subscriptionWrapper?.subscription?.unsubscribe();
    };
  }, [loadUserProfile]);

  const register = useCallback(async ({ fullName, email, password }) => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');

    const { data, error } = await supabase.auth.signUp({
      email: email.trim(),
      password,
      options: {
        data: { full_name: fullName.trim() },
        emailRedirectTo: `${window.location.origin}/auth/callback`,
      },
    });

    if (error) {
      throw new Error(error.message);
    }

    // Supabase returns empty identities array when email already exists and confirmation is enabled
    if (data?.user && Array.isArray(data.user.identities) && data.user.identities.length === 0) {
      throw new Error('An account with this email already exists. Please sign in or reset your password.');
    }

    return data;
  }, []);

  const login = useCallback(async ({ email, password }) => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');

    const { data, error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });

    if (error) {
      throw new Error(error.message);
    }

    return data;
  }, []);

  const logout = useCallback(async () => {
    if (supabase) {
      const { error } = await supabase.auth.signOut();
      if (error) {
        throw new Error(error.message);
      }
    }
    setSession(null);
    setUser(null);
    setProfile(null);
    setProfileError(null);
  }, []);

  const resendVerificationEmail = useCallback(async (email) => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');

    const { error } = await supabase.auth.resend({
      type: 'signup',
      email: email.trim(),
      options: {
        emailRedirectTo: `${window.location.origin}/auth/callback`,
      },
    });

    if (error) {
      throw new Error(error.message);
    }
  }, []);

  const verifyEmailOtp = useCallback(async ({ email, token }) => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');

    const { data, error } = await supabase.auth.verifyOtp({
      email: email.trim(),
      token: token.trim(),
      type: 'signup',
    });

    if (error) {
      throw new Error(error.message);
    }
    return data;
  }, []);

  const requestPasswordReset = useCallback(async (email) => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');

    const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), {
      redirectTo: `${window.location.origin}/reset-password`,
    });

    if (error) {
      throw new Error(error.message);
    }
  }, []);

  const updatePassword = useCallback(async (newPassword) => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');

    const { data, error } = await supabase.auth.updateUser({ password: newPassword });
    if (error) {
      throw new Error(error.message);
    }
    return data;
  }, []);

  const updateProfile = useCallback(async (updates) => {
    const updated = await usersApi.updateMe(updates);
    setProfile(updated);
    return updated;
  }, []);

  const refreshProfile = useCallback(() => loadUserProfile(session), [loadUserProfile, session]);

  const value = useMemo(
    () => ({
      session,
      user,
      profile,
      loading,
      profileLoading,
      profileError,
      isAuthenticated,
      isEmailVerified,
      isSupabaseConfigured,
      register,
      login,
      logout,
      resendVerificationEmail,
      verifyEmailOtp,
      requestPasswordReset,
      updatePassword,
      updateProfile,
      refreshProfile,
    }),
    [
      session,
      user,
      profile,
      loading,
      profileLoading,
      profileError,
      isAuthenticated,
      isEmailVerified,
      register,
      login,
      logout,
      resendVerificationEmail,
      verifyEmailOtp,
      requestPasswordReset,
      updatePassword,
      updateProfile,
      refreshProfile,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
