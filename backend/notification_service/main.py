from dotenv import load_dotenv
load_dotenv()

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import os
import secrets
from typing import Any, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine, get_db
from delivery import deliver_notification, retry_loop
from mailer import MAIL_MODE, build_ics_calendar
from models import Notification, NotificationTemplate
from rendering import RenderError, render_email
from templates_seed import seed_templates
from utils import now_vn

Base.metadata.create_all(bind=engine)
with engine.connect() as conn:
    for ddl in (
        "ALTER TABLE notifications ADD COLUMN dedupe_key VARCHAR(120) NULL UNIQUE AFTER id",
        "ALTER TABLE notifications ADD COLUMN next_retry_at DATETIME NULL AFTER retry_count",
        "ALTER TABLE notifications ADD COLUMN attachment_name VARCHAR(120) NULL AFTER rendered_content",
        "ALTER TABLE notifications ADD COLUMN attachment_content LONGTEXT NULL AFTER attachment_name",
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
IDENTITY_SERVICE_URL = os.getenv("IDENTITY_SERVICE_URL", "http://localhost:8001").rstrip("/")
EVENT_SERVICE_URL = os.getenv("EVENT_SERVICE_URL", "http://localhost:8002").rstrip("/")
TICKET_SERVICE_URL = os.getenv("TICKET_SERVICE_URL", "http://localhost:8005").rstrip("/")
REMINDER_SCAN_SECONDS = int(os.getenv("REMINDER_SCAN_SECONDS", "300"))


def _fetch_event_ticket_holders(event_id: str) -> list[dict[str, str]]:
    """Lấy danh sách khách hàng duy nhất đã mua vé (ISSUED) của sự kiện qua REST (Database-per-Service)."""
    import requests

    holders: dict[str, dict[str, str]] = {}
    try:
        resp = requests.get(
            f"{TICKET_SERVICE_URL}/events/{event_id}/tickets",
            headers={"x-internal-key": INTERNAL_API_KEY},
            timeout=5,
        )
        if resp.status_code != 200:
            return []
        tickets = resp.json() or []
    except Exception:
        return []

    for t in tickets:
        if t.get("status") not in ("ISSUED", "CHECKED_IN"):
            continue
        uid = str(t.get("owner_user_id") or "").strip()
        if not uid or uid in holders:
            continue
        name = str(t.get("owner_name") or "").strip() or f"Khách hàng #{uid}"
        email = None
        try:
            u_resp = requests.get(
                f"{IDENTITY_SERVICE_URL}/internal/users/{uid}",
                headers={"x-internal-key": INTERNAL_API_KEY},
                timeout=3,
            )
            if u_resp.status_code == 200:
                u_data = u_resp.json() or {}
                email = u_data.get("email")
                name = str(u_data.get("full_name") or "").strip() or name
        except Exception:
            pass
        if email and "@" in email:
            holders[uid] = {"user_id": uid, "email": email, "user_name": name}
    return list(holders.values())


def _enqueue_one(
    db: Session,
    template_code: str,
    recipient_email: str,
    recipient_user_id: Optional[str],
    variables: dict[str, Any],
    event_reference_id: Optional[str],
    dedupe_key: Optional[str],
    attachment_name: Optional[str] = None,
    attachment_content: Optional[str] = None,
) -> tuple[Notification, bool]:
    existing = find_duplicate(db, dedupe_key)
    if existing:
        return existing, True

    template = (
        db.query(NotificationTemplate)
        .filter(
            NotificationTemplate.template_code == template_code,
            NotificationTemplate.channel == "EMAIL",
        )
        .first()
    )
    if not template:
        raise HTTPException(
            status_code=404, detail=f"Không có mẫu thông báo '{template_code}'!"
        )

    try:
        subject, body = render_email(
            template.subject_template,
            template.body_template,
            {"app_name": MAIL_FROM_NAME, **variables},
        )
    except RenderError as exc:
        raise HTTPException(status_code=422, detail=f"Không render được mẫu: {exc}")

    now = now_vn()
    notification = Notification(
        dedupe_key=dedupe_key,
        recipient_user_id=recipient_user_id,
        recipient_destination=recipient_email,
        channel="EMAIL",
        template_code=template_code,
        rendered_subject=subject[:255],
        rendered_content=body,
        attachment_name=attachment_name,
        attachment_content=attachment_content,
        event_reference_id=event_reference_id,
        status="PENDING",
        next_retry_at=now,
        created_at=now,
    )
    db.add(notification)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = find_duplicate(db, dedupe_key)
        if existing:
            return existing, True
        raise HTTPException(
            status_code=409, detail="Không tạo được thông báo, vui lòng thử lại!"
        )
    return notification, False


def run_24h_reminders_once() -> dict:
    """Quét các sự kiện sắp diễn ra trong vòng 24 giờ tới từ Event Service và gửi nhắc nhở kèm file lịch .ics."""
    import requests

    try:
        resp = requests.get(f"{EVENT_SERVICE_URL}/api/v1/events/public", timeout=5)
        if resp.status_code != 200:
            return {"events_checked": 0, "queued": 0}
        events = resp.json() or []
    except Exception:
        return {"events_checked": 0, "queued": 0}

    now_utc = datetime.utcnow()
    horizon = now_utc + timedelta(hours=24)
    queued = 0
    matched_events = 0

    with SessionLocal() as db:
        for ev in events:
            start_raw = ev.get("start_time")
            if not start_raw:
                continue
            try:
                start_dt = datetime.fromisoformat(str(start_raw).replace("Z", "")).replace(tzinfo=None)
            except ValueError:
                continue
            if not (now_utc <= start_dt <= horizon):
                continue

            matched_events += 1
            ev_id = str(ev.get("id"))
            ev_title = str(ev.get("title") or f"Sự kiện #{ev_id}")
            venue_name = str(ev.get("venue_name") or "Đang cập nhật")
            end_dt = None
            if ev.get("end_time"):
                try:
                    end_dt = datetime.fromisoformat(str(ev["end_time"]).replace("Z", "")).replace(tzinfo=None)
                except ValueError:
                    end_dt = None

            ics_data = build_ics_calendar(
                event_id=ev_id,
                title=ev_title,
                start_time=start_dt,
                end_time=end_dt,
                venue_name=venue_name,
            )
            holders = _fetch_event_ticket_holders(ev_id)
            for h in holders:
                try:
                    noti, is_dup = _enqueue_one(
                        db=db,
                        template_code="EVENT_REMINDER_24H",
                        recipient_email=h["email"],
                        recipient_user_id=h["user_id"],
                        variables={
                            "user_name": h["user_name"],
                            "event_title": ev_title,
                            "start_time": start_dt.strftime("%H:%M %d/%m/%Y"),
                            "venue_name": venue_name,
                        },
                        event_reference_id=ev_id,
                        dedupe_key=f"EVENT_REMINDER_24H:{ev_id}:{h['user_id']}",
                        attachment_name=f"event-{ev_id}.ics",
                        attachment_content=ics_data,
                    )
                    if not is_dup:
                        deliver_notification(noti.id)
                        queued += 1
                except Exception:
                    continue

    return {"events_checked": matched_events, "queued": queued}


async def reminder_24h_loop():
    """Chạy nền định kỳ quét sự kiện sắp diễn ra trong 24h tới để tự động gửi nhắc nhở kèm file .ics."""
    while True:
        await asyncio.sleep(REMINDER_SCAN_SECONDS)
        try:
            res = await asyncio.to_thread(run_24h_reminders_once)
            if res.get("queued"):
                print(f"[reminder-24h] Đã gửi {res['queued']} email nhắc lịch kèm .ics")
        except Exception as exc:
            print("[reminder-24h] Lỗi:", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    retry_task = asyncio.create_task(retry_loop())
    reminder_task = asyncio.create_task(reminder_24h_loop())
    yield
    retry_task.cancel()
    reminder_task.cancel()


app = FastAPI(title="Notification Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

try:
    from prometheus_fastapi_instrumentator import Instrumentator
    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
except ImportError:
    pass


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
    attachment_name: Optional[str] = Field(default=None, max_length=120)
    attachment_content: Optional[str] = None


class BroadcastEventRequest(BaseModel):
    event_id: str
    template_code: str  # EVENT_TIME_CHANGED | EVENT_CANCELLED | EVENT_REMINDER_24H
    variables: dict[str, Any] = Field(default_factory=dict)
    dedupe_prefix: Optional[str] = None
    include_ics: bool = False
    start_time_iso: Optional[str] = None
    end_time_iso: Optional[str] = None
    venue_name: Optional[str] = None


class TemplateUpdateRequest(BaseModel):
    subject_template: str = Field(min_length=1, max_length=255)
    body_template: str = Field(min_length=1)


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
        "has_attachment": bool(n.attachment_name and n.attachment_content),
        "attachment_name": n.attachment_name,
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


@app.get("/api/v1/notifications/templates", dependencies=[Depends(require_internal_key)])
def list_templates(db: Session = Depends(get_db)):
    rows = db.query(NotificationTemplate).order_by(NotificationTemplate.id.asc()).all()
    return [
        {
            "id": t.id,
            "template_code": t.template_code,
            "channel": t.channel,
            "subject_template": t.subject_template,
            "body_template": t.body_template,
            "updated_at": t.updated_at,
        }
        for t in rows
    ]


@app.put("/api/v1/notifications/templates/{template_code}", dependencies=[Depends(require_internal_key)])
def upsert_template(
    template_code: str,
    req: TemplateUpdateRequest,
    db: Session = Depends(get_db),
):
    code = template_code.strip().upper()
    tpl = (
        db.query(NotificationTemplate)
        .filter(NotificationTemplate.template_code == code, NotificationTemplate.channel == "EMAIL")
        .first()
    )
    if tpl:
        tpl.subject_template = req.subject_template
        tpl.body_template = req.body_template
    else:
        tpl = NotificationTemplate(
            template_code=code,
            channel="EMAIL",
            subject_template=req.subject_template,
            body_template=req.body_template,
        )
        db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return {
        "id": tpl.id,
        "template_code": tpl.template_code,
        "channel": tpl.channel,
        "subject_template": tpl.subject_template,
    }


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
    notification, is_dup = _enqueue_one(
        db=db,
        template_code=req.template_code,
        recipient_email=req.recipient_email,
        recipient_user_id=req.recipient_user_id,
        variables=req.variables,
        event_reference_id=req.event_reference_id,
        dedupe_key=req.dedupe_key,
        attachment_name=req.attachment_name,
        attachment_content=req.attachment_content,
    )
    if is_dup:
        response.status_code = 200
        return duplicate_response(notification)

    background_tasks.add_task(deliver_notification, notification.id)
    return {"id": notification.id, "status": "PENDING", "duplicate": False}


@app.post(
    "/api/v1/notifications/broadcast-event",
    status_code=202,
    dependencies=[Depends(require_internal_key)],
)
def broadcast_event_notification(
    req: BroadcastEventRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Gửi thông báo hàng loạt (đổi giờ, hủy sự kiện, nhắc lịch 24h) cho toàn bộ người đã mua vé của sự kiện."""
    holders = _fetch_event_ticket_holders(req.event_id)
    ics_name = None
    ics_content = None
    if req.include_ics and req.start_time_iso:
        try:
            start_dt = datetime.fromisoformat(req.start_time_iso.replace("Z", "")).replace(tzinfo=None)
            end_dt = (
                datetime.fromisoformat(req.end_time_iso.replace("Z", "")).replace(tzinfo=None)
                if req.end_time_iso
                else None
            )
            ics_name = f"event-{req.event_id}.ics"
            ics_content = build_ics_calendar(
                event_id=req.event_id,
                title=str(req.variables.get("event_title") or f"Sự kiện #{req.event_id}"),
                start_time=start_dt,
                end_time=end_dt,
                venue_name=str(req.venue_name or req.variables.get("venue_name") or ""),
            )
        except ValueError:
            pass

    queued_ids = []
    skipped = 0
    for h in holders:
        dedupe = f"{req.dedupe_prefix or req.template_code}:{req.event_id}:{h['user_id']}"
        noti, is_dup = _enqueue_one(
            db=db,
            template_code=req.template_code,
            recipient_email=h["email"],
            recipient_user_id=h["user_id"],
            variables={"user_name": h["user_name"], **req.variables},
            event_reference_id=str(req.event_id),
            dedupe_key=dedupe,
            attachment_name=ics_name,
            attachment_content=ics_content,
        )
        if is_dup:
            skipped += 1
        else:
            background_tasks.add_task(deliver_notification, noti.id)
            queued_ids.append(noti.id)

    return {
        "event_id": req.event_id,
        "template_code": req.template_code,
        "total_recipients": len(holders),
        "queued_count": len(queued_ids),
        "duplicate_skipped": skipped,
        "notification_ids": queued_ids,
    }


@app.post("/api/v1/notifications/reminders/run-24h", dependencies=[Depends(require_internal_key)])
def trigger_24h_reminders():
    """Kích hoạt ngay tác vụ quét sự kiện sắp diễn ra trong 24 giờ tới để gửi email nhắc nhở kèm file .ics."""
    return run_24h_reminders_once()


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


@app.get("/api/v1/notifications/{notification_id}/calendar.ics")
def download_notification_ics(notification_id: int, db: Session = Depends(get_db)):
    """Tải tệp lịch .ics đính kèm của thông báo nhắc lịch 24h."""
    notification = db.get(Notification, notification_id)
    if not notification or not notification.attachment_content:
        raise HTTPException(status_code=404, detail="Thông báo này không có tệp lịch .ics đính kèm!")
    filename = notification.attachment_name or f"event-{notification.event_reference_id or notification.id}.ics"
    return Response(
        content=notification.attachment_content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/notifications/{notification_id}/preview", response_class=HTMLResponse)
def preview_notification(notification_id: int, db: Session = Depends(get_db)):
    # Hộp thư ảo chỉ mở ở SANDBOX, vì nội dung thư chứa thông tin cá nhân
    if MAIL_MODE != "SANDBOX":
        raise HTTPException(status_code=404, detail="Chỉ xem được ở chế độ SANDBOX!")
    notification = db.get(Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông báo!")
    return HTMLResponse(notification.rendered_content)
