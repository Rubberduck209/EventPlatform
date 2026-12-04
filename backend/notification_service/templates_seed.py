from sqlalchemy.orm import Session

from models import NotificationTemplate

HEAD = """<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:24px 12px;background:#f1f5f9;font-family:Arial,Helvetica,sans-serif;color:#1e293b;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e2e8f0;">
<tr><td style="background:#1d4ed8;padding:20px 28px;color:#ffffff;font-size:20px;font-weight:bold;">{{ app_name }}</td></tr>
<tr><td style="padding:28px;font-size:15px;line-height:1.6;">"""

FOOT = """</td></tr>
<tr><td style="background:#f8fafc;padding:16px 28px;font-size:12px;color:#64748b;border-top:1px solid #e2e8f0;">Email tự động từ {{ app_name }}. Vui lòng không trả lời thư này.</td></tr>
</table></td></tr></table></body></html>"""


def page(inner: str) -> str:
    return HEAD + inner + FOOT


def rows(*items: tuple[str, str]) -> str:
    cells = "".join(
        '<tr><td style="padding:6px 0;color:#64748b;">' + label + '</td>'
        '<td style="padding:6px 0;text-align:right;"><b>' + value + "</b></td></tr>"
        for label, value in items
    )
    return '<table role="presentation" width="100%" style="margin:16px 0;border-top:1px solid #e2e8f0;border-bottom:1px solid #e2e8f0;">' + cells + "</table>"


DEFAULT_TEMPLATES = [
    {
        "template_code": "BOOKING_HELD",
        "subject_template": "[{{ app_name }}] Đơn #{{ booking_id }} đang giữ chỗ, thanh toán trước {{ expires_at }}",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Bạn đã giữ chỗ thành công cho <b>{{ event_title }}</b>. Vui lòng thanh toán trong <b>10 phút</b>, "
            "nếu không đơn sẽ tự động hủy và chỗ được trả lại.</p>"
            + rows(
                ("Mã đơn", "#{{ booking_id }}"),
                ("Chỗ đã giữ", "{{ seats_text }}"),
                ("Tổng tiền", "{{ total_amount | vnd }}"),
                ("Hạn thanh toán", "{{ expires_at }}"),
            )
        ),
    },
    {
        "template_code": "PAYMENT_SUCCESS",
        "subject_template": "[{{ app_name }}] Thanh toán thành công đơn #{{ booking_id }}",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Chúng tôi đã nhận được thanh toán của bạn. Vé điện tử sẽ được gửi trong email tiếp theo.</p>"
            + rows(
                ("Mã đơn", "#{{ booking_id }}"),
                ("Mã giao dịch", "{{ payment_code }}"),
                ("Số tiền", "{{ amount | vnd }}"),
            )
        ),
    },
    {
        "template_code": "TICKET_ISSUED",
        "subject_template": "[{{ app_name }}] Vé điện tử của bạn cho {{ event_title }}",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Vé của bạn cho <b>{{ event_title }}</b> đã sẵn sàng. Hãy đưa mã QR cho nhân viên quét tại cổng.</p>"
            '<table role="presentation" width="100%" style="margin:16px 0;border-top:1px solid #e2e8f0;">'
            "{% for t in tickets %}"
            '<tr><td style="padding:8px 0;border-bottom:1px solid #e2e8f0;"><b>{{ t.ticket_code }}</b><br>'
            '<span style="color:#64748b;">{{ t.ticket_type_id }}{% if t.seat_id %} · Ghế {{ t.seat_id }}{% endif %}</span></td></tr>'
            "{% endfor %}"
            "</table>"
        ),
    },
    {
        "template_code": "EVENT_TIME_CHANGED",
        "subject_template": "[{{ app_name }}] {{ event_title }} đổi lịch diễn",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Ban tổ chức vừa thay đổi thời gian của sự kiện <b>{{ event_title }}</b>. Vé của bạn vẫn có hiệu lực.</p>"
            + rows(("Thời gian cũ", "{{ old_start }}"), ("Thời gian mới", "{{ new_start }}"))
        ),
    },
    {
        "template_code": "EVENT_CANCELLED",
        "subject_template": "[{{ app_name }}] {{ event_title }} đã bị hủy",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Rất tiếc, sự kiện <b>{{ event_title }}</b> đã bị hủy.</p>"
            "<p>Lý do: {{ reason }}</p>"
            "<p>Bạn sẽ được hoàn tiền theo chính sách của sự kiện.</p>"
        ),
    },
    {
        "template_code": "PAYMENT_REFUNDED",
        "subject_template": "[{{ app_name }}] Hoàn tiền đơn #{{ booking_id }}",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Yêu cầu hoàn tiền của bạn đã được xử lý.</p>"
            + rows(
                ("Mã đơn", "#{{ booking_id }}"),
                ("Số tiền hoàn", "{{ refund_amount | vnd }}"),
                ("Lý do", "{{ reason }}"),
            )
        ),
    },
    {
        "template_code": "EVENT_REMINDER_24H",
        "subject_template": "[{{ app_name }}] Nhắc lịch: {{ event_title }} sắp diễn ra sau 24 giờ!",
        "body_template": page(
            "<p>Xin chào <b>{{ user_name }}</b>,</p>"
            "<p>Sự kiện <b>{{ event_title }}</b> mà bạn đã mua vé sẽ diễn ra trong vòng 24 giờ tới. "
            "Vui lòng chuẩn bị sẵn mã QR vé điện tử và đến sớm để check-in thuận tiện.</p>"
            + rows(
                ("Sự kiện", "{{ event_title }}"),
                ("Thời gian", "{{ start_time }}"),
                ("Địa điểm", "{{ venue_name }}"),
            )
            + "<p style='color:#475569;font-size:13px;'>Email này có đính kèm tệp lịch <b>event.ics</b> để bạn thêm nhanh vào Google Calendar / Apple Calendar.</p>"
        ),
    },
]


def seed_templates(db: Session) -> None:
    """Thêm các mẫu mặc định còn thiếu, không ghi đè mẫu đã có."""
    existing = {code for (code,) in db.query(NotificationTemplate.template_code).filter(NotificationTemplate.channel == "EMAIL")}
    for template in DEFAULT_TEMPLATES:
        if template["template_code"] not in existing:
            db.add(NotificationTemplate(channel="EMAIL", **template))
    db.commit()