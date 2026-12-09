import React from 'react';
import { Link } from 'react-router-dom';
import { TrendingUp, ArrowRight, ShieldCheck, BarChart3, ArrowLeftRight, FileSpreadsheet } from 'lucide-react';
import { Button, Badge } from '../components/common';

const HIGHLIGHTS = [
  {
    icon: ArrowLeftRight,
    title: 'Method & Channel Clarity',
    desc: 'Track UPI, Cash, Cards, and Bank Transfers independently from Online vs. Offline channels.',
  },
  {
    icon: BarChart3,
    title: 'Real-Time Cashflow Analytics',
    desc: 'Inspect monthly savings rates, category concentration, and spending habits cleanly.',
  },
  {
    icon: FileSpreadsheet,
    title: 'Structured Exports & Digests',
    desc: 'Export filtered statements and configure recurring financial summary reports.',
  },
  {
    icon: ShieldCheck,
    title: 'Security-First Architecture',
    desc: 'Designed around Supabase RLS, verified JWTs, and OTP-protected destructive workflows.',
  },
];

export function LandingPage() {
  return (
    <div style={{ minHeight: '100vh', backgroundColor: 'var(--bg-canvas)', color: 'var(--text-primary)' }}>
      <header
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderBottom: '1px solid var(--border-default)',
          padding: '0 var(--space-6)',
          height: 68,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <div className="brand-mark">
          <span className="brand-icon" aria-hidden="true">
            <TrendingUp size={18} strokeWidth={2.5} />
          </span>
          <div>
            <span className="brand-name">Fintrace</span>
            <span className="brand-tagline">Follow Every Financial Move</span>
          </div>
        </div>
        <Link to="/dashboard">
          <Button variant="primary">
            Open Dashboard <ArrowRight size={15} />
          </Button>
        </Link>
      </header>

      <main style={{ maxWidth: 1080, margin: '0 auto', padding: '56px var(--space-6)' }}>
        <div style={{ maxWidth: 680 }}>
          <Badge variant="primary">Phase 1 Frontend Preview</Badge>
          <h1
            style={{
              fontSize: 'clamp(2rem, 4vw, 2.75rem)',
              fontWeight: 700,
              letterSpacing: '-0.03em',
              lineHeight: 1.15,
              marginTop: 'var(--space-4)',
            }}
          >
            Follow Every Financial Move with Precision.
          </h1>
          <p
            style={{
              fontSize: 'var(--text-lg)',
              color: 'var(--text-secondary)',
              marginTop: 'var(--space-4)',
              lineHeight: 1.6,
            }}
          >
            Fintrace brings income, expenses, payment instruments, online vs. offline channels, and
            structured reporting into one calm, trustworthy personal finance workspace.
          </p>
          <div style={{ display: 'flex', gap: 'var(--space-3)', marginTop: 'var(--space-6)', flexWrap: 'wrap' }}>
            <Link to="/dashboard">
              <Button variant="primary" size="lg">
                Launch Demo Workspace <ArrowRight size={17} />
              </Button>
            </Link>
            <Link to="/transactions">
              <Button variant="secondary" size="lg">
                Explore Transactions
              </Button>
            </Link>
          </div>
        </div>

        <section
          className="grid-2-col"
          style={{ marginTop: 48 }}
          aria-label="Key Fintrace Capabilities"
        >
          {HIGHLIGHTS.map(({ icon: Icon, title, desc }) => (
            <div key={title} className="ft-card" style={{ display: 'flex', gap: 'var(--space-4)', alignItems: 'flex-start' }}>
              <span
                style={{
                  width: 40,
                  height: 40,
                  borderRadius: 'var(--radius-md)',
                  backgroundColor: 'var(--color-primary-soft)',
                  color: 'var(--color-primary)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}
              >
                <Icon size={20} />
              </span>
              <div>
                <h2 style={{ fontSize: 'var(--text-md)', fontWeight: 600 }}>{title}</h2>
                <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 4 }}>{desc}</p>
              </div>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
