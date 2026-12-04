import React from 'react';

export default function LandingPage({ onOpenAuth }) {
  return (
    <div id="top" className="landing-page landing-page-full">
      {/* ==================== HERO SECTION ==================== */}
      <section className="landing-hero landing-hero-full">
        <div className="landing-container landing-hero-center">
          <h1 className="landing-hero-title">
            Khám Phá Sự Kiện &amp; Đặt Vé Trực Tuyến
          </h1>
          <p className="landing-hero-desc">
            Chọn chỗ ngồi trực quan, thanh toán VNPay và nhận vé QR ngay lập tức.
          </p>
          <div className="landing-hero-actions">
            <button
              type="button"
              className="btn landing-btn-light"
              onClick={() => onOpenAuth('login')}
            >
              Đăng nhập
            </button>
            <button
              type="button"
              className="btn landing-btn-accent"
              onClick={() => onOpenAuth('register')}
            >
              Đăng ký miễn phí
            </button>
            <button
              type="button"
              className="btn landing-btn-ghost"
              onClick={() => onOpenAuth('staff')}
            >
              Cổng Nhân viên
            </button>
          </div>
        </div>
      </section>

      {/* ==================== FOOTER ==================== */}
      <footer className="landing-footer">
        <div className="landing-container landing-footer-inner">
          <div style={{ fontWeight: 700, fontSize: '0.9rem', color: 'var(--text-main)' }}>
            EventHub — Nền tảng Quản lý Sự kiện &amp; Bán vé
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Hệ thống vé điện tử &amp; soát vé QR trực tuyến
          </div>
        </div>
      </footer>
    </div>
  );
}
