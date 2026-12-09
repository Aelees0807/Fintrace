import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  ArrowLeftRight,
  Tags,
  BarChart3,
  FileSpreadsheet,
  Settings,
  TrendingUp,
  X,
} from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/transactions', label: 'Transactions', icon: ArrowLeftRight },
  { to: '/categories', label: 'Categories', icon: Tags },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/reports', label: 'Reports', icon: FileSpreadsheet },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function Sidebar({ isOpen, onClose }) {
  const { user } = useFinance();

  return (
    <>
      <div
        className={`sidebar-backdrop ${isOpen ? 'is-open' : ''}`}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className={`app-sidebar ${isOpen ? 'is-open' : ''}`} aria-label="Primary Sidebar">
        <div className="sidebar-brand">
          <NavLink to="/dashboard" className="brand-mark" onClick={onClose}>
            <span className="brand-icon" aria-hidden="true">
              <TrendingUp size={18} strokeWidth={2.5} />
            </span>
            <div>
              <span className="brand-name">Fintrace</span>
              <span className="brand-tagline">Follow Every Financial Move</span>
            </div>
          </NavLink>
          <button
            type="button"
            className="ft-btn ft-btn-ghost ft-btn-icon mobile-only"
            onClick={onClose}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Main Navigation">
          <div className="nav-section-label">Workspace</div>
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={onClose}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Icon size={18} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <NavLink to="/settings" onClick={onClose} className="sidebar-user-card">
            <span className="user-avatar" aria-hidden="true">
              {user.initials}
            </span>
            <div style={{ minWidth: 0, flex: 1 }}>
              <div
                style={{
                  fontSize: 'var(--text-sm)',
                  fontWeight: 600,
                  color: 'var(--text-primary)',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {user.name}
              </div>
              <div
                style={{
                  fontSize: 'var(--text-xs)',
                  color: 'var(--text-muted)',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {user.roleLabel}
              </div>
            </div>
          </NavLink>
        </div>
      </aside>
    </>
  );
}
