import React, { useId, useRef } from 'react';

export function OtpInput({
  value = '',
  onChange,
  length = 6,
  label = '6-Digit Verification OTP',
  helperText,
  error,
  disabled = false,
}) {
  const groupId = useId();
  const inputRefs = useRef([]);

  const digits = Array.from({ length }, (_, idx) => value[idx] || '');

  const focusIndex = (idx) => {
    const clamped = Math.max(0, Math.min(length - 1, idx));
    inputRefs.current[clamped]?.focus();
    inputRefs.current[clamped]?.select?.();
  };

  const handleChange = (idx, raw) => {
    if (disabled) return;
    const cleaned = raw.replace(/\D/g, '');

    if (!cleaned) {
      const next = [...digits];
      next[idx] = '';
      onChange?.(next.join(''));
      return;
    }

    // Handle multi-digit paste/autofill directly inside an input
    if (cleaned.length > 1) {
      const next = [...digits];
      for (let offset = 0; offset < cleaned.length && idx + offset < length; offset += 1) {
        next[idx + offset] = cleaned[offset];
      }
      onChange?.(next.join(''));
      focusIndex(Math.min(length - 1, idx + cleaned.length));
      return;
    }

    const next = [...digits];
    next[idx] = cleaned;
    onChange?.(next.join(''));
    if (idx < length - 1) {
      focusIndex(idx + 1);
    }
  };

  const handleKeyDown = (idx, e) => {
    if (disabled) return;
    if (e.key === 'Backspace') {
      if (digits[idx]) {
        const next = [...digits];
        next[idx] = '';
        onChange?.(next.join(''));
      } else if (idx > 0) {
        const next = [...digits];
        next[idx - 1] = '';
        onChange?.(next.join(''));
        focusIndex(idx - 1);
      }
      e.preventDefault();
    } else if (e.key === 'ArrowLeft' && idx > 0) {
      e.preventDefault();
      focusIndex(idx - 1);
    } else if (e.key === 'ArrowRight' && idx < length - 1) {
      e.preventDefault();
      focusIndex(idx + 1);
    }
  };

  const handlePaste = (e) => {
    if (disabled) return;
    const pasted = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, length);
    if (!pasted) return;
    e.preventDefault();
    onChange?.(pasted);
    focusIndex(Math.min(length - 1, pasted.length - 1));
  };

  return (
    <div className="ft-field">
      {label && (
        <label htmlFor={`${groupId}-0`} className="ft-label">
          {label}
        </label>
      )}
      <div
        role="group"
        aria-label={label || 'One-time verification code'}
        style={{
          display: 'grid',
          gridTemplateColumns: `repeat(${length}, minmax(0, 1fr))`,
          gap: '8px',
        }}
      >
        {digits.map((digit, idx) => (
          <input
            key={idx}
            id={`${groupId}-${idx}`}
            ref={(el) => {
              inputRefs.current[idx] = el;
            }}
            type="text"
            inputMode="numeric"
            autoComplete={idx === 0 ? 'one-time-code' : 'off'}
            maxLength={length}
            disabled={disabled}
            value={digit}
            aria-label={`OTP digit ${idx + 1} of ${length}`}
            onChange={(e) => handleChange(idx, e.target.value)}
            onKeyDown={(e) => handleKeyDown(idx, e)}
            onPaste={handlePaste}
            className={`ft-input tabular-nums ${error ? 'is-error' : ''}`}
            style={{
              height: 48,
              padding: 0,
              textAlign: 'center',
              fontSize: 'var(--text-lg)',
              fontWeight: 700,
              letterSpacing: 0,
              backgroundColor: disabled ? 'var(--bg-subtle)' : 'var(--bg-surface)',
              opacity: disabled ? 0.65 : 1,
            }}
          />
        ))}
      </div>
      {error ? (
        <span className="ft-error-text">{error}</span>
      ) : helperText ? (
        <span className="ft-helper-text">{helperText}</span>
      ) : null}
    </div>
  );
}
