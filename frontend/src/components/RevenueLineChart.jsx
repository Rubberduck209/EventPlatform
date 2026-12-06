import React, { useState } from 'react';

const formatShortVnd = (v) => {
  const n = Number(v || 0);
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n % 1_000_000 === 0 ? 0 : 1)}tr`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}k`;
  return String(n);
};

const formatDateShort = (dateStr) => {
  if (!dateStr) return '';
  const parts = String(dateStr).split('-');
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : dateStr;
};

export default function RevenueLineChart({ data = [], height = 220, accent = '#2563eb' }) {
  const [hoveredIdx, setHoveredIdx] = useState(null);

  if (!data || data.length === 0) {
    return (
      <div style={{ height, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#94a3b8', fontSize: '0.84rem' }}>
        Chưa có dữ liệu doanh thu
      </div>
    );
  }

  const W = 560;
  const H = height;
  const padL = 46;
  const padR = 20;
  const padT = 22;
  const padB = 30;
  const chartW = W - padL - padR;
  const chartH = H - padT - padB;

  const maxVal = Math.max(...data.map((d) => Number(d.revenue || 0)), 1);
  const niceMax = Math.ceil(maxVal / 100000) * 100000 || maxVal;

  const points = data.map((d, i) => {
    const x = data.length === 1 ? padL + chartW / 2 : padL + (i / (data.length - 1)) * chartW;
    const y = padT + chartH - (Number(d.revenue || 0) / niceMax) * chartH;
    return { x, y, ...d };
  });

  const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  const areaPath =
    points.length > 1
      ? `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${(padT + chartH).toFixed(1)} L ${points[0].x.toFixed(1)} ${(padT + chartH).toFixed(1)} Z`
      : '';

  const yTicks = [0, 0.5, 1];
  const gradId = `revGrad-${accent.replace('#', '')}`;
  const activePoint = hoveredIdx !== null ? points[hoveredIdx] : null;

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block', overflow: 'visible' }}>
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity="0.22" />
            <stop offset="100%" stopColor={accent} stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {/* Horizontal grid lines */}
        {yTicks.map((ratio) => {
          const y = padT + chartH - ratio * chartH;
          const val = niceMax * ratio;
          return (
            <g key={ratio}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" strokeWidth="1" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#94a3b8">
                {formatShortVnd(val)}
              </text>
            </g>
          );
        })}

        {/* Area fill */}
        {areaPath && <path d={areaPath} fill={`url(#${gradId})`} />}

        {/* Main line */}
        {points.length > 1 && (
          <path d={linePath} fill="none" stroke={accent} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        )}

        {/* Active vertical guide */}
        {activePoint && (
          <line
            x1={activePoint.x}
            y1={padT}
            x2={activePoint.x}
            y2={padT + chartH}
            stroke={accent}
            strokeOpacity="0.35"
            strokeDasharray="3 3"
          />
        )}

        {/* Data points & X labels */}
        {points.map((p, idx) => {
          const isHovered = hoveredIdx === idx;
          return (
            <g
              key={p.date || idx}
              style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHoveredIdx(idx)}
              onMouseLeave={() => setHoveredIdx(null)}
            >
              <circle cx={p.x} cy={p.y} r="14" fill="transparent" />
              <circle
                cx={p.x}
                cy={p.y}
                r={isHovered ? 6 : 4.2}
                fill="#ffffff"
                stroke={accent}
                strokeWidth={isHovered ? 3 : 2.5}
              />
              <text x={p.x} y={H - 8} textAnchor="middle" fontSize="11" fill={isHovered ? '#0f172a' : '#64748b'} fontWeight={isHovered ? 700 : 500}>
                {formatDateShort(p.date)}
              </text>
            </g>
          );
        })}

        {/* Tooltip */}
        {activePoint && (() => {
          const boxW = 148;
          const boxH = 44;
          const bx = Math.min(Math.max(activePoint.x - boxW / 2, padL), W - padR - boxW);
          const by = Math.max(4, activePoint.y - boxH - 12);
          return (
            <g pointerEvents="none">
              <rect x={bx} y={by} width={boxW} height={boxH} rx="8" fill="#0f172a" fillOpacity="0.94" />
              <text x={bx + 10} y={by + 17} fontSize="11" fill="#cbd5e1" fontWeight="600">
                {activePoint.date} • {activePoint.tickets_sold} vé
              </text>
              <text x={bx + 10} y={by + 34} fontSize="12" fill="#4ade80" fontWeight="700">
                {Number(activePoint.revenue || 0).toLocaleString('vi-VN')} đ
              </text>
            </g>
          );
        })()}
      </svg>
    </div>
  );
}
