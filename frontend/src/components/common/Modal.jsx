import React, { useEffect } from 'react';
import { X } from 'lucide-react';
import { Button } from './Button';

export function Modal({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
  size = 'md',
}) {
  useEffect(() => {
    if (!open) return undefined;
    const handleKey = (e) => {
      if (e.key === 'Escape') onClose?.();
    };
    window.addEventListener('keydown', handleKey);
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', handleKey);
      document.body.style.overflow = '';
    };
  }, [open, onClose]);

  if (!open) return null;

  const sizeClass = size === 'sm' ? 'ft-modal-sm' : size === 'lg' ? 'ft-modal-lg' : '';

  return (
    <div
      className="ft-modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ft-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.();
      }}
    >
      <div className={`ft-modal ${sizeClass}`}>
        <div className="ft-modal-header">
          <div>
            <h2 id="ft-modal-title" className="ft-modal-title">
              {title}
            </h2>
            {subtitle && (
              <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-muted)', marginTop: 2 }}>
                {subtitle}
              </p>
            )}
          </div>
          <Button variant="ghost" iconOnly onClick={onClose} aria-label="Close modal">
            <X size={18} />
          </Button>
        </div>
        <div className="ft-modal-body">{children}</div>
        {footer && <div className="ft-modal-footer">{footer}</div>}
      </div>
    </div>
  );
}
