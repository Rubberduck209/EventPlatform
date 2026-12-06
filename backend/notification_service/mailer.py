from datetime import datetime, timedelta
import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

MAIL_MODE = os.getenv("MAIL_MODE", "SANDBOX").upper()
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "EventHub")


class PermanentMailError(Exception):
    """Lỗi vĩnh viễn (sai mật khẩu, địa chỉ bị từ chối): thử lại cũng vô ích."""


def build_ics_calendar(
    event_id: str,
    title: str,
    start_time: datetime,
    end_time: Optional[datetime] = None,
    venue_name: str = "",
    description: str = "",
) -> str:
    """Sinh nội dung tệp lịch chuẩn iCalendar (.ics) đính kèm vào email nhắc nhở 24h."""
    dt_end = end_time or (start_time + timedelta(hours=3))
    fmt = lambda dt: (dt - timedelta(hours=7)).strftime("%Y%m%dT%H%M%SZ")
    esc = lambda s: str(s or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    now_stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//EventHub SOA//Notification Service//VI",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:event-{event_id}@eventhub.vn",
        f"DTSTAMP:{now_stamp}",
        f"DTSTART:{fmt(start_time)}",
        f"DTEND:{fmt(dt_end)}",
        f"SUMMARY:{esc(title)}",
        f"LOCATION:{esc(venue_name)}",
        f"DESCRIPTION:{esc(description or f'Nhắc lịch tham dự sự kiện {title}')}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def send_email(
    to: str,
    subject: str,
    html: str,
    attachment_name: Optional[str] = None,
    attachment_content: Optional[str] = None,
) -> None:
    if MAIL_MODE == "SANDBOX":
        return  # chỉ lưu database, không gửi thật

    if not SMTP_USER or not SMTP_PASSWORD:
        raise PermanentMailError("Thiếu SMTP_USER hoặc SMTP_PASSWORD trong .env")

    message = EmailMessage()
    message["From"] = formataddr((MAIL_FROM_NAME, SMTP_USER))
    message["To"] = to
    message["Subject"] = subject
    message.set_content("Vui lòng mở email bằng ứng dụng hỗ trợ HTML.")
    message.add_alternative(html, subtype="html")

    if attachment_name and attachment_content:
        maintype, subtype = ("text", "calendar") if attachment_name.lower().endswith(".ics") else ("application", "octet-stream")
        message.add_attachment(
            attachment_content.encode("utf-8"),
            maintype=maintype,
            subtype=subtype,
            filename=attachment_name,
        )

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD.replace(" ", ""))
            server.send_message(message)
    except smtplib.SMTPRecipientsRefused as exc:
        raise PermanentMailError(f"Địa chỉ nhận bị từ chối: {exc}") from exc
    except smtplib.SMTPResponseException as exc:
        # 5xx (kể cả 535 sai mật khẩu) là vĩnh viễn; 4xx là tạm thời
        if 500 <= exc.smtp_code < 600:
            raise PermanentMailError(f"SMTP {exc.smtp_code}: {exc.smtp_error!r}") from exc
        raise
    # Lỗi mạng (timeout, từ chối kết nối, ngắt giữa chừng) để nguyên: coi là tạm thời
