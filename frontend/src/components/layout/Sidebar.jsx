import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  ArrowLeftRight,
  Tags,
  Target,
  Repeat,
  BarChart3,
  Lightbulb,
  FileSpreadsheet,
  Bell,
  Settings,
  TrendingUp,
  X,
  LogOut,
} from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { useAuth } from '../../hooks/useAuth';
import { useToast } from '../../hooks/useToast';
import { UserAvatar } from '../common';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/transactions', label: 'Transactions', icon: ArrowLeftRight },
  { to: '/recurring', label: 'Recurring', icon: Repeat },
  { to: '/categories', label: 'Categories', icon: Tags },
  { to: '/budgets', label: 'Budgets', icon: Target },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/insights', label: 'Insights', icon: Lightbulb },
  { to: '/reports', label: 'Reports', icon: FileSpreadsheet },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function Sidebar({ isOpen, onClose }) {
  const { user } = useFinance();
  const { logout } = useAuth();
  const { addToast } = useToast();

  const handleLogout = async () => {
    try {
      await logout();
      onClose?.();
      addToast({ type: 'info', title: 'Signed out', message: 'You have been logged out securely.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Logout failed', message: err.message });
    }
  };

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
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <NavLink to="/settings" onClick={onClose} className="sidebar-user-card" style={{ flex: 1, minWidth: 0 }}>
              <UserAvatar name={user.name} initials={user.initials} avatarUrl={user.avatarUrl} size={34} />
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
                  {user.email || user.roleLabel}
                </div>
              </div>
            </NavLink>
            <button
              type="button"
              onClick={handleLogout}
              className="ft-btn ft-btn-ghost ft-btn-icon"
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
