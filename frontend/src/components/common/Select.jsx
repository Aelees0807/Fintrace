import React, { useId } from 'react';

export function Select({
  label,
  required = false,
  error,
  helperText,
  options = [],
  placeholder,
  className = '',
  id: providedId,
  children,
  ...rest
}) {
  const autoId = useId();
  const id = providedId || autoId;

  return (
    <div className="ft-field">
      {label && (
        <label htmlFor={id} className="ft-label">
          {label}
          {required && <span className="ft-required">*</span>}
        </label>
      )}
      <select
        id={id}
        className={`ft-select ${error ? 'is-error' : ''} ${className}`}
        aria-invalid={Boolean(error)}
        {...rest}
      >
        {placeholder && <option value="">{placeholder}</option>}
        {children ||
          options.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
      </select>
      {error ? (
        <span className="ft-error-text">{error}</span>
      ) : helperText ? (
        <span className="ft-helper-text">{helperText}</span>
      ) : null}
    </div>
  );
}
