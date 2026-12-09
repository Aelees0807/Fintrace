import React from 'react';

export function PageHeader({ title, description, actions }) {
  return (
    <header className="ft-page-header">
      <div>
        <h1 className="ft-page-title">{title}</h1>
        {description && <p className="ft-page-desc">{description}</p>}
      </div>
      {actions && <div className="ft-page-actions">{actions}</div>}
    </header>
  );
}
