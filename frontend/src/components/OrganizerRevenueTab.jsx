import React, { useState, useEffect } from 'react';
import { api } from '../api';
import RevenueLineChart from './RevenueLineChart';
import { formatDateTimeVN } from './DateTimePicker';
import { ActivityIcon, ChartBarIcon, TicketIcon, UsersIcon } from './Icons';

const formatVnd = (amount) => `${Number(amount || 0).toLocaleString('vi-VN')} đ`;

const TICKET_STATUS_LABEL = {
  ISSUED: 'Chưa vào',
  CHECKED_IN: 'Đã check-in',
  CANCELLED: 'Đã hủy',
};

const SETTLEMENT_STATUS_LABEL = {
  PENDING: 'Chờ duyệt',
  APPROVED: 'Đã duyệt',
  TRANSFERRED: 'Đã chuyển tiền',
  REJECTED: 'Từ chối',
};

export default function OrganizerRevenueTab({ myEvents = [], onNotify }) {
  const [selectedEventId, setSelectedEventId] = useState('');
  const [bottomTab, setBottomTab] = useState('attendees'); // 'attendees' | 'settlements'
  const [dashboard, setDashboard] = useState(null);
  const [attendees, setAttendees] = useState([]);
  const [settlements, setSettlements] = useState([]);
  const [attendeeQuery, setAttendeeQuery] = useState('');
  const [attendeeStatus, setAttendeeStatus] = useState('');
  const [loading, setLoading] = useState(false);
  const [settling, setSettling] = useState(false);

  useEffect(() => {
    if (!selectedEventId && myEvents.length > 0) {
      const preferred =
        myEvents.find((e) => e.status === 'ON_SALE' || e.status === 'HAPPENING') ||
        myEvents[0];
      setSelectedEventId(String(preferred.id));
    }
  }, [myEvents, selectedEventId]);

  const fetchReportData = async (evId = selectedEventId, q = attendeeQuery, st = attendeeStatus) => {
    setLoading(true);
    try {
      const promises = [api.getSettlements().catch(() => [])];
      if (evId) {
        promises.push(api.getEventReportDashboard(evId));
        promises.push(api.searchEventAttendees(evId, q, st).catch(() => ({ attendees: [] })));
      }
      const [settleList, dashData, attData] = await Promise.all(promises);
      setSettlements(settleList || []);
      if (evId) {
        setDashboard(dashData || null);
        setAttendees(attData?.attendees || []);
      }
    } catch (err) {
      onNotify?.({ text: err.message || 'Không thể tải dữ liệu báo cáo.', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReportData(selectedEventId, attendeeQuery, attendeeStatus);
  }, [selectedEventId]);

  const handleSearchAttendees = async (e) => {
    e.preventDefault();
    if (!selectedEventId) return;
    try {
      const res = await api.searchEventAttendees(selectedEventId, attendeeQuery.trim(), attendeeStatus);
      setAttendees(res?.attendees || []);
    } catch (err) {
      onNotify?.({ text: err.message, type: 'error' });
    }
  };

  const handleCreateSettlement = async () => {
    if (!selectedEventId) return;
    setSettling(true);
    try {
      const res = await api.createOrRefreshSettlement(selectedEventId);
      const msgText = res?.already_settled
        ? `${res.settlement?.settlement_code} đã được duyệt trước đó.`
        : `Đã lập biên bản đối soát ${res.settlement?.settlement_code} (${formatVnd(res.settlement?.payout_amount)}).`;
      onNotify?.({ text: msgText, type: 'success' });
      setBottomTab('settlements');
      await fetchReportData(selectedEventId, attendeeQuery, attendeeStatus);
    } catch (err) {
      onNotify?.({ text: err.message, type: 'error' });
    } finally {
      setSettling(false);
    }
  };

  const selectedEvent = myEvents.find((e) => String(e.id) === String(selectedEventId));
  const isEventEnded = Boolean(
    selectedEvent &&
      (selectedEvent.status === 'COMPLETED' ||
        (selectedEvent.end_time && new Date(selectedEvent.end_time).getTime() <= Date.now()))
  );
  const existingSettlement = settlements.find((s) => String(s.event_id) === String(selectedEventId));

  const cap = dashboard?.capacity || { total: 0, sold: 0, held: 0, available: 0, checked_in: 0 };
  const rev = dashboard?.revenue || { gross_revenue: 0, refunded_amount: 0, net_revenue: 0 };
  const byType = dashboard?.by_ticket_type || [];
  const dailySales = dashboard?.daily_sales || [];
  const maxTypeRev = Math.max(...byType.map((t) => Number(t.revenue || 0)), 1);
  const checkinRate = cap.sold > 0 ? Math.round((cap.checked_in / cap.sold) * 100) : 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
      {/* Banner đồng bộ tông Navy–Blue */}
      <div className="organizer-hero-banner" style={{ marginBottom: 0, padding: '1.1rem 1.4rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem', flexWrap: 'wrap' }}>
          <h1 style={{ fontSize: '1.3rem', fontWeight: 800, margin: 0, letterSpacing: '-0.02em' }}>
            Doanh thu
          </h1>
          <select
            className="form-input"
            style={{
              width: 'auto',
              minWidth: 270,
              height: 38,
              padding: '0.35rem 0.75rem',
              fontSize: '0.84rem',
              background: 'rgba(255, 255, 255, 0.96)',
              borderColor: 'rgba(255, 255, 255, 0.25)',
            }}
            value={selectedEventId}
            onChange={(e) => setSelectedEventId(e.target.value)}
          >
            {myEvents.length === 0 ? (
              <option value="">Chưa có sự kiện</option>
            ) : (
              (() => {
                const sortedIds = [...myEvents].sort((a, b) => a.id - b.id).map((e) => e.id);
                return myEvents.map((ev) => {
                  const seq = ev.org_event_id || (sortedIds.indexOf(ev.id) + 1) || ev.id;
                  return (
                    <option key={ev.id} value={String(ev.id)}>
                      #{seq} — {ev.title}
                    </option>
                  );
                });
              })()
            )}
          </select>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn landing-btn-ghost"
            style={{ padding: '0.42rem 0.85rem', fontSize: '0.8rem' }}
            onClick={() => fetchReportData(selectedEventId, attendeeQuery, attendeeStatus)}
            disabled={loading}
          >
            {loading ? 'Đang tải...' : 'Làm mới'}
          </button>

          {!isEventEnded ? (
            <button
              type="button"
              disabled
              title="Chỉ có thể đối soát sau khi sự kiện kết thúc"
              className="btn"
              style={{
                padding: '0.42rem 0.9rem',
                fontSize: '0.8rem',
                background: 'rgba(148, 163, 184, 0.25)',
                color: '#cbd5e1',
                border: '1px solid rgba(148, 163, 184, 0.35)',
                cursor: 'not-allowed',
              }}
            >
              Yêu cầu đối soát
            </button>
          ) : existingSettlement ? (
            <button
              type="button"
              className="btn landing-btn-light"
              style={{ padding: '0.42rem 0.85rem', fontSize: '0.8rem' }}
              onClick={() => setBottomTab('settlements')}
            >
              Đối soát: {SETTLEMENT_STATUS_LABEL[existingSettlement.status] || existingSettlement.status}
            </button>
          ) : (
            <button
              type="button"
              className="btn landing-btn-light"
              style={{ padding: '0.42rem 0.9rem', fontSize: '0.8rem' }}
              onClick={handleCreateSettlement}
              disabled={!selectedEventId || settling}
            >
              {settling ? 'Đang lập...' : 'Yêu cầu đối soát'}
            </button>
          )}
        </div>
      </div>

      {/* 4 KPI Cards đồng bộ với tab Sự kiện */}
      <div className="org-kpi-grid" style={{ marginBottom: 0 }}>
        <div className="org-kpi-card">
          <div>
            <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              Doanh thu thuần
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#16a34a', marginTop: '0.15rem' }}>
              {formatVnd(rev.net_revenue)}
            </div>
            <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: 2 }}>
              Gộp {formatVnd(rev.gross_revenue)} • Hoàn {formatVnd(rev.refunded_amount)}
            </div>
          </div>
          <div style={{ width: 42, height: 42, borderRadius: 10, background: '#f0fdf4', color: '#16a34a', border: '1px solid #dcfce7', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <ChartBarIcon size={19} />
          </div>
        </div>

        <div className="org-kpi-card">
          <div>
            <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              Vé đã bán
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#2563eb', marginTop: '0.15rem' }}>
              {cap.sold}
              <span style={{ fontSize: '0.9rem', color: '#94a3b8', fontWeight: 600 }}> / {cap.total}</span>
            </div>
            <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: 2 }}>
              Còn {cap.available} • Giữ {cap.held}
            </div>
          </div>
          <div style={{ width: 42, height: 42, borderRadius: 10, background: '#eff6ff', color: '#2563eb', border: '1px solid #dbeafe', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <TicketIcon size={19} />
          </div>
        </div>

        <div className="org-kpi-card">
          <div>
            <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              Check-in
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#7c3aed', marginTop: '0.15rem' }}>
              {cap.checked_in}
              <span style={{ fontSize: '0.9rem', color: '#94a3b8', fontWeight: 600 }}> / {cap.sold}</span>
            </div>
            <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: 2 }}>
              Tỷ lệ {checkinRate}%
            </div>
          </div>
          <div style={{ width: 42, height: 42, borderRadius: 10, background: '#f5f3ff', color: '#7c3aed', border: '1px solid #ede9fe', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <UsersIcon size={19} />
          </div>
        </div>

        <div className="org-kpi-card">
          <div>
            <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              Thực nhận (95%)
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#0f172a', marginTop: '0.15rem' }}>
              {formatVnd(rev.net_revenue * 0.95)}
            </div>
            <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: 2 }}>
              Phí sàn 5%: {formatVnd(rev.net_revenue * 0.05)}
            </div>
          </div>
          <div style={{ width: 42, height: 42, borderRadius: 10, background: '#f8fafc', color: '#0f172a', border: '1px solid #e2e8f0', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <ActivityIcon size={19} />
          </div>
        </div>
      </div>

      {/* Hàng biểu đồ: Line Chart (trái) + Theo loại vé (phải) */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.6fr 1fr', gap: '1rem' }}>
        <div className="card" style={{ marginBottom: 0, padding: '1.1rem 1.25rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
            <span style={{ fontWeight: 700, fontSize: '0.94rem' }}>Doanh thu theo ngày</span>
            <span style={{ fontSize: '0.75rem', color: '#94a3b8' }}>{dailySales.length} ngày</span>
          </div>
          <RevenueLineChart data={dailySales} height={225} accent="#2563eb" />
        </div>

        <div className="card" style={{ marginBottom: 0, padding: '1.1rem 1.25rem' }}>
          <div style={{ fontWeight: 700, fontSize: '0.94rem', marginBottom: '0.75rem' }}>Theo hạng vé</div>
          {byType.length === 0 ? (
            <div style={{ height: 195, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#94a3b8', fontSize: '0.84rem' }}>
              Chưa có dữ liệu bán vé
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {byType.map((item) => {
                const pct = Math.max(6, Math.round((Number(item.revenue || 0) / maxTypeRev) * 100));
                return (
                  <div key={item.ticket_type_id}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontSize: '0.82rem', marginBottom: 4 }}>
                      <strong style={{ color: '#0f172a' }}>{item.ticket_type_name || `#${item.ticket_type_id}`}</strong>
                      <span style={{ fontWeight: 700, color: '#16a34a' }}>{formatVnd(item.revenue)}</span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <div style={{ flex: 1, height: 6, background: '#f1f5f9', borderRadius: 99, overflow: 'hidden' }}>
                        <div style={{ width: `${pct}%`, height: '100%', background: '#2563eb', borderRadius: 99 }} />
                      </div>
                      <span style={{ fontSize: '0.72rem', color: '#64748b', minWidth: 48, textAlign: 'right' }}>
                        {item.sold_quantity} vé
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Khối phía dưới: Người tham dự & Đối soát */}
      <div className="card" style={{ marginBottom: 0, padding: '1.1rem 1.25rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '0.95rem' }}>
          <div style={{ display: 'flex', gap: '0.35rem', background: 'var(--bg-page)', padding: 4, borderRadius: 8, border: '1px solid var(--border)' }}>
            <button
              type="button"
              className={`portal-switch-btn ${bottomTab === 'attendees' ? 'active' : ''}`}
              onClick={() => setBottomTab('attendees')}
            >
              Người tham dự ({attendees.length})
            </button>
            <button
              type="button"
              className={`portal-switch-btn ${bottomTab === 'settlements' ? 'active' : ''}`}
              onClick={() => setBottomTab('settlements')}
            >
              Lịch sử đối soát ({settlements.length})
            </button>
          </div>

          {bottomTab === 'attendees' && (
            <form onSubmit={handleSearchAttendees} style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
              <input
                type="text"
                className="form-input"
                style={{ width: 210, height: 34, padding: '0.3rem 0.65rem', fontSize: '0.8rem' }}
                placeholder="Tên, email hoặc mã vé..."
                value={attendeeQuery}
                onChange={(e) => setAttendeeQuery(e.target.value)}
              />
              <select
                className="form-input"
                style={{ width: 'auto', height: 34, padding: '0.3rem 0.6rem', fontSize: '0.8rem' }}
                value={attendeeStatus}
                onChange={(e) => {
                  setAttendeeStatus(e.target.value);
                  fetchReportData(selectedEventId, attendeeQuery, e.target.value);
                }}
              >
                <option value="">Tất cả</option>
                <option value="ISSUED">Chưa vào</option>
                <option value="CHECKED_IN">Đã check-in</option>
                <option value="CANCELLED">Đã hủy</option>
              </select>
              <button type="submit" className="btn btn-blue" style={{ height: 34, padding: '0 0.85rem', fontSize: '0.78rem' }}>
                Tìm
              </button>
            </form>
          )}
        </div>

        <div key={bottomTab} className="tab-panel-animate">
        {bottomTab === 'attendees' ? (
          attendees.length === 0 ? (
            <div style={{ textAlign: 'center', color: '#94a3b8', padding: '1.5rem', fontSize: '0.84rem' }}>
              Chưa có người tham dự
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Mã vé</th>
                    <th>Khách hàng</th>
                    <th>Hạng / Ghế</th>
                    <th>Trạng thái</th>
                    <th>Check-in</th>
                  </tr>
                </thead>
                <tbody>
                  {attendees.map((a) => (
                    <tr key={a.ticket_code}>
                      <td className="mono"><strong>{a.ticket_code}</strong></td>
                      <td>
                        <div><strong>{a.owner_name}</strong></div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{a.email || `#${a.owner_user_id}`}</div>
                      </td>
                      <td>{a.ticket_type_name || `#${a.ticket_type_id}`}{a.seat_id ? ` • ${a.seat_id}` : ''}</td>
                      <td>
                        <span className={`badge ${a.status === 'CHECKED_IN' ? 'badge-APPROVED' : a.status === 'CANCELLED' ? 'badge-REJECTED' : 'badge-PENDING'}`}>
                          {TICKET_STATUS_LABEL[a.status] || a.status}
                        </span>
                      </td>
                      <td style={{ fontSize: '0.78rem', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                        {a.checked_in_at ? formatDateTimeVN(a.checked_in_at) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : settlements.length === 0 ? (
          <div style={{ textAlign: 'center', color: '#94a3b8', padding: '1.5rem', fontSize: '0.84rem' }}>
            Chưa có biên bản đối soát
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Mã biên bản</th>
                  <th>Sự kiện</th>
                  <th style={{ textAlign: 'right' }}>Thu thuần</th>
                  <th style={{ textAlign: 'right' }}>Phí 5%</th>
                  <th style={{ textAlign: 'right' }}>Thực nhận</th>
                  <th>Trạng thái</th>
                </tr>
              </thead>
              <tbody>
                {settlements.map((s) => (
                  <tr key={s.id}>
                    <td className="mono"><strong>{s.settlement_code}</strong></td>
                    <td>{s.event_title || `#${s.event_id}`}</td>
                    <td style={{ textAlign: 'right' }}>{formatVnd(s.gross_sales)}</td>
                    <td style={{ textAlign: 'right', color: '#dc2626' }}>-{formatVnd(s.platform_fee_amount)}</td>
                    <td style={{ textAlign: 'right', fontWeight: 700, color: '#16a34a' }}>{formatVnd(s.payout_amount)}</td>
                    <td>
                      <span className={`badge ${s.status === 'TRANSFERRED' || s.status === 'APPROVED' ? 'badge-APPROVED' : s.status === 'REJECTED' ? 'badge-REJECTED' : 'badge-PENDING'}`}>
                        {SETTLEMENT_STATUS_LABEL[s.status] || s.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        </div>
      </div>
    </div>
  );
}
