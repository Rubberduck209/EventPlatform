import React, { useState, useEffect } from 'react';
import { api } from '../api';
import RevenueLineChart from './RevenueLineChart';

const formatVnd = (amount) => `${Number(amount || 0).toLocaleString('vi-VN')} đ`;

export default function AdminRevenueTab({ onNotify }) {
  const [overview, setOverview] = useState(null);
  const [settlements, setSettlements] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(false);

  const fetchAdminReports = async () => {
    setLoading(true);
    try {
      const [ov, settles] = await Promise.all([
        api.getAdminReportOverview(),
        api.getSettlements().catch(() => [])
      ]);
      setOverview(ov || null);
      setSettlements(settles || []);
    } catch (err) {
      onNotify?.({ text: err.message || 'Không thể tải báo cáo.', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAdminReports();
  }, []);

  const handleUpdateSettlement = async (settlement, newStatus) => {
    try {
      await api.updateSettlementStatus(settlement.id, newStatus);
      const label = newStatus === 'APPROVED' ? 'Đã duyệt' : newStatus === 'TRANSFERRED' ? 'Đã chuyển tiền' : 'Đã từ chối';
      onNotify?.({
        text: `${label} ${settlement.settlement_code} (${formatVnd(settlement.payout_amount)}).`,
        type: 'success'
      });
      await fetchAdminReports();
    } catch (err) {
      onNotify?.({ text: err.message, type: 'error' });
    }
  };

  const dailySales = overview?.daily_sales || [];
  const topEvents = overview?.top_events || [];
  const filteredSettlements = statusFilter
    ? settlements.filter((s) => s.status === statusFilter)
    : settlements;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {/* 4 KPI Cards Toàn sàn tối giản */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '0.85rem' }}>
        <div className="card" style={{ marginBottom: 0, padding: '0.95rem 1.15rem' }}>
          <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', fontWeight: 600 }}>Doanh thu thuần</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#16a34a', marginTop: '0.2rem' }}>
            {formatVnd(overview?.total_net_revenue)}
          </div>
          <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: '0.2rem' }}>
            Gộp {formatVnd(overview?.total_gross_revenue)} • Hoàn {formatVnd(overview?.total_refunded_amount)}
          </div>
        </div>

        <div className="card" style={{ marginBottom: 0, padding: '0.95rem 1.15rem' }}>
          <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', fontWeight: 600 }}>Phí nền tảng ({overview?.platform_fee_percent ?? 5}%)</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#2563eb', marginTop: '0.2rem' }}>
            {formatVnd(overview?.estimated_platform_fee)}
          </div>
          <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: '0.2rem' }}>Hoa hồng sàn</div>
        </div>

        <div className="card" style={{ marginBottom: 0, padding: '0.95rem 1.15rem' }}>
          <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', fontWeight: 600 }}>Sự kiện</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#0f172a', marginTop: '0.2rem' }}>
            {overview?.total_events ?? 0}
          </div>
          <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: '0.2rem' }}>
            Đang mở bán: {overview?.active_events_count ?? 0}
          </div>
        </div>

        <div className="card" style={{ marginBottom: 0, padding: '0.95rem 1.15rem' }}>
          <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', fontWeight: 600 }}>Vé bán / Check-in</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#7c3aed', marginTop: '0.2rem' }}>
            {overview?.total_tickets_sold ?? 0}
            <span style={{ fontSize: '0.88rem', color: '#94a3b8', fontWeight: 600 }}> / {overview?.total_tickets_checked_in ?? 0}</span>
          </div>
          <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: '0.2rem' }}>Toàn hệ thống</div>
        </div>
      </div>

      {/* 2 cột: Biểu đồ đường toàn sàn + Top sự kiện */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.35fr 1fr', gap: '0.85rem' }}>
        <div className="card" style={{ marginBottom: 0, padding: '1rem 1.15rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.65rem' }}>
            <span style={{ fontWeight: 700, fontSize: '0.92rem' }}>Biểu đồ doanh thu toàn sàn</span>
            <button
              type="button"
              className="btn btn-outline"
              style={{ padding: '0.24rem 0.6rem', fontSize: '0.74rem' }}
              onClick={fetchAdminReports}
              disabled={loading}
            >
              {loading ? '...' : 'Làm mới'}
            </button>
          </div>
          <RevenueLineChart data={dailySales} height={225} accent="#16a34a" />
        </div>

        <div className="card" style={{ marginBottom: 0, padding: '1rem 1.15rem' }}>
          <div style={{ fontWeight: 700, fontSize: '0.92rem', marginBottom: '0.65rem' }}>Top sự kiện</div>
          {topEvents.length === 0 ? (
            <div style={{ height: 190, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#94a3b8', fontSize: '0.84rem' }}>
              Chưa có dữ liệu
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Sự kiện</th>
                  <th>Vé</th>
                  <th style={{ textAlign: 'right' }}>Doanh thu</th>
                </tr>
              </thead>
              <tbody>
                {topEvents.map((ev) => (
                  <tr key={ev.event_id}>
                    <td>
                      <strong>{ev.event_title || `#${ev.event_id}`}</strong>
                    </td>
                    <td>{ev.tickets_sold}</td>
                    <td style={{ textAlign: 'right', fontWeight: 700, color: '#16a34a' }}>{formatVnd(ev.gross_revenue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Bảng duyệt đối soát gọn nhẹ */}
      <div className="card" style={{ marginBottom: 0, padding: '1rem 1.15rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
          <span style={{ fontWeight: 700, fontSize: '0.92rem' }}>Đối soát doanh thu (5%)</span>
          <select
            className="form-input"
            style={{ width: 'auto', padding: '0.32rem 0.65rem', fontSize: '0.8rem' }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">Tất cả ({settlements.length})</option>
            <option value="PENDING">PENDING</option>
            <option value="APPROVED">APPROVED</option>
            <option value="TRANSFERRED">TRANSFERRED</option>
            <option value="REJECTED">REJECTED</option>
          </select>
        </div>

        {filteredSettlements.length === 0 ? (
          <div style={{ textAlign: 'center', color: '#94a3b8', padding: '1.5rem', fontSize: '0.84rem' }}>
            Chưa có biên bản đối soát
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Mã</th>
                <th>Sự kiện</th>
                <th style={{ textAlign: 'right' }}>Thu thuần</th>
                <th style={{ textAlign: 'right' }}>Phí 5%</th>
                <th style={{ textAlign: 'right' }}>Chi trả</th>
                <th>Trạng thái</th>
                <th style={{ textAlign: 'right' }}>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {filteredSettlements.map((s) => (
                <tr key={s.id}>
                  <td className="mono"><strong>{s.settlement_code}</strong></td>
                  <td>{s.event_title || `#${s.event_id}`}</td>
                  <td style={{ textAlign: 'right' }}>{formatVnd(s.gross_sales)}</td>
                  <td style={{ textAlign: 'right', color: '#2563eb' }}>{formatVnd(s.platform_fee_amount)}</td>
                  <td style={{ textAlign: 'right', fontWeight: 700, color: '#16a34a' }}>{formatVnd(s.payout_amount)}</td>
                  <td>
                    <span className={`badge ${s.status === 'TRANSFERRED' || s.status === 'APPROVED' ? 'badge-APPROVED' : s.status === 'REJECTED' ? 'badge-REJECTED' : 'badge-PENDING'}`}>
                      {s.status}
                    </span>
                  </td>
                  <td style={{ textAlign: 'right' }}>
                    <div style={{ display: 'inline-flex', gap: '0.35rem' }}>
                      {s.status === 'PENDING' && (
                        <>
                          <button
                            type="button"
                            className="btn btn-success"
                            style={{ padding: '0.26rem 0.58rem', fontSize: '0.74rem' }}
                            onClick={() => handleUpdateSettlement(s, 'APPROVED')}
                          >
                            Duyệt
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger"
                            style={{ padding: '0.26rem 0.58rem', fontSize: '0.74rem' }}
                            onClick={() => handleUpdateSettlement(s, 'REJECTED')}
                          >
                            Từ chối
                          </button>
                        </>
                      )}
                      {s.status === 'APPROVED' && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          style={{ padding: '0.26rem 0.62rem', fontSize: '0.74rem' }}
                          onClick={() => handleUpdateSettlement(s, 'TRANSFERRED')}
                        >
                          Đã chuyển
                        </button>
                      )}
                      {s.status === 'TRANSFERRED' && (
                        <span style={{ fontSize: '0.74rem', color: '#16a34a', fontWeight: 600 }}>Xong</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
