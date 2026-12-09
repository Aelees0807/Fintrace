import React from 'react';

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  type = 'button',
  className = '',
  iconOnly = false,
  ...rest
}) {
  const classes = [
    'ft-btn',
    `ft-btn-${variant}`,
    iconOnly ? 'ft-btn-icon' : `ft-btn-${size}`,
    className,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <button type={type} className={classes} {...rest}>
      {children}
    </button>
  );
}
