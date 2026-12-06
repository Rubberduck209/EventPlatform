import React, { useState, useEffect, useRef } from 'react';
import { api, setStoredToken, setStoredUser } from '../api';
import ToastNotification from './ToastNotification';

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

export default function AuthModal({ isOpen, onClose, onAuthSuccess, initialTab = 'login' }) {
  const [tab, setTab] = useState(initialTab); // 'login' | 'staff' | 'register'
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [contentHeight, setContentHeight] = useState(null);
  const googleBtnRef = useRef(null);
  const contentRef = useRef(null);

  useEffect(() => {
    if (isOpen) {
      setTab(initialTab || 'login');
      setError('');
    } else {
      setContentHeight(null);
    }
  }, [isOpen, initialTab]);

  useEffect(() => {
    if (!isOpen || !contentRef.current) return;
    const el = contentRef.current;
    const updateHeight = () => setContentHeight(el.scrollHeight);
    updateHeight();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(updateHeight);
    observer.observe(el);
    return () => observer.disconnect();
  }, [isOpen, tab, error]);

  // Login State (Customer / Organizer / Admin)
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');

  // Staff Login State (Multi-tenant theo Mã Ban tổ chức)
  const [staffOrgCode, setStaffOrgCode] = useState('');
  const [staffUsername, setStaffUsername] = useState('');
  const [staffPassword, setStaffPassword] = useState('');

  // Register State
  const [regFullName, setRegFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regPhone, setRegPhone] = useState('');

  const handleRealGoogleCallback = async (response) => {
    setError('');
    setLoading(true);
    try {
      const res = await api.googleLogin(response.credential);
      setStoredToken(res.access_token);
      setStoredUser(res.user);
      onAuthSuccess(res.user);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isOpen) return;
    setError('');

    let attempts = 0;
    const renderGoogleButton = () => {
      if (window.google?.accounts?.id && GOOGLE_CLIENT_ID && googleBtnRef.current) {
        try {
          window.google.accounts.id.initialize({
            client_id: GOOGLE_CLIENT_ID.trim(),
            callback: handleRealGoogleCallback,
            auto_select: false
          });
          googleBtnRef.current.innerHTML = '';
          window.google.accounts.id.renderButton(googleBtnRef.current, {
            theme: 'outline',
            size: 'large',
            width: 390,
            text: tab === 'login' ? 'signin_with' : 'signup_with',
            shape: 'rectangular',
            logo_alignment: 'left'
          });
        } catch (err) {
          console.error('Google GSI error:', err);
        }
      } else if (attempts < 15) {
        attempts += 1;
        timer = setTimeout(renderGoogleButton, 250);
      }
    };

    let timer = setTimeout(renderGoogleButton, 50);
    return () => clearTimeout(timer);
  }, [isOpen, tab]);

  if (!isOpen) return null;

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await api.login({ email: loginEmail.trim(), password: loginPassword });
      setStoredToken(res.access_token);
      setStoredUser(res.user);
      onAuthSuccess(res.user);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleStaffLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await api.staffLogin({
        organizer_code: staffOrgCode.trim(),
        username: staffUsername.trim(),
        password: staffPassword,
      });
      setStoredToken(res.access_token);
      setStoredUser(res.user);
      onAuthSuccess(res.user);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await api.register({
        email: regEmail.trim(),
        password: regPassword,
        full_name: regFullName,
        phone: regPhone || undefined
      });
      const res = await api.login({ email: regEmail.trim(), password: regPassword });
      setStoredToken(res.access_token);
      setStoredUser(res.user);
      onAuthSuccess(res.user);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay">
      <div className="modal-content auth-modal-box">
        <button type="button" className="modal-close-btn" onClick={onClose} title="Đóng" aria-label="Đóng">
          &times;
        </button>

        <div
          className="auth-modal-sizer"
          style={{ height: contentHeight ? `${contentHeight}px` : 'auto' }}
        >
          <div ref={contentRef} style={{ paddingBottom: 2 }}>
            <h2 style={{ fontSize: '1.3rem', fontWeight: 700, marginBottom: '0.25rem' }}>
              {tab === 'login' ? 'Đăng nhập' : tab === 'staff' ? 'Cổng Nhân viên (Staff)' : 'Tạo tài khoản mới'}
            </h2>
        <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginBottom: '1.15rem' }}>
          {tab === 'login'
            ? 'Dành cho Khách hàng, Ban tổ chức và Quản trị viên'
            : tab === 'staff'
            ? 'Nhập Mã Ban tổ chức (VD: ORG-006) cùng tài khoản nhân viên do BTC cấp'
            : 'Đăng ký tài khoản Khách hàng để đặt vé và tham gia sự kiện'}
        </p>

        <div className="auth-segment" style={{ marginBottom: tab === 'staff' ? '1.15rem' : '0.75rem' }}>
          <span
            className="auth-segment-pill"
            style={{ transform: tab === 'staff' ? 'translateX(100%)' : 'translateX(0%)' }}
          />
          <button
            type="button"
            className={`auth-segment-btn ${tab !== 'staff' ? 'active' : ''}`}
            onClick={() => { if (tab === 'staff') setTab('login'); setError(''); }}
          >
            Người dùng
          </button>
          <button
            type="button"
            className={`auth-segment-btn ${tab === 'staff' ? 'active' : ''}`}
            onClick={() => { setTab('staff'); setError(''); }}
          >
            Nhân viên
          </button>
        </div>

        {tab !== 'staff' && (
          <div className="auth-subtabs">
            <span
              className="auth-subtabs-indicator"
              style={{ transform: tab === 'register' ? 'translateX(100%)' : 'translateX(0%)' }}
            />
            <button
              type="button"
              className={`auth-subtab-btn ${tab === 'login' ? 'active' : ''}`}
              onClick={() => { setTab('login'); setError(''); }}
            >
              Đăng nhập
            </button>
            <button
              type="button"
              className={`auth-subtab-btn ${tab === 'register' ? 'active' : ''}`}
              onClick={() => { setTab('register'); setError(''); }}
            >
              Đăng ký
            </button>
          </div>
        )}

        <ToastNotification
          msg={error ? { text: error, type: 'error' } : null}
          onClose={() => setError('')}
        />

        <div key={tab} className="auth-panel-animate">
        {tab !== 'staff' && (
          <>
            {/* NÚT ĐĂNG NHẬP GOOGLE OAUTH 2.0 CHÍNH THỨC */}
            <div style={{ display: 'flex', justifyContent: 'center', minHeight: 44, marginBottom: '0.25rem' }}>
              <div ref={googleBtnRef} id="googleSignInBtnContainer" style={{ display: 'flex', justifyContent: 'center', width: '100%' }} />
            </div>

            <div className="divider">HOẶC DÙNG TÀI KHOẢN</div>
          </>
        )}

        {tab === 'login' ? (
          <form onSubmit={handleLogin}>
            <div className="form-group">
              <label className="form-label">Email hoặc Tên đăng nhập</label>
              <input
                type="text"
                required
                className="form-input"
                placeholder="Nhập email hoặc tên đăng nhập"
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
              />
            </div>

            <div className="form-group">
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                <label className="form-label" style={{ marginBottom: 0 }}>Mật khẩu</label>
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', fontSize: '0.76rem', cursor: 'pointer', fontWeight: 600 }}
                >
                  {showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                </button>
              </div>
              <input
                type={showPassword ? 'text' : 'password'}
                required
                className="form-input"
                placeholder="Nhập mật khẩu"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: '100%', padding: '0.7rem', marginTop: '0.25rem' }} disabled={loading}>
              {loading ? 'Đang xác thực...' : 'Đăng nhập'}
            </button>
          </form>
        ) : tab === 'staff' ? (
          <form onSubmit={handleStaffLogin}>
            <div className="form-group">
              <label className="form-label">Mã Ban tổ chức</label>
              <input
                type="text"
                required
                className="form-input mono"
                placeholder="VD: ORG-006 hoặc 6"
                value={staffOrgCode}
                onChange={(e) => setStaffOrgCode(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Tên đăng nhập nhân viên</label>
              <input
                type="text"
                required
                className="form-input"
                placeholder="VD: soatve1 hoặc staff@gmail.com"
                value={staffUsername}
                onChange={(e) => setStaffUsername(e.target.value)}
              />
            </div>

            <div className="form-group">
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                <label className="form-label" style={{ marginBottom: 0 }}>Mật khẩu</label>
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', fontSize: '0.76rem', cursor: 'pointer', fontWeight: 600 }}
                >
                  {showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                </button>
              </div>
              <input
                type={showPassword ? 'text' : 'password'}
                required
                className="form-input"
                placeholder="Nhập mật khẩu"
                value={staffPassword}
                onChange={(e) => setStaffPassword(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: '100%', padding: '0.7rem', marginTop: '0.25rem' }} disabled={loading}>
              {loading ? 'Đang xác thực...' : 'Đăng nhập Nhân viên'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleRegister}>
            <div className="form-group">
              <label className="form-label">Họ và tên</label>
              <input
                type="text"
                required
                className="form-input"
                placeholder="Nhập họ và tên"
                value={regFullName}
                onChange={(e) => setRegFullName(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Địa chỉ Email</label>
              <input
                type="email"
                required
                className="form-input"
                placeholder="name@example.com"
                value={regEmail}
                onChange={(e) => setRegEmail(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Mật khẩu</label>
              <input
                type="password"
                required
                minLength={6}
                className="form-input"
                placeholder="Tối thiểu 6 ký tự"
                value={regPassword}
                onChange={(e) => setRegPassword(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Số điện thoại</label>
              <input
                type="tel"
                className="form-input"
                placeholder="Nhập số điện thoại liên hệ"
                value={regPhone}
                onChange={(e) => setRegPhone(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: '100%', padding: '0.7rem', marginTop: '0.25rem' }} disabled={loading}>
              {loading ? 'Đang tạo tài khoản...' : 'Đăng ký tài khoản'}
            </button>
          </form>
        )}
        </div>
          </div>
        </div>
      </div>
    </div>
  );
}
