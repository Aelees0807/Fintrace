import React from 'react';

export function Card({ title, subtitle, action, children, className = '', style }) {
  return (
    <section className={`ft-card ${className}`} style={style}>
      {(title || action) && (
        <div className="ft-card-header">
          <div>
            {title && <h3 className="ft-card-title">{title}</h3>}
            {subtitle && <p className="ft-card-subtitle">{subtitle}</p>}
          </div>
          {action && <div>{action}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
