import React, { useId } from 'react';

export function Input({
  label,
  required = false,
  error,
  helperText,
  prefix,
  className = '',
  id: providedId,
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
      <div className="ft-input-wrap">
        {prefix && <span className="ft-input-prefix">{prefix}</span>}
        <input
          id={id}
          className={`ft-input ${prefix ? 'has-prefix' : ''} ${error ? 'is-error' : ''} ${className}`}
          aria-invalid={Boolean(error)}
          {...rest}
        />
      </div>
      {error ? (
        <span className="ft-error-text">{error}</span>
      ) : helperText ? (
        <span className="ft-helper-text">{helperText}</span>
      ) : null}
    </div>
  );
}
