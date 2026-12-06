import React, { useState, useEffect } from 'react';
import Navbar from './components/Navbar';
import LandingPage from './components/LandingPage';
import AuthModal from './components/AuthModal';
import CustomerView from './components/CustomerView';
import OrganizerView from './components/OrganizerView';
import AdminView from './components/AdminView';
import StaffView from './components/StaffView';
import ToastNotification from './components/ToastNotification';
import {
  api,
  getStoredToken,
  getTokenExpirationMs,
  MAX_SESSION_DURATION_MS,
  removeStoredToken,
  removeStoredUser,
  setStoredToken,
  setStoredUser,
} from './api';

export default function App() {
  const [user, setUser] = useState(null);
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [authInitialTab, setAuthInitialTab] = useState('login');
  const [sessionNotice, setSessionNotice] = useState(null);

  const openAuthModal = (tab = 'login') => {
    setAuthInitialTab(typeof tab === 'string' ? tab : 'login');
    setIsAuthOpen(true);
  };

  const handleLogout = (expiredReason = false) => {
    removeStoredToken();
    removeStoredUser();
    setUser(null);
    if (expiredReason === true) {
      setSessionNotice({
        text: 'Phiên đăng nhập (tối đa 2 giờ) đã hết hạn. Vui lòng đăng nhập lại.',
        type: 'error',
      });
      setIsAuthOpen(true);
    } else {
      setSessionNotice(null);
    }
  };

  const refreshUser = async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      return;
    }
    try {
      const res = await api.refreshToken();
      setStoredToken(res.access_token);
      setUser(res.user);
      setStoredUser(res.user);
    } catch {
      handleLogout();
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  // Tự động kiểm tra và đăng xuất ngay khi phiên chạm mốc tối đa 2 tiếng (kể cả khi treo tab / ẩn trình duyệt)
  useEffect(() => {
    const onExpiredEvent = () => handleLogout(true);
    window.addEventListener('auth:session-expired', onExpiredEvent);
    return () => window.removeEventListener('auth:session-expired', onExpiredEvent);
  }, []);

  useEffect(() => {
    if (!user) return;
    const rawToken = localStorage.getItem('token');
    const expMs = getTokenExpirationMs(rawToken);
    const deadlineMs = expMs ? Math.min(expMs, Date.now() + MAX_SESSION_DURATION_MS) : Date.now() + MAX_SESSION_DURATION_MS;

    const checkSession = () => {
      if (Date.now() >= deadlineMs) {
        handleLogout(true);
      }
    };

    checkSession();
    const remainingMs = Math.max(0, deadlineMs - Date.now());
    const logoutTimer = setTimeout(() => handleLogout(true), remainingMs);

    const onVisibilityOrFocus = () => {
      if (document.visibilityState === 'visible') {
        checkSession();
      }
    };
    document.addEventListener('visibilitychange', onVisibilityOrFocus);
    window.addEventListener('focus', onVisibilityOrFocus);

    return () => {
      clearTimeout(logoutTimer);
      document.removeEventListener('visibilitychange', onVisibilityOrFocus);
      window.removeEventListener('focus', onVisibilityOrFocus);
    };
  }, [user]);

  const handleAuthSuccess = (userData) => {
    setSessionNotice(null);
    setUser(userData);
  };

  return (
    <div>
      {!user ? (
        <>
          <Navbar onOpenAuth={openAuthModal} />
          <ToastNotification msg={sessionNotice} onClose={() => setSessionNotice(null)} />
          <LandingPage onOpenAuth={openAuthModal} />
        </>
      ) : (
        <>
          {user.role === 'ADMIN' && <AdminView user={user} onLogout={() => handleLogout(false)} />}
          {user.role === 'ORGANIZER' && <OrganizerView user={user} onLogout={() => handleLogout(false)} />}
          {user.role === 'STAFF' && <StaffView user={user} onLogout={() => handleLogout(false)} />}
          {user.role === 'CUSTOMER' && <CustomerView user={user} onProfileUpdated={refreshUser} onLogout={() => handleLogout(false)} />}
        </>
      )}

      <AuthModal
        isOpen={isAuthOpen}
        initialTab={authInitialTab}
        onClose={() => setIsAuthOpen(false)}
        onAuthSuccess={handleAuthSuccess}
      />
    </div>
  );
}
