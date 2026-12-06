import React, { useState, useEffect } from 'react';
import { api } from '../api';
import ToastNotification from './ToastNotification';
import AdminRevenueTab from './AdminRevenueTab';

const cleanName = (val) => (val ? String(val).replace(/\s*\([^)]*\)/g, '').trim() : '');

const STATUS_LABELS = {
  APPROVED: 'Đã duyệt',
  PENDING: 'Chờ duyệt',
  REJECTED: 'Từ chối',
};

export default function AdminView({ user, onLogout }) {
  const [tab, setTab] = useState('pending'); // 'pending' | 'all' | 'revenue'
  const [pendingList, setPendingList] = useState([]);
  const [allOrganizers, setAllOrganizers] = useState([]);
  const [allStaff, setAllStaff] = useState([]);
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState({ text: '', type: '' });
  const [logs, setLogs] = useState([]);

  const [statusFilter, setStatusFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [docModal, setDocModal] = useState(null);

  const fetchAdminData = async () => {
    setLoading(true);
    try {
      const [pending, allOrgs, staffList] = await Promise.all([
        api.getPendingOrganizers(),
        api.getAllOrganizers().catch(() => []),
        api.getMyManagedStaff().catch(() => []),
      ]);
      setPendingList(pending || []);
      setAllOrganizers(allOrgs || []);
      setAllStaff(staffList || []);
    } catch (err) {
      setMsg({ text: err.message, type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAdminData();
  }, []);

  const handleReview = async (userId, orgName, status) => {
    setMsg({ text: '', type: '' });
    try {
      await api.reviewOrganizer(userId, status);
      const actionText = status === 'APPROVED' ? 'Phê duyệt' : 'Từ chối';
      setMsg({
        text: `Đã ${actionText.toLowerCase()} hồ sơ "${cleanName(orgName)}".`,
        type: 'success',
      });
      setLogs((prev) => [
        {
          time: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
          action: status,
          detail: `${actionText} hồ sơ "${cleanName(orgName)}" (#${userId})`,
        },
        ...prev,
      ]);
      await fetchAdminData();
    } catch (err) {
      setMsg({ text: err.message, type: 'error' });
    }
  };

  const approvedOrganizers = allOrganizers.filter((o) => o.approval_status === 'APPROVED');
  const rejectedOrganizers = allOrganizers.filter((o) => o.approval_status === 'REJECTED');
  const approvedCount = approvedOrganizers.length;
  const rejectedCount = rejectedOrganizers.length;

  const filterBySearch = (list) => {
    const q = searchQuery.toLowerCase().trim();
    if (!q) return list;
    return list.filter(
      (item) =>
        String(item.user_id).includes(q) ||
        (item.organization_name || '').toLowerCase().includes(q) ||
        (item.tax_code || '').toLowerCase().includes(q) ||
        (item.contact_phone || '').toLowerCase().includes(q) ||
        (item.user_email || '').toLowerCase().includes(q) ||
        (item.user_full_name || '').toLowerCase().includes(q)
    );
  };

  const filteredApproved = filterBySearch(approvedOrganizers);
  const filteredRejected = filterBySearch(rejectedOrganizers);

  return (
    <div style={{ minHeight: '100vh', background: '#f8fafc' }}>
      {/* Navy-Blue Topbar */}
      <header
        style={{
          background: 'linear-gradient(135deg, #0f172a 0%, #1e293b 65%, #1d4ed8 100%)',
          color: '#ffffff',
          boxShadow: '0 4px 16px rgba(15, 23, 42, 0.14)',
        }}
      >
        <div
          style={{
            maxWidth: 1440,
            margin: '0 auto',
            padding: '0.85rem 2rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '1rem',
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 9,
                background: 'rgba(255, 255, 255, 0.16)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 800,
                fontSize: '0.9rem',
                letterSpacing: '0.02em',
              }}
            >
              EH
            </div>
            <div>
              <div style={{ fontSize: '1rem', fontWeight: 700, lineHeight: 1.2 }}>Quản trị hệ thống</div>
              <div style={{ fontSize: '0.74rem', color: 'rgba(255, 255, 255, 0.72)' }}>
                {cleanName(user?.full_name) || 'Quản trị viên'}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <button
              type="button"
              onClick={fetchAdminData}
              disabled={loading}
              style={{
                background: 'rgba(255, 255, 255, 0.12)',
                color: '#ffffff',
                border: '1px solid rgba(255, 255, 255, 0.22)',
                borderRadius: 8,
                padding: '0.42rem 0.9rem',
                fontSize: '0.82rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              {loading ? 'Đang tải...' : 'Làm mới'}
            </button>
            <button
              type="button"
              onClick={onLogout}
              style={{
                background: '#ffffff',
                color: '#0f172a',
                border: 'none',
                borderRadius: 8,
                padding: '0.42rem 0.9rem',
                fontSize: '0.82rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Đăng xuất
            </button>
          </div>
        </div>
      </header>

      <div style={{ maxWidth: 1440, margin: '0 auto', padding: '1.5rem 2rem 2.5rem' }}>
        <ToastNotification msg={msg} onClose={() => setMsg({ text: '', type: '' })} />

        {/* 4 KPI Cards */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '1rem', marginBottom: '1.25rem' }}>
          <div className="card" style={{ marginBottom: 0, padding: '1rem 1.25rem' }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)' }}>Hồ sơ chờ duyệt</div>
            <div style={{ fontSize: '1.65rem', fontWeight: 800, marginTop: '0.25rem', color: pendingList.length > 0 ? '#d97706' : '#0f172a' }}>
              {pendingList.length}
            </div>
          </div>
          <div className="card" style={{ marginBottom: 0, padding: '1rem 1.25rem' }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)' }}>Ban tổ chức hoạt động</div>
            <div style={{ fontSize: '1.65rem', fontWeight: 800, marginTop: '0.25rem', color: '#16a34a' }}>
              {approvedCount}
            </div>
          </div>
          <div className="card" style={{ marginBottom: 0, padding: '1rem 1.25rem' }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)' }}>Từ chối / Thu hồi</div>
            <div style={{ fontSize: '1.65rem', fontWeight: 800, marginTop: '0.25rem', color: rejectedCount > 0 ? '#dc2626' : '#0f172a' }}>
              {rejectedCount}
            </div>
          </div>
          <div className="card" style={{ marginBottom: 0, padding: '1rem 1.25rem' }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)' }}>Nhân sự sự kiện</div>
            <div style={{ fontSize: '1.65rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
              {allStaff.length}
            </div>
          </div>
        </div>

        {/* Thanh chuyển Tab */}
        <div
          style={{
            display: 'inline-flex',
            gap: '0.35rem',
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 10,
            padding: '0.3rem',
            marginBottom: '1.15rem',
          }}
        >
          {[
            { id: 'pending', label: 'Chờ duyệt', count: pendingList.length },
            { id: 'approved', label: 'Ban tổ chức', count: approvedCount },
            { id: 'rejected', label: 'Từ chối / Thu hồi', count: rejectedCount },
            { id: 'revenue', label: 'Doanh thu & Đối soát', count: null },
          ].map((t) => {
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.45rem',
                  padding: '0.45rem 0.95rem',
                  borderRadius: 7,
                  border: 'none',
                  background: active ? '#1e293b' : 'transparent',
                  color: active ? '#ffffff' : '#475569',
                  fontSize: '0.84rem',
                  fontWeight: 600,
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                <span>{t.label}</span>
                {t.count !== null && (
                  <span
                    style={{
                      background: active ? '#2563eb' : '#f1f5f9',
                      color: active ? '#ffffff' : '#475569',
                      padding: '0.08rem 0.45rem',
                      borderRadius: 999,
                      fontSize: '0.72rem',
                      fontWeight: 700,
                    }}
                  >
                    {t.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div key={tab} className="tab-panel-animate">
        {/* TAB 1: Hồ sơ chờ duyệt */}
        {tab === 'pending' && (
          <div className="card">
            <div className="card-header">
              <span className="card-title">Hồ sơ đăng ký Ban tổ chức</span>
              <span className="badge badge-PENDING">{pendingList.length} hồ sơ</span>
            </div>

            {pendingList.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '2.5rem', color: 'var(--text-muted)', background: '#f8fafc', borderRadius: 8 }}>
                Không có hồ sơ chờ duyệt
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 72 }}>ID</th>
                      <th>Doanh nghiệp / Tổ chức</th>
                      <th>Mã số thuế</th>
                      <th>Điện thoại</th>
                      <th>Giấy phép</th>
                      <th>Trạng thái</th>
                      <th style={{ textAlign: 'right' }}>Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pendingList.map((item) => (
                      <tr key={item.user_id}>
                        <td className="mono">#{item.user_id}</td>
                        <td>
                          <div style={{ fontWeight: 600, color: '#0f172a' }}>{cleanName(item.organization_name)}</div>
                          {item.user_email && (
                            <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{item.user_email}</div>
                          )}
                        </td>
                        <td className="mono">{item.tax_code || '—'}</td>
                        <td>{item.contact_phone}</td>
                        <td>
                          {item.business_license_url ? (
                            <button
                              type="button"
                              style={{
                                background: 'none',
                                border: 'none',
                                color: '#2563eb',
                                fontWeight: 600,
                                cursor: 'pointer',
                                padding: 0,
                                fontSize: '0.82rem',
                              }}
                              onClick={() => setDocModal(item)}
                            >
                              Xem tài liệu
                            </button>
                          ) : (
                            <span style={{ color: 'var(--text-muted)' }}>Chưa nộp</span>
                          )}
                        </td>
                        <td>
                          <span className="badge badge-PENDING">Chờ duyệt</span>
                        </td>
                        <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                          <div style={{ display: 'inline-flex', gap: '0.4rem' }}>
                            <button
                              type="button"
                              className="btn btn-success"
                              style={{ padding: '0.35rem 0.8rem', fontSize: '0.78rem', whiteSpace: 'nowrap' }}
                              onClick={() => handleReview(item.user_id, item.organization_name, 'APPROVED')}
                            >
                              Phê duyệt
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger"
                              style={{ padding: '0.35rem 0.8rem', fontSize: '0.78rem', whiteSpace: 'nowrap' }}
                              onClick={() => handleReview(item.user_id, item.organization_name, 'REJECTED')}
                            >
                              Từ chối
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* TAB 2 & TAB 3: Ban tổ chức đã duyệt / Từ chối & Thu hồi */}
        {(tab === 'approved' || tab === 'rejected') && (() => {
          const isApprovedTab = tab === 'approved';
          const list = isApprovedTab ? filteredApproved : filteredRejected;
          return (
            <div className="card">
              <div className="card-header" style={{ flexWrap: 'wrap', gap: '0.75rem' }}>
                <span className="card-title">
                  {isApprovedTab ? 'Ban tổ chức đang hoạt động' : 'Hồ sơ bị từ chối / Đã thu hồi'}
                </span>

                <input
                  type="text"
                  className="form-input"
                  style={{ width: 250, padding: '0.38rem 0.7rem', fontSize: '0.82rem' }}
                  placeholder="Tìm tên, MST, email, SĐT..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>

              {list.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '2.5rem', color: 'var(--text-muted)', background: '#f8fafc', borderRadius: 8 }}>
                  {isApprovedTab ? 'Chưa có Ban tổ chức nào đang hoạt động' : 'Không có hồ sơ bị từ chối hoặc thu hồi'}
                </div>
              ) : (
                <div style={{ overflowX: 'auto' }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th style={{ width: 68 }}>ID</th>
                        <th>Doanh nghiệp / Tổ chức</th>
                        <th>Đại diện</th>
                        <th>Mã số thuế</th>
                        <th>Điện thoại</th>
                        <th>Giấy phép</th>
                        <th>Trạng thái</th>
                        <th>Ngày tạo</th>
                        <th style={{ textAlign: 'right' }}>Thao tác</th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.map((item) => (
                        <tr key={item.user_id}>
                          <td className="mono">#{item.user_id}</td>
                          <td style={{ fontWeight: 600, color: '#0f172a' }}>{cleanName(item.organization_name)}</td>
                          <td>
                            <div>{cleanName(item.user_full_name) || '—'}</div>
                            <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>{item.user_email || '—'}</div>
                          </td>
                          <td className="mono">{item.tax_code || '—'}</td>
                          <td>{item.contact_phone}</td>
                          <td>
                            {item.business_license_url ? (
                              <button
                                type="button"
                                style={{
                                  background: 'none',
                                  border: 'none',
                                  color: '#2563eb',
                                  fontWeight: 600,
                                  cursor: 'pointer',
                                  padding: 0,
                                  fontSize: '0.82rem',
                                }}
                                onClick={() => setDocModal(item)}
                              >
                                Xem tài liệu
                              </button>
                            ) : (
                              <span style={{ color: 'var(--text-muted)' }}>Chưa nộp</span>
                            )}
                          </td>
                          <td style={{ whiteSpace: 'nowrap' }}>
                            <span className={`badge ${isApprovedTab ? 'badge-APPROVED' : 'badge-REJECTED'}`}>
                              {isApprovedTab ? 'Đã duyệt' : 'Từ chối'}
                            </span>
                          </td>
                          <td style={{ fontSize: '0.78rem', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                            {new Date(item.created_at).toLocaleDateString('vi-VN')}
                          </td>
                          <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                            {isApprovedTab ? (
                              <button
                                type="button"
                                className="btn btn-outline"
                                style={{ padding: '0.3rem 0.75rem', fontSize: '0.76rem', color: '#dc2626', borderColor: '#fca5a5' }}
                                onClick={() => {
                                  if (window.confirm(`Thu hồi quyền Ban tổ chức của "${cleanName(item.organization_name)}"?`)) {
                                    handleReview(item.user_id, item.organization_name, 'REJECTED');
                                  }
                                }}
                              >
                                Thu hồi
                              </button>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-blue"
                                style={{ padding: '0.3rem 0.75rem', fontSize: '0.76rem' }}
                                onClick={() => handleReview(item.user_id, item.organization_name, 'APPROVED')}
                              >
                                Duyệt lại
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          );
        })()}

        {/* TAB 3: Doanh thu & Đối soát */}
        {tab === 'revenue' && <AdminRevenueTab onNotify={setMsg} />}
        </div>

        {/* Modal Xem Hồ sơ Giấy phép */}
        {docModal && (
          <div
            onClick={() => setDocModal(null)}
            style={{
              position: 'fixed',
              inset: 0,
              background: 'rgba(15, 23, 42, 0.65)',
              backdropFilter: 'blur(4px)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              zIndex: 1100,
              padding: '1rem',
            }}
          >
            <div
              className="auth-modal-box"
              onClick={(e) => e.stopPropagation()}
              style={{
                maxWidth: 460,
                width: '100%',
                background: '#ffffff',
                borderRadius: 14,
                overflow: 'hidden',
                boxShadow: '0 25px 50px -12px rgba(15, 23, 42, 0.4)',
              }}
            >
              <div
                style={{
                  background: 'linear-gradient(135deg, #0f172a 0%, #1e293b 65%, #1d4ed8 100%)',
                  padding: '1rem 1.25rem',
                  color: '#ffffff',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                }}
              >
                <div>
                  <div style={{ fontWeight: 700, fontSize: '0.98rem' }}>Hồ sơ giấy phép</div>
                  <div style={{ fontSize: '0.76rem', color: 'rgba(255, 255, 255, 0.78)' }}>
                    #{docModal.user_id} — {cleanName(docModal.organization_name)}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setDocModal(null)}
                  style={{
                    background: 'rgba(255, 255, 255, 0.14)',
                    color: '#ffffff',
                    border: 'none',
                    borderRadius: 8,
                    width: 28,
                    height: 28,
                    cursor: 'pointer',
                  }}
                >
                  ✕
                </button>
              </div>

              <div style={{ padding: '1.25rem' }}>
                <div style={{ fontSize: '0.84rem', display: 'flex', flexDirection: 'column', gap: '0.65rem', marginBottom: '1.15rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #f1f5f9', paddingBottom: '0.45rem' }}>
                    <span style={{ color: 'var(--text-muted)' }}>Doanh nghiệp</span>
                    <strong>{cleanName(docModal.organization_name)}</strong>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #f1f5f9', paddingBottom: '0.45rem' }}>
                    <span style={{ color: 'var(--text-muted)' }}>Mã số thuế</span>
                    <strong className="mono">{docModal.tax_code || '—'}</strong>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #f1f5f9', paddingBottom: '0.45rem' }}>
                    <span style={{ color: 'var(--text-muted)' }}>Điện thoại</span>
                    <strong>{docModal.contact_phone}</strong>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #f1f5f9', paddingBottom: '0.45rem' }}>
                    <span style={{ color: 'var(--text-muted)' }}>Trạng thái</span>
                    <span className={`badge badge-${docModal.approval_status}`}>
                      {STATUS_LABELS[docModal.approval_status] || docModal.approval_status}
                    </span>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-muted)', display: 'block', marginBottom: '0.3rem' }}>Liên kết giấy phép</span>
                    <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, padding: '0.55rem 0.75rem', wordBreak: 'break-all', fontSize: '0.78rem' }}>
                      <a href={docModal.business_license_url} target="_blank" rel="noreferrer" style={{ color: '#2563eb' }}>
                        {docModal.business_license_url}
                      </a>
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
                  <button
                    type="button"
                    className="btn btn-outline"
                    style={{ padding: '0.45rem 0.9rem', fontSize: '0.82rem' }}
                    onClick={() => setDocModal(null)}
                  >
                    Đóng
                  </button>
                  <a
                    href={docModal.business_license_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-blue"
                    style={{ textDecoration: 'none', padding: '0.45rem 0.95rem', fontSize: '0.82rem' }}
                  >
                    Mở tài liệu
                  </a>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Lịch sử thao tác */}
        {logs.length > 0 && (
          <div className="card" style={{ marginTop: '1rem' }}>
            <div className="card-header">
              <span className="card-title">Lịch sử thao tác</span>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 110 }}>Thời gian</th>
                  <th style={{ width: 120 }}>Trạng thái</th>
                  <th>Nội dung</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((l, idx) => (
                  <tr key={idx}>
                    <td className="mono">{l.time}</td>
                    <td>
                      <span className={`badge badge-${l.action}`}>{STATUS_LABELS[l.action] || l.action}</span>
                    </td>
                    <td>{l.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
