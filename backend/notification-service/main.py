import asyncio
from contextlib import asynccontextmanager
import os
import secrets
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine, get_db
from delivery import deliver_notification, retry_loop
from mailer import MAIL_MODE
from models import Notification, NotificationTemplate
from rendering import RenderError, render_email
from templates_seed import seed_templates
from utils import now_vn

load_dotenv()
Base.metadata.create_all(bind=engine)
with engine.connect() as conn:
    for ddl in (
        "ALTER TABLE notifications ADD COLUMN dedupe_key VARCHAR(120) NULL UNIQUE AFTER id",
        "ALTER TABLE notifications ADD COLUMN next_retry_at DATETIME NULL AFTER retry_count",
        "ALTER TABLE notifications MODIFY COLUMN status VARCHAR(15) NOT NULL DEFAULT 'PENDING'",
        "ALTER TABLE notifications MODIFY COLUMN recipient_user_id VARCHAR(50) NULL",
        "ALTER TABLE notifications MODIFY COLUMN event_reference_id VARCHAR(50) NULL",
    ):
        try:
            conn.execute(text(ddl))
            conn.commit()
        except Exception:
            pass
with SessionLocal() as session:
    seed_templates(session)
    if session.query(Notification).count() == 0:
        now = now_vn()
        session.add_all([
            Notification(
                dedupe_key="BOOKING_HELD:101",
                recipient_user_id="3",
                recipient_destination="customer1@gmail.com",
                channel="EMAIL",
                template_code="BOOKING_HELD",
                rendered_subject="[EventHub] Đơn #101 đang giữ chỗ, thanh toán trước 14:30",
                rendered_content="<p>Xin chào <b>Nguyễn Văn An</b>, bạn đã giữ chỗ thành công cho <b>TDTU Music Festival 2027</b> (Ghế A01, Vé Đứng Fanzone x1 - 650.000 đ).</p>",
                event_reference_id="101",
                status="SENT",
                retry_count=0,
                sent_at=now,
                created_at=now,
            ),
            Notification(
                dedupe_key="TICKET_ISSUED:101",
                recipient_user_id="3",
                recipient_destination="customer1@gmail.com",
                channel="EMAIL",
                template_code="TICKET_ISSUED",
                rendered_subject="[EventHub] Vé điện tử của bạn cho TDTU Music Festival 2027",
                rendered_content="<p>Xin chào <b>Nguyễn Văn An</b>, vé điện tử QR (<b>TK-2027-AN-VIP01</b>, <b>TK-2027-AN-FAN01</b>) cho <b>TDTU Music Festival 2027</b> đã sẵn sàng.</p>",
                event_reference_id="101",
                status="SENT",
                retry_count=0,
                sent_at=now,
                created_at=now,
            ),
        ])
        session.commit()

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "EventHub")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(retry_loop())
    yield
    task.cancel()


app = FastAPI(title="Notification Service", lifespan=lifespan)


def require_internal_key(x_internal_key: str = Header(default="")):
    if not INTERNAL_API_KEY or not secrets.compare_digest(
        x_internal_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai khóa nội bộ!")


class SendRequest(BaseModel):
    template_code: str
    recipient_email: str = Field(max_length=191, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    recipient_user_id: Optional[str] = None
    variables: dict[str, Any] = Field(default_factory=dict)
    event_reference_id: Optional[str] = Field(default=None, max_length=50)
    dedupe_key: Optional[str] = Field(default=None, max_length=120)


def notification_to_dict(n: Notification, include_content: bool = False) -> dict:
    data = {
        "id": n.id,
        "template_code": n.template_code,
        "recipient": n.recipient_destination,
        "subject": n.rendered_subject,
        "status": n.status,
        "retry_count": n.retry_count,
        "error_log": n.error_log,
        "event_reference_id": n.event_reference_id,
        "created_at": n.created_at,
        "sent_at": n.sent_at,
    }
    if include_content:
        data["content"] = n.rendered_content
    return data


def find_duplicate(db: Session, dedupe_key: Optional[str]) -> Optional[Notification]:
    if not dedupe_key:
        return None
    return db.query(Notification).filter(Notification.dedupe_key == dedupe_key).first()


def duplicate_response(n: Notification) -> dict:
    return {"id": n.id, "status": n.status, "duplicate": True}


@app.get("/health")
def health():
    return {"status": "ok", "service": "notification-service", "mail_mode": MAIL_MODE}


@app.post(
    "/api/v1/notifications/send",
    status_code=202,
    dependencies=[Depends(require_internal_key)],
)
def send_notification(
    req: SendRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    db: Session = Depends(get_db),
):
    existing = find_duplicate(db, req.dedupe_key)
    if existing:
        response.status_code = 200
        return duplicate_response(existing)

    template = (
        db.query(NotificationTemplate)
        .filter(
            NotificationTemplate.template_code == req.template_code,
            NotificationTemplate.channel == "EMAIL",
        )
        .first()
    )
    if not template:
        raise HTTPException(
            status_code=404, detail=f"Không có mẫu thông báo '{req.template_code}'!"
        )

    try:
        subject, body = render_email(
            template.subject_template,
            template.body_template,
            {"app_name": MAIL_FROM_NAME, **req.variables},
        )
    except RenderError as exc:
        raise HTTPException(status_code=422, detail=f"Không render được mẫu: {exc}")

    now = now_vn()
    notification = Notification(
        dedupe_key=req.dedupe_key,
        recipient_user_id=req.recipient_user_id,
        recipient_destination=req.recipient_email,
        channel="EMAIL",
        template_code=req.template_code,
        rendered_subject=subject[:255],
        rendered_content=body,
        event_reference_id=req.event_reference_id,
        status="PENDING",
        next_retry_at=now,
        created_at=now,
    )
    db.add(notification)
    try:
        db.commit()
    except IntegrityError:
        # Hai request cùng dedupe_key: UNIQUE chỉ cho một bên tạo được
        db.rollback()
        existing = find_duplicate(db, req.dedupe_key)
        if existing:
            response.status_code = 200
            return duplicate_response(existing)
        raise HTTPException(
            status_code=409, detail="Không tạo được thông báo, vui lòng thử lại!"
        )

    background_tasks.add_task(deliver_notification, notification.id)
    return {"id": notification.id, "status": "PENDING", "duplicate": False}


@app.get("/api/v1/notifications", dependencies=[Depends(require_internal_key)])
def list_notifications(
    status: Optional[str] = None,
    email: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    query = db.query(Notification)
    if status:
        query = query.filter(Notification.status == status)
    if email:
        query = query.filter(Notification.recipient_destination == email)
    rows = query.order_by(Notification.id.desc()).limit(min(limit, 200)).all()
    return [notification_to_dict(n) for n in rows]


@app.get(
    "/api/v1/notifications/{notification_id}",
    dependencies=[Depends(require_internal_key)],
)
def get_notification(notification_id: int, db: Session = Depends(get_db)):
    notification = db.get(Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông báo!")
    return notification_to_dict(notification, include_content=True)


@app.get("/api/v1/notifications/{notification_id}/preview", response_class=HTMLResponse)
def preview_notification(notification_id: int, db: Session = Depends(get_db)):
    # Hộp thư ảo chỉ mở ở SANDBOX, vì nội dung thư chứa thông tin cá nhân
    if MAIL_MODE != "SANDBOX":
        raise HTTPException(status_code=404, detail="Chỉ xem được ở chế độ SANDBOX!")
    notification = db.get(Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông báo!")
    return HTMLResponse(notification.rendered_content)
