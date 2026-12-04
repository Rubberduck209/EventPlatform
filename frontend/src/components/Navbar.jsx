import React from 'react';

export default function Navbar({ onOpenAuth }) {
  return (
    <header className="system-bar landing-navbar">
      <a href="#top" className="system-brand" style={{ fontSize: '1.1rem', textDecoration: 'none' }}>
        <span
          style={{
            width: 32,
            height: 32,
            borderRadius: 9,
            background: 'linear-gradient(135deg, #2563eb, #0f172a)',
            color: '#fff',
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontWeight: 800,
            fontSize: '0.9rem',
            letterSpacing: '-0.03em',
          }}
        >
          EH
        </span>
        <div>
          <div style={{ lineHeight: 1.15, fontWeight: 800, color: 'var(--text-main)' }}>EventHub</div>
          <div style={{ fontSize: '0.68rem', fontWeight: 600, color: 'var(--text-muted)' }}>
            Sự kiện &amp; Vé điện tử
          </div>
        </div>
      </a>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
        <button
          type="button"
          className="btn btn-outline"
          style={{ padding: '0.42rem 0.85rem', fontSize: '0.82rem' }}
          onClick={() => onOpenAuth('staff')}
        >
          Cổng Nhân viên
        </button>
        <button
          type="button"
          className="btn btn-outline"
          style={{ padding: '0.42rem 0.9rem', fontSize: '0.82rem' }}
          onClick={() => onOpenAuth('login')}
        >
          Đăng nhập
        </button>
        <button
          type="button"
          className="btn btn-primary"
          style={{ padding: '0.45rem 1rem', fontSize: '0.82rem' }}
          onClick={() => onOpenAuth('register')}
        >
          Đăng ký miễn phí
        </button>
      </div>
    </header>
  );
}
