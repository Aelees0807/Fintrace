import React, { useState } from 'react';

export function UserAvatar({ name = 'User', initials = 'U', avatarUrl = null, size = 34 }) {
  const [imgFailed, setImgFailed] = useState(false);

  if (avatarUrl && !imgFailed) {
    return (
      <img
        src={avatarUrl}
        alt={name}
        onError={() => setImgFailed(true)}
        style={{
          width: size,
          height: size,
          borderRadius: 'var(--radius-full)',
          objectFit: 'cover',
          border: '1px solid var(--border-default)',
          flexShrink: 0,
        }}
      />
    );
  }

  return (
    <span
      className="user-avatar"
      aria-hidden="true"
      style={{
        width: size,
        height: size,
        fontSize: size >= 48 ? 'var(--text-lg)' : size <= 30 ? 12 : 'var(--text-sm)',
      }}
    >
      {initials}
    </span>
  );
}
