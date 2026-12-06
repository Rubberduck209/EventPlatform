import React from 'react';

const pad2 = (n) => String(n).padStart(2, '0');

export const toLocalInputDateTime = (dtValue) => {
  if (!dtValue) return '';
  const d = new Date(dtValue);
  if (Number.isNaN(d.getTime())) return '';
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
};

export const formatDateTimeVN = (dtValue) => {
  if (!dtValue) return '—';
  const d = new Date(dtValue);
  if (Number.isNaN(d.getTime())) return '—';
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())} ${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}/${d.getFullYear()}`;
};

export default function DateTimePicker({
  value = '',
  onChange,
  required = false,
  max,
  min,
  defaultTime = '08:00',
  compact = false,
}) {
  const safeVal = typeof value === 'string' ? value : '';
  const [datePart = '', timePart = ''] = safeVal.includes('T') ? safeVal.split('T') : [safeVal, ''];
  const cleanTime = timePart ? timePart.slice(0, 5) : '';
  const maxDate = max && max.includes('T') ? max.split('T')[0] : max || undefined;
  const minDate = min && min.includes('T') ? min.split('T')[0] : min || undefined;

  const inputStyle = compact
    ? { fontSize: '0.8rem', padding: '0.35rem 0.5rem', minWidth: 0 }
    : { minWidth: 0 };

  const handleDateChange = (e) => {
    const nextDate = e.target.value;
    if (!nextDate) {
      onChange('');
      return;
    }
    onChange(`${nextDate}T${cleanTime || defaultTime}`);
  };

  const handleTimeChange = (e) => {
    const nextTime = e.target.value;
    if (!datePart && !nextTime) {
      onChange('');
      return;
    }
    const baseDate = datePart || toLocalInputDateTime(new Date()).split('T')[0];
    onChange(`${baseDate}T${nextTime || defaultTime}`);
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1.35fr 1fr', gap: '0.45rem' }}>
      <input
        type="date"
        required={required}
        className="form-input"
        style={inputStyle}
        value={datePart}
        min={minDate}
        max={maxDate}
        onChange={handleDateChange}
        aria-label="Ngày"
      />
      <input
        type="time"
        required={required}
        className="form-input"
        style={inputStyle}
        value={cleanTime}
        onChange={handleTimeChange}
        aria-label="Giờ"
      />
    </div>
  );
}
