import React from 'react';
import { Link } from 'react-router-dom';
import { TrendingUp } from 'lucide-react';

export function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <div
      style={{
        minHeight: '100vh',
        backgroundColor: 'var(--bg-canvas)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 'var(--space-6) var(--space-4)',
      }}
    >
      <div style={{ width: '100%', maxWidth: 440, display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center' }}>
          <Link to="/" className="brand-mark" style={{ justifyContent: 'center' }}>
            <span className="brand-icon" aria-hidden="true">
              <TrendingUp size={18} strokeWidth={2.5} />
            </span>
            <div style={{ textAlign: 'left' }}>
              <span className="brand-name">Fintrace</span>
              <span className="brand-tagline">Follow Every Financial Move</span>
            </div>
          </Link>
        </div>

        <section className="ft-card" style={{ padding: 'var(--space-6)' }}>
          <div style={{ marginBottom: 'var(--space-5)' }}>
            <h1 style={{ fontSize: 'var(--text-xl)', fontWeight: 700, letterSpacing: '-0.02em', color: 'var(--text-primary)' }}>
              {title}
            </h1>
            {subtitle && (
              <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 4 }}>
                {subtitle}
              </p>
            )}
          </div>
          {children}
        </section>

        {footer && (
          <div style={{ textAlign: 'center', fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
