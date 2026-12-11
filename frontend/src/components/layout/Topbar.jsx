import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Menu,
  Bell,
  Sun,
  Moon,
  Plus,
  User,
  Mail,
  Shield,
  Sparkles,
  CheckCheck,
  LogOut,
} from 'lucide-react';
import { useFinance } from '../../hooks/useFinance';
import { useAuth } from '../../hooks/useAuth';
import { useToast } from '../../hooks/useToast';
import { Button, Dropdown, SearchBar, Tooltip, UserAvatar } from '../common';

export function Topbar({ onOpenSidebar }) {
  const navigate = useNavigate();
  const {
    user,
    preferences,
    toggleTheme,
    notifications,
    totalUnreadNotifications,
    unreadAlertCount,
    markNotificationRead,
    markAllNotificationsRead,
    openAddTransactionModal,
  } = useFinance();
  const { logout } = useAuth();
  const { addToast } = useToast();

  const handleLogout = async () => {
    try {
      await logout();
      addToast({ type: 'info', title: 'Signed out', message: 'Your session has been cleared.' });
      navigate('/login', { replace: true });
    } catch (err) {
      addToast({ type: 'error', title: 'Logout failed', message: err.message });
    }
  };

  const [globalQuery, setGlobalQuery] = useState('');
  const unreadCount = totalUnreadNotifications ?? unreadAlertCount ?? notifications.filter((n) => !n.read).length;

  const handleGlobalSearch = (q) => {
    const trimmed = (q || '').trim();
    if (trimmed) {
      navigate(`/transactions?q=${encodeURIComponent(trimmed)}`);
    } else {
      navigate('/transactions');
    }
  };

  return (
    <header className="app-topbar">
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flex: 1, minWidth: 0 }}>
        <Button
          variant="ghost"
          iconOnly
          onClick={onOpenSidebar}
          aria-label="Open navigation menu"
          className="mobile-only"
          style={{ display: undefined }}
        >
          <Menu size={20} />
        </Button>

        <div style={{ maxWidth: 360, width: '100%' }} className="desktop-only">
          <SearchBar
            value={globalQuery}
            onChange={setGlobalQuery}
            onSubmit={handleGlobalSearch}
            placeholder="Search transactions by title or note..."
            ariaLabel="Global transaction search"
          />
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
        <Button variant="primary" size="sm" onClick={openAddTransactionModal}>
          <Plus size={16} />
          <span className="desktop-only">Add Transaction</span>
          <span className="mobile-only">Add</span>
        </Button>

        <Tooltip text={preferences.theme === 'dark' ? 'Switch to Light theme' : 'Switch to Slate Dark theme'}>
          <Button
            variant="ghost"
            iconOnly
            onClick={toggleTheme}
            aria-label="Toggle color theme"
          >
            {preferences.theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
          </Button>
        </Tooltip>

        <Dropdown
          menuWidth={320}
          trigger={
            <button
              type="button"
              className="ft-btn ft-btn-ghost ft-btn-icon"
              aria-label={`Notifications (${unreadCount} unread)`}
              style={{ position: 'relative' }}
            >
              <Bell size={18} />
              {unreadCount > 0 && (
                <span
                  style={{
                    position: 'absolute',
                    top: 6,
                    right: 6,
                    width: 8,
                    height: 8,
                    borderRadius: 'var(--radius-full)',
                    backgroundColor: 'var(--color-primary)',
                  }}
                />
              )}
            </button>
          }
        >
          {({ close }) => (
            <div style={{ padding: '4px 6px' }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '6px 6px 10px',
                  borderBottom: '1px solid var(--border-default)',
                }}
              >
                <span style={{ fontWeight: 600, fontSize: 'var(--text-sm)' }}>Notifications</span>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={markAllNotificationsRead}
                    style={{
                      border: 'none',
                      background: 'transparent',
                      color: 'var(--color-primary)',
                      fontSize: 'var(--text-xs)',
                      fontWeight: 600,
                      cursor: 'pointer',
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 4,
                    }}
                  >
                    <CheckCheck size={13} />
                    Mark all read
                  </button>
                )}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 6, maxHeight: 260, overflowY: 'auto' }}>
                {notifications.length === 0 ? (
                  <div style={{ padding: '16px 10px', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                    No budget alerts yet. Threshold alerts appear at 70%, 90%, and 100% usage.
                  </div>
                ) : (
                  notifications.map((n) => (
                    <div
                      key={n.id}
                      onClick={() => {
                        if (!n.read) markNotificationRead(n.id, n.kind || 'budget');
                        close();
                        navigate(n.route || '/budgets');
                      }}
                      style={{
                        padding: '8px 10px',
                        borderRadius: 'var(--radius-md)',
                        backgroundColor: n.read ? 'transparent' : 'var(--color-primary-soft)',
                        cursor: 'pointer',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                        <span style={{ fontSize: 'var(--text-sm)', fontWeight: 600, color: 'var(--text-primary)' }}>
                          {n.title}
                        </span>
                        <span style={{ fontSize: 11, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>{n.time}</span>
                      </div>
                      <p style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: 2 }}>
                        {n.message}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </Dropdown>

        <Dropdown
          menuWidth={230}
          trigger={
            <button
              type="button"
              className="ft-btn ft-btn-ghost"
              style={{ padding: '4px 8px', height: 38, borderRadius: 'var(--radius-full)' }}
              aria-label="User profile menu"
            >
              <UserAvatar name={user.name} initials={user.initials} avatarUrl={user.avatarUrl} size={30} />
            </button>
          }
        >
          <div style={{ padding: '6px 10px 8px', borderBottom: '1px solid var(--border-default)', marginBottom: 4 }}>
            <div style={{ fontSize: 'var(--text-sm)', fontWeight: 600, color: 'var(--text-primary)' }}>{user.name}</div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>{user.email}</div>
          </div>
          <button
            type="button"
            className="ft-dropdown-item"
            data-close-dropdown="true"
            onClick={() => navigate('/settings?tab=profile')}
          >
            <User size={15} /> Profile Settings
          </button>
          <button
            type="button"
            className="ft-dropdown-item"
            data-close-dropdown="true"
            onClick={() => navigate('/settings?tab=reports')}
          >
            <Mail size={15} /> Email Reports
          </button>
          <button
            type="button"
            className="ft-dropdown-item"
            data-close-dropdown="true"
            onClick={() => navigate('/settings?tab=security')}
          >
            <Shield size={15} /> Security
          </button>
          <button
            type="button"
            className="ft-dropdown-item"
            data-close-dropdown="true"
            onClick={() => navigate('/')}
          >
            <Sparkles size={15} /> Product Home
          </button>
          <div style={{ height: 1, backgroundColor: 'var(--border-default)', margin: '4px 0' }} />
          <button
            type="button"
            className="ft-dropdown-item"
            data-close-dropdown="true"
            onClick={handleLogout}
            style={{ color: 'var(--color-error)' }}
          >
            <LogOut size={15} /> Sign Out
          </button>
        </Dropdown>
      </div>
    </header>
  );
}
