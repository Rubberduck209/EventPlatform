import asyncio
from datetime import timedelta

from database import SessionLocal
from mailer import PermanentMailError, send_email
from models import Notification
from utils import now_vn

MAX_RETRIES = 3            # 1 lần gửi + tối đa 3 lần thử lại
BASE_DELAY_SECONDS = 2     # chờ 2s, 4s, 8s (exponential backoff)
STUCK_AFTER = timedelta(minutes=2)
SCAN_SECONDS = 5


def deliver_notification(notification_id: int) -> None:
    db = SessionLocal()
    try:
        # "Giành quyền" gửi: chỉ 1 nơi đổi được PENDING -> PROCESSING, tránh gửi 2 lần
        claimed = db.query(Notification).filter(
            Notification.id == notification_id,
            Notification.status == "PENDING",
        ).update({"status": "PROCESSING", "next_retry_at": now_vn()}, synchronize_session=False)
        db.commit()
        if claimed != 1:
            return

        n = db.get(Notification, notification_id)
        try:
            send_email(
                n.recipient_destination,
                n.rendered_subject,
                n.rendered_content,
                attachment_name=n.attachment_name,
                attachment_content=n.attachment_content,
            )
            n.status = "SENT"
            n.sent_at = now_vn()
            n.error_log = None
        except PermanentMailError as exc:
            n.status = "FAILED"
            n.error_log = str(exc)[:1000]
        except Exception as exc:
            n.error_log = str(exc)[:1000]
            if n.retry_count >= MAX_RETRIES:
                n.status = "FAILED"
            else:
                n.retry_count += 1
                n.status = "PENDING"
                n.next_retry_at = now_vn() + timedelta(seconds=BASE_DELAY_SECONDS * 2 ** (n.retry_count - 1))
        db.commit()
    finally:
        db.close()


def process_due_notifications() -> None:
    now = now_vn()
    db = SessionLocal()
    try:
        # Service từng bị tắt giữa lúc gửi: trả thư PROCESSING quá lâu về PENDING
        db.query(Notification).filter(
            Notification.status == "PROCESSING",
            Notification.next_retry_at < now - STUCK_AFTER,
        ).update({"status": "PENDING"}, synchronize_session=False)
        db.commit()
        due = [i for (i,) in db.query(Notification.id).filter(
            Notification.status == "PENDING",
            Notification.next_retry_at <= now,
        ).order_by(Notification.id).limit(50).all()]
    finally:
        db.close()
    for notification_id in due:
        deliver_notification(notification_id)


async def retry_loop() -> None:
    while True:
        await asyncio.sleep(SCAN_SECONDS)
        try:
            await asyncio.to_thread(process_due_notifications)
        except Exception as exc:
            print("[retry-loop] Lỗi:", exc)