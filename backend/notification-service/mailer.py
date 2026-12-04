import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

MAIL_MODE = os.getenv("MAIL_MODE", "SANDBOX").upper()
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "EventHub")


class PermanentMailError(Exception):
    """Lỗi vĩnh viễn (sai mật khẩu, địa chỉ bị từ chối): thử lại cũng vô ích."""


def send_email(to: str, subject: str, html: str) -> None:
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