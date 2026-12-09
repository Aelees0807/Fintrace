import React from 'react';

export function Badge({ children, variant = 'neutral', className = '' }) {
  return <span className={`ft-badge ft-badge-${variant} ${className}`}>{children}</span>;
}
