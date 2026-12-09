import React from 'react';
import { Inbox } from 'lucide-react';

export function EmptyState({ icon: Icon = Inbox, title, description, action }) {
  return (
    <div className="ft-empty-state">
      <div className="ft-empty-icon">
        <Icon size={22} aria-hidden="true" />
      </div>
      <div style={{ maxWidth: 380 }}>
        <h4 style={{ fontSize: 'var(--text-md)', fontWeight: 600, color: 'var(--text-primary)' }}>
          {title}
        </h4>
        {description && (
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)', marginTop: 4 }}>
            {description}
          </p>
        )}
      </div>
      {action && <div style={{ marginTop: 6 }}>{action}</div>}
    </div>
  );
}
