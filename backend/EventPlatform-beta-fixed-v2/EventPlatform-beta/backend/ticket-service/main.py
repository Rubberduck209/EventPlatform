import sys
if sys.platform == "win32":
    import asyncio
    from asyncio.selector_events import BaseSelectorEventLoop
    _orig_read_from_self = BaseSelectorEventLoop._read_from_self
    def _read_from_self_patched(self):
        try:
            _orig_read_from_self(self)
        except (ConnectionResetError, OSError):
            pass
    BaseSelectorEventLoop._read_from_self = _read_from_self_patched

from datetime import timedelta
import html
import os
import secrets
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Header, Query, Response
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import TokenUser, ensure_event_permission, get_current_user, require_roles, user_or_internal
from database import engine, Base, get_db, SessionLocal
from models import CheckinLog, Ticket, TicketTransfer
from qr_utils import build_qr_text, build_qr_url, extract_token, qr_png, verify_qr_text
from utils import now_vn

load_dotenv()
Base.metadata.create_all(bind=engine)


def seed_initial_ticket_data():
    """Khởi tạo vé điện tử QR mẫu cho `ticket_db` nếu đang trống."""
    with SessionLocal() as db:
        try:
            if db.query(Ticket).count() == 0:
                now = now_vn()
                db.add_all([
                    Ticket(id=1, ticket_code="TK-2027-AN-VIP01", booking_id=101, ticket_index=1, event_id="1", ticket_type_id="1", seat_id="A01", owner_user_id="3", owner_name="Nguyễn Văn An", status="ISSUED", qr_version=1, issued_at=now - timedelta(days=2)),
                    Ticket(id=2, ticket_code="TK-2027-AN-FAN01", booking_id=101, ticket_index=2, event_id="1", ticket_type_id="3", seat_id=None, owner_user_id="3", owner_name="Nguyễn Văn An", status="CHECKED_IN", qr_version=1, issued_at=now - timedelta(days=2), checked_in_at=now - timedelta(hours=1), checked_in_by="7"),
                    Ticket(id=3, ticket_code="TK-2027-BICH-VIP02", booking_id=103, ticket_index=1, event_id="1", ticket_type_id="1", seat_id="B01", owner_user_id="4", owner_name="Trần Thị Bích", status="ISSUED", qr_version=2, issued_at=now - timedelta(days=1)),
                    Ticket(id=4, ticket_code="TK-2027-AN-CANCEL", booking_id=104, ticket_index=1, event_id="1", ticket_type_id="2", seat_id="C02", owner_user_id="3", owner_name="Nguyễn Văn An", status="CANCELLED", qr_version=1, issued_at=now - timedelta(days=3)),
                    Ticket(id=5, ticket_code="TK-2027-NAM-STU01", booking_id=105, ticket_index=1, event_id="2", ticket_type_id="6", seat_id="A01", owner_user_id="5", owner_name="Lê Hoàng Nam", status="ISSUED", qr_version=1, issued_at=now - timedelta(hours=12)),
                ])
                db.flush()
                db.add(TicketTransfer(ticket_id=3, from_user_id="5", to_user_id="4", to_owner_name="Trần Thị Bích", transferred_at=now - timedelta(hours=4)))
                db.add_all([
                    CheckinLog(ticket_id=2, ticket_code="TK-2027-AN-FAN01", event_id="1", staff_id="7", result="SUCCESS", scanned_at=now - timedelta(hours=1)),
                    CheckinLog(ticket_id=2, ticket_code="TK-2027-AN-FAN01", event_id="1", staff_id="8", result="ALREADY_CHECKED_IN", scanned_at=now - timedelta(minutes=50)),
                    CheckinLog(ticket_id=4, ticket_code="TK-2027-AN-CANCEL", event_id="1", staff_id="7", result="CANCELLED", scanned_at=now - timedelta(minutes=30)),
                ])
                db.commit()
        except Exception:
            db.rollback()


seed_initial_ticket_data()

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
IDENTITY_SERVICE_URL = os.getenv("IDENTITY_SERVICE_URL", "http://localhost:8001").rstrip("/")
EVENT_SERVICE_URL = os.getenv("EVENT_SERVICE_URL", "http://localhost:8002").rstrip("/")
NOTIFICATION_SERVICE_URL = os.getenv("NOTIFICATION_SERVICE_URL", "http://localhost:8006").rstrip("/")

app = FastAPI(title="Ticket Service")

# Chỉ cho phép các origin của Frontend được liệt kê (CORS_ORIGINS, cách nhau bằng dấu phẩy).
# Frontend xác thực bằng header Authorization (không dùng cookie) nên không bật allow_credentials.
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "x-internal-key"],
)


def require_internal_key(x_internal_key: str = Header(default="")):
    if not INTERNAL_API_KEY or not secrets.compare_digest(
        x_internal_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai khóa nội bộ!")


class IssueItem(BaseModel):
    ticket_type_id: str
    seat_id: Optional[str] = None  # để trống nếu là vé đứng
    quantity: int = Field(default=1, ge=1)


class IssueRequest(BaseModel):
    booking_id: int
    event_id: str
    owner_user_id: str
    owner_name: str = Field(min_length=1, max_length=100)
    items: list[IssueItem] = Field(min_length=1)


def new_ticket_code() -> str:
    return "TK-" + secrets.token_hex(8).upper()


def _qr_token(t: Ticket) -> str:
    return build_qr_text(t.ticket_code, t.event_id, t.seat_id, t.owner_name, t.qr_version)


def ticket_to_dict(t: Ticket) -> dict:
    return {
        "ticket_code": t.ticket_code,
        "booking_id": t.booking_id,
        "event_id": t.event_id,
        "ticket_type_id": t.ticket_type_id,
        "seat_id": t.seat_id,
        "owner_user_id": t.owner_user_id,
        "owner_name": t.owner_name,
        "status": t.status,
        "qr_version": t.qr_version,
        "issued_at": t.issued_at,
        "checked_in_at": t.checked_in_at,
        "checked_in_by": t.checked_in_by,
        "qr_text": _qr_token(t),
        # Nội dung thật sự nằm trong ảnh QR: link mở trang thông tin vé khi quét bằng camera
        "qr_url": build_qr_url(_qr_token(t)),
    }


def tickets_of_booking(db: Session, booking_id: int):
    return (
        db.query(Ticket)
        .filter(Ticket.booking_id == booking_id)
        .order_by(Ticket.ticket_index)
        .all()
    )


def lookup_user_email(db: Session, user_id: str) -> Optional[str]:
    """Lấy email khách hàng từ Identity Service qua REST nội bộ (Database-per-Service)."""
    try:
        import requests
        resp = requests.get(
            f"{IDENTITY_SERVICE_URL}/internal/users/{user_id}",
            headers={"x-internal-key": INTERNAL_API_KEY},
            timeout=3,
        )
        if resp.status_code == 200:
            email = (resp.json() or {}).get("email")
            if email:
                return str(email)
    except Exception:
        pass
    return None


def lookup_event_title(db: Session, event_id: str) -> str:
    """Lấy tên sự kiện qua REST từ Event Service (endpoint công khai /api/v1/events/{id})."""
    try:
        import requests
        resp = requests.get(
            f"{EVENT_SERVICE_URL}/api/v1/events/{event_id}",
            timeout=3,
        )
        if resp.status_code == 200:
            title = (resp.json() or {}).get("title")
            if title:
                return str(title)
    except Exception:
        pass
    return f"Sự kiện #{event_id}"


def send_ticket_issued_notification(db: Session, req: IssueRequest, tickets: list[Ticket]):
    email = lookup_user_email(db, req.owner_user_id)
    if not email:
        return
    try:
        import requests
        requests.post(
            f"{NOTIFICATION_SERVICE_URL}/api/v1/notifications/send",
            headers={"x-internal-key": INTERNAL_API_KEY},
            json={
                "template_code": "TICKET_ISSUED",
                "recipient_email": email,
                "recipient_user_id": str(req.owner_user_id),
                "event_reference_id": str(req.booking_id),
                "dedupe_key": f"TICKET_ISSUED:{req.booking_id}",
                "variables": {
                    "user_name": req.owner_name,
                    "event_title": lookup_event_title(db, req.event_id),
                    "tickets": [
                        {
                            "ticket_code": t.ticket_code,
                            "ticket_type_id": t.ticket_type_id,
                            "seat_id": t.seat_id,
                        }
                        for t in tickets
                    ],
                },
            },
            timeout=3,
        )
    except Exception as e:
        print(f"[Ticket->Notification] Không gửi được TICKET_ISSUED cho đơn #{req.booking_id}: {e}")


@app.get("/health")
def health():
    return {"status": "ok", "service": "ticket-service"}


@app.post(
    "/tickets/issue", status_code=201, dependencies=[Depends(require_internal_key)]
)
def issue_tickets(req: IssueRequest, response: Response, db: Session = Depends(get_db)):
    # Gọi lặp lại trả về đúng các vé đã phát hành, không tạo thêm
    existing = tickets_of_booking(db, req.booking_id)
    if existing:
        response.status_code = 200
        return {
            "status": "success",
            "already_issued": True,
            "tickets": [ticket_to_dict(t) for t in existing],
        }

    # Sắp xếp cố định để ticket_index không đổi giữa các lần gọi
    slots = []
    for item in sorted(
        req.items, key=lambda i: (i.seat_id is None, i.seat_id or "", i.ticket_type_id)
    ):
        if item.seat_id and item.quantity != 1:
            raise HTTPException(
                status_code=422, detail="Mỗi ghế ngồi chỉ có số lượng 1!"
            )
        slots.extend([item] * item.quantity)

    try:
        tickets = []
        for index, item in enumerate(slots, start=1):
            ticket = Ticket(
                ticket_code=new_ticket_code(),
                booking_id=req.booking_id,
                ticket_index=index,
                event_id=req.event_id,
                ticket_type_id=item.ticket_type_id,
                seat_id=item.seat_id,
                owner_user_id=req.owner_user_id,
                owner_name=req.owner_name,
                status="ISSUED",
                qr_version=1,
                issued_at=now_vn(),
            )
            db.add(ticket)
            tickets.append(ticket)
        db.commit()
    except IntegrityError:
        # Hai request cùng phát hành một đơn: UNIQUE(booking_id, ticket_index) chỉ cho một bên thành công
        db.rollback()
        existing = tickets_of_booking(db, req.booking_id)
        if existing:
            response.status_code = 200
            return {
                "status": "success",
                "already_issued": True,
                "tickets": [ticket_to_dict(t) for t in existing],
            }
        raise HTTPException(
            status_code=409, detail="Không phát hành được vé, vui lòng thử lại!"
        )

    for t in tickets:
        db.refresh(t)
    send_ticket_issued_notification(db, req, tickets)
    return {
        "status": "success",
        "already_issued": False,
        "tickets": [ticket_to_dict(t) for t in tickets],
    }


def _iso(value):
    return value.isoformat() if value else None


_EVENT_INFO_CACHE: dict = {}  # event_id -> (hết hạn, thông tin), tránh gọi Event Service mỗi lượt quét


def lookup_event_info(event_id: str) -> dict:
    """Lấy tên sự kiện, địa điểm, giờ bắt đầu và tên các hạng vé từ Event Service (endpoint công khai)."""
    import time
    cached = _EVENT_INFO_CACHE.get(event_id)
    if cached and cached[0] > time.time():
        return cached[1]
    info = {"title": f"Sự kiện #{event_id}", "venue": None, "start_time": None, "ticket_types": {}}
    try:
        import requests
        resp = requests.get(f"{EVENT_SERVICE_URL}/api/v1/events/{event_id}", timeout=3)
        if resp.status_code == 200:
            data = resp.json() or {}
            info["title"] = data.get("title") or info["title"]
            venue = " - ".join(x for x in (data.get("venue_name"), data.get("venue_address")) if x)
            info["venue"] = venue or None
            info["start_time"] = data.get("start_time")
            info["ticket_types"] = {str(tt.get("id")): tt.get("name") for tt in data.get("ticket_types", [])}
            _EVENT_INFO_CACHE[event_id] = (time.time() + 60, info)  # chỉ cache khi lấy thành công
    except Exception:
        pass
    return info


def ticket_public_info(t: Ticket, event_info: Optional[dict] = None) -> dict:
    """Thông tin vé dạng dễ đọc để hiển thị khi quét QR (không chứa chuỗi ký số)."""
    ev = event_info or lookup_event_info(t.event_id)
    return {
        "ticket_code": t.ticket_code,
        "status": t.status,
        "owner_name": t.owner_name,
        "seat_id": t.seat_id,
        "ticket_type_id": t.ticket_type_id,
        "ticket_type_name": ev["ticket_types"].get(str(t.ticket_type_id)) or f"Hạng vé #{t.ticket_type_id}",
        "event_id": t.event_id,
        "event_title": ev["title"],
        "venue": ev["venue"],
        "event_start_time": ev["start_time"],
        "qr_version": t.qr_version,
        "issued_at": _iso(t.issued_at),
        "checked_in_at": _iso(t.checked_in_at),
        "checked_in_by": t.checked_in_by,
    }


def ensure_can_view_event_tickets(user: TokenUser, event_id: str) -> None:
    """Nhân viên cần quyền VIEW_ATTENDEES hoặc CHECKIN tại sự kiện; ORGANIZER/ADMIN luôn được."""
    try:
        ensure_event_permission(user, event_id, "VIEW_ATTENDEES")
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
        ensure_event_permission(user, event_id, "CHECKIN")


def ensure_can_view_ticket(user: Optional[TokenUser], ticket: Ticket) -> None:
    """user=None là service nội bộ. Chủ vé xem được vé của mình, người khác phải là nhân sự có quyền."""
    if user is None or user.id == ticket.owner_user_id or user.role == "ADMIN":
        return
    if user.role == "CUSTOMER":
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem vé này!")
    ensure_can_view_ticket_staff(user, ticket)


def ensure_can_view_ticket_staff(user: TokenUser, ticket: Ticket) -> None:
    ensure_event_permission(user, ticket.event_id, "CHECKIN")


def evaluate_qr(db: Session, qr_text: str):
    """Chỉ đọc, không đổi trạng thái vé. Trả về (kết quả, thông báo, vé)."""
    data = verify_qr_text(qr_text)
    code = data.get("c") if data else None
    version = data.get("v") if data else None
    if not isinstance(code, str) or not isinstance(version, int):
        return "INVALID_SIGNATURE", "QR không hợp lệ hoặc đã bị chỉnh sửa!", None
    ticket = db.query(Ticket).filter(Ticket.ticket_code == code).first()
    if not ticket:
        return "NOT_FOUND", "Không tìm thấy vé này trong hệ thống!", None
    if ticket.qr_version != version:
        return "OLD_QR", "QR này đã hết hiệu lực (vé đã được chuyển nhượng, cấp QR mới).", ticket
    if ticket.status == "CANCELLED":
        return "CANCELLED", "Vé này đã bị hủy.", ticket
    if ticket.status == "CHECKED_IN":
        return "ALREADY_CHECKED_IN", "Vé này đã được check-in.", ticket
    if ticket.status == "ISSUED":
        return "VALID", "Vé hợp lệ, chưa check-in.", ticket
    return "NOT_VALID", f"Vé không hợp lệ (trạng thái: {ticket.status}).", ticket


class VerifyRequest(BaseModel):
    qr_text: str = Field(min_length=1, max_length=2000)


@app.post("/tickets/verify")
def verify_ticket(req: VerifyRequest, db: Session = Depends(get_db)):
    """Xem thông tin vé từ nội dung QR (chuỗi ký số hoặc link quét) mà KHÔNG check-in."""
    result, message, ticket = evaluate_qr(db, req.qr_text)
    return {
        "result": result,
        "valid": result == "VALID",
        "message": message,
        "ticket": ticket_public_info(ticket) if ticket else None,
    }


_SCAN_STYLE = {
    "VALID": ("#16a34a", "#f0fdf4", "✓ VÉ HỢP LỆ"),
    "ALREADY_CHECKED_IN": ("#d97706", "#fffbeb", "⚠ VÉ ĐÃ CHECK-IN"),
    "CANCELLED": ("#dc2626", "#fef2f2", "✕ VÉ ĐÃ BỊ HỦY"),
    "OLD_QR": ("#dc2626", "#fef2f2", "✕ QR ĐÃ HẾT HIỆU LỰC"),
    "NOT_FOUND": ("#dc2626", "#fef2f2", "✕ KHÔNG TÌM THẤY VÉ"),
    "INVALID_SIGNATURE": ("#dc2626", "#fef2f2", "✕ QR KHÔNG HỢP LỆ"),
    "NOT_VALID": ("#dc2626", "#fef2f2", "✕ VÉ KHÔNG HỢP LỆ"),
}


def _fmt_time(value) -> str:
    if not value:
        return "-"
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(value).replace("Z", "")).strftime("%H:%M %d/%m/%Y")
    except ValueError:
        return str(value)


@app.get("/tickets/scan", response_class=HTMLResponse)
def scan_page(t: str = Query(default="", max_length=2000), db: Session = Depends(get_db)):
    """Trang đích của link trong mã QR: điện thoại quét xong sẽ mở trang này để xem thông tin vé."""
    result, message, ticket = evaluate_qr(db, t)
    color, bg, title = _SCAN_STYLE.get(result, _SCAN_STYLE["NOT_VALID"])
    esc = html.escape
    rows = ""
    if ticket:
        info = ticket_public_info(ticket)
        pairs = [
            ("Sự kiện", info["event_title"]),
            ("Thời gian", _fmt_time(info["event_start_time"])),
            ("Địa điểm", info["venue"] or "-"),
            ("Hạng vé", info["ticket_type_name"]),
            ("Vị trí", f"Ghế {info['seat_id']}" if info["seat_id"] else "Vé đứng"),
            ("Chủ vé", info["owner_name"]),
            ("Mã vé", info["ticket_code"]),
            ("Phát hành", _fmt_time(info["issued_at"])),
        ]
        if info["checked_in_at"]:
            pairs.append(("Vào cổng lúc", _fmt_time(info["checked_in_at"])))
        rows = "".join(
            f"<div class='row'><span>{esc(k)}</span><strong>{esc(str(v))}</strong></div>" for k, v in pairs
        )
    page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Thông tin vé</title>
<style>
body{{margin:0;background:#f1f5f9;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#0f172a}}
.card{{max-width:440px;margin:0 auto;min-height:100vh;background:#fff}}
.banner{{background:{bg};color:{color};border-bottom:4px solid {color};padding:1.4rem 1rem;text-align:center}}
.banner h1{{margin:0;font-size:1.35rem}} .banner p{{margin:.4rem 0 0;font-size:.9rem}}
.row{{display:flex;justify-content:space-between;gap:1rem;padding:.8rem 1rem;border-bottom:1px solid #e2e8f0;font-size:.95rem}}
.row span{{color:#64748b;flex-shrink:0}} .row strong{{text-align:right;word-break:break-word}}
.note{{padding:1rem;font-size:.78rem;color:#64748b;text-align:center}}
</style></head><body><div class="card">
<div class="banner"><h1>{esc(title)}</h1><p>{esc(message)}</p></div>
{rows}
<div class="note">Trang này chỉ để xem thông tin. Việc check-in được thực hiện bởi nhân viên soát vé tại cổng.</div>
</div></body></html>"""
    return HTMLResponse(content=page)


@app.get("/tickets/{ticket_code}")
def get_ticket(
    ticket_code: str,
    db: Session = Depends(get_db),
    user: Optional[TokenUser] = Depends(user_or_internal),
):
    ticket = db.query(Ticket).filter(Ticket.ticket_code == ticket_code).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Không tìm thấy vé!")
    ensure_can_view_ticket(user, ticket)
    return ticket_to_dict(ticket)


@app.get("/tickets/{ticket_code}/qr")
def get_ticket_qr(ticket_code: str, db: Session = Depends(get_db)):
    ticket = db.query(Ticket).filter(Ticket.ticket_code == ticket_code).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Không tìm thấy vé!")
    # Ảnh QR chứa link trang vé (không phải chuỗi base64) để quét xong là hiện thông tin vé
    text = build_qr_url(_qr_token(ticket))
    try:
        return Response(content=qr_png(text), media_type="image/png")
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class CheckinRequest(BaseModel):
    qr_text: str = Field(min_length=1, max_length=2000)
    event_id: str  # sự kiện nhân viên đang soát vé
    staff_id: Optional[str] = None  # bị bỏ qua: người soát vé luôn lấy từ JWT


def log_scan(
    db: Session,
    result: str,
    staff_id: str,
    event_id=None,
    ticket=None,
    ticket_code=None,
):
    """Ghi nhật ký một lượt quét rồi commit, kể cả thay đổi đang chờ trong session."""
    db.add(
        CheckinLog(
            ticket_id=ticket.id if ticket else None,
            ticket_code=ticket.ticket_code if ticket else ticket_code,
            event_id=ticket.event_id if ticket else event_id,
            staff_id=staff_id,
            result=result,
            scanned_at=now_vn(),
        )
    )
    db.commit()


def scan_error(
    db: Session,
    status_code: int,
    result: str,
    message: str,
    staff_id: str,
    event_id=None,
    ticket=None,
    ticket_code=None,
    **extra,
):
    """Ghi nhật ký lượt quét thất bại rồi raise HTTPException (kèm thông tin vé để nhân viên thấy ngay)."""
    log_scan(
        db, result, staff_id, event_id=event_id, ticket=ticket, ticket_code=ticket_code
    )
    info_ticket = ticket
    if info_ticket is None and ticket_code:
        info_ticket = db.query(Ticket).filter(Ticket.ticket_code == ticket_code).first()
    if info_ticket is not None:
        extra.setdefault("ticket", ticket_public_info(info_ticket))
    raise HTTPException(
        status_code=status_code, detail={"result": result, "message": message, **extra}
    )


@app.post("/tickets/check-in")
def check_in(
    req: CheckinRequest,
    db: Session = Depends(get_db),
    user: TokenUser = Depends(require_roles("STAFF", "ORGANIZER", "ADMIN")),
):
    # Nhân viên chỉ được soát vé ở sự kiện được phân công và có quyền CHECKIN
    ensure_event_permission(user, req.event_id, "CHECKIN")
    staff_id = user.id
    # Kiểm tra chữ ký trước, QR giả bị chặn mà không cần truy vấn database
    data = verify_qr_text(req.qr_text)
    code = data.get("c") if data else None
    qr_event = data.get("e") if data else None
    version = data.get("v") if data else None
    if (
        not isinstance(code, str)
        or not isinstance(qr_event, str)
        or not isinstance(version, int)
    ):
        scan_error(
            db,
            400,
            "INVALID_SIGNATURE",
            "QR không hợp lệ hoặc đã bị chỉnh sửa!",
            staff_id,
            event_id=req.event_id,
        )

    if qr_event != req.event_id:
        scan_error(
            db,
            403,
            "WRONG_EVENT",
            "Vé thuộc sự kiện khác!",
            staff_id,
            event_id=qr_event,
            ticket_code=code,
        )

    # UPDATE có điều kiện là nơi phân xử: chỉ một request đổi được vé từ ISSUED sang CHECKED_IN
    now = now_vn()
    claimed = (
        db.query(Ticket)
        .filter(
            Ticket.ticket_code == code,
            Ticket.event_id == qr_event,
            Ticket.qr_version == version,
            Ticket.status == "ISSUED",
        )
        .update(
            {
                "status": "CHECKED_IN",
                "checked_in_at": now,
                "checked_in_by": staff_id,
            },
            synchronize_session=False,
        )
    )

    if claimed == 1:
        ticket = db.query(Ticket).filter(Ticket.ticket_code == code).first()
        seat_id, owner_name, ticket_type_id = (
            ticket.seat_id,
            ticket.owner_name,
            ticket.ticket_type_id,
        )
        # log_scan commit cả việc đổi trạng thái lẫn nhật ký (nhả khóa dòng trước khi gọi Event Service)
        log_scan(db, "SUCCESS", staff_id, ticket=ticket)
        info = ticket_public_info(ticket)
        return {
            "result": "SUCCESS",
            "message": "Check-in thành công!",
            "ticket_code": code,
            "ticket_type_id": ticket_type_id,
            "seat_id": seat_id,
            "owner_name": owner_name,
            "checked_in_at": now,
            "ticket": info,
        }

    # Không đổi được dòng nào: đọc lại vé để biết lý do
    db.rollback()
    ticket = db.query(Ticket).filter(Ticket.ticket_code == code).first()
    if not ticket:
        scan_error(
            db,
            404,
            "NOT_FOUND",
            "Không tìm thấy vé này trong hệ thống!",
            staff_id,
            event_id=qr_event,
            ticket_code=code,
        )
    if ticket.qr_version != version or ticket.event_id != qr_event:
        scan_error(
            db,
            410,
            "OLD_QR",
            "QR này đã hết hiệu lực (vé đã được cấp QR mới)!",
            staff_id,
            ticket=ticket,
        )
    if ticket.status == "CANCELLED":
        scan_error(
            db, 410, "CANCELLED", "Vé này đã bị hủy!", staff_id, ticket=ticket
        )
    if ticket.status == "CHECKED_IN":
        scan_error(
            db,
            409,
            "ALREADY_CHECKED_IN",
            "Vé này đã check-in rồi!",
            staff_id,
            ticket=ticket,
            checked_in_at=(
                ticket.checked_in_at.isoformat() if ticket.checked_in_at else None
            ),
            checked_in_by=ticket.checked_in_by,
        )
    scan_error(
        db,
        409,
        "NOT_VALID",
        f"Vé không thể check-in (trạng thái: {ticket.status})!",
        staff_id,
        ticket=ticket,
    )


class TransferRequest(BaseModel):
    from_user_id: Optional[str] = None  # bị bỏ qua: người chuyển luôn lấy từ JWT
    to_user_id: str
    to_owner_name: str = Field(min_length=1, max_length=100)


@app.post("/tickets/{ticket_code}/cancel", dependencies=[Depends(require_internal_key)])
def cancel_ticket(ticket_code: str, db: Session = Depends(get_db)):
    # Cùng điều kiện status="ISSUED" với check-in nên hai việc này không thể cùng thắng
    claimed = (
        db.query(Ticket)
        .filter(
            Ticket.ticket_code == ticket_code,
            Ticket.status == "ISSUED",
        )
        .update({"status": "CANCELLED"}, synchronize_session=False)
    )
    db.commit()

    if claimed == 1:
        return {
            "status": "success",
            "message": "Đã hủy vé.",
            "already_cancelled": False,
        }

    ticket = db.query(Ticket).filter(Ticket.ticket_code == ticket_code).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Không tìm thấy vé!")
    if ticket.status == "CANCELLED":
        # Gọi lặp lại vẫn thành công (idempotent)
        return {
            "status": "success",
            "message": "Vé đã được hủy trước đó.",
            "already_cancelled": True,
        }
    raise HTTPException(status_code=409, detail="Vé đã check-in nên không thể hủy!")


@app.post("/tickets/{ticket_code}/transfer")
def transfer_ticket(
    ticket_code: str,
    req: TransferRequest,
    db: Session = Depends(get_db),
    user: TokenUser = Depends(get_current_user),
):
    from_user_id = user.id
    if from_user_id == req.to_user_id:
        raise HTTPException(
            status_code=422, detail="Không thể chuyển vé cho chính mình!"
        )

    # Tăng qr_version để QR cũ không còn khớp, hết hiệu lực
    claimed = (
        db.query(Ticket)
        .filter(
            Ticket.ticket_code == ticket_code,
            Ticket.status == "ISSUED",
            Ticket.owner_user_id == from_user_id,
        )
        .update(
            {
                "owner_user_id": req.to_user_id,
                "owner_name": req.to_owner_name,
                "qr_version": Ticket.qr_version + 1,
            },
            synchronize_session=False,
        )
    )

    if claimed == 1:
        ticket = db.query(Ticket).filter(Ticket.ticket_code == ticket_code).first()
        db.add(
            TicketTransfer(
                ticket_id=ticket.id,
                from_user_id=from_user_id,
                to_user_id=req.to_user_id,
                to_owner_name=req.to_owner_name,
                transferred_at=now_vn(),
            )
        )
        db.commit()
        db.refresh(ticket)
        return {
            "status": "success",
            "message": "Đã chuyển vé, QR cũ không còn dùng được.",
            "ticket": ticket_to_dict(ticket),
        }

    db.rollback()
    ticket = db.query(Ticket).filter(Ticket.ticket_code == ticket_code).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Không tìm thấy vé!")
    if ticket.owner_user_id != from_user_id:
        raise HTTPException(status_code=403, detail="Bạn không phải chủ của vé này!")
    raise HTTPException(
        status_code=409, detail=f"Vé không thể chuyển (trạng thái: {ticket.status})!"
    )


@app.get("/users/{user_id}/tickets")
def list_user_tickets(
    user_id: str,
    db: Session = Depends(get_db),
    user: Optional[TokenUser] = Depends(user_or_internal),
):
    if user is not None and user.id != user_id and user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Bạn chỉ được xem vé của chính mình!")
    tickets = (
        db.query(Ticket)
        .filter(Ticket.owner_user_id == user_id)
        .order_by(Ticket.id.desc())
        .all()
    )
    return [ticket_to_dict(t) for t in tickets]


@app.get("/bookings/{booking_id}/tickets")
def list_booking_tickets(
    booking_id: int,
    db: Session = Depends(get_db),
    user: Optional[TokenUser] = Depends(user_or_internal),
):
    tickets = tickets_of_booking(db, booking_id)
    for t in tickets:
        ensure_can_view_ticket(user, t)
    return [ticket_to_dict(t) for t in tickets]


@app.get("/events/{event_id}/tickets")
def list_event_tickets(
    event_id: str,
    db: Session = Depends(get_db),
    user: Optional[TokenUser] = Depends(user_or_internal),
):
    if user is not None:
        ensure_can_view_event_tickets(user, event_id)
    tickets = (
        db.query(Ticket)
        .filter(Ticket.event_id == event_id)
        .order_by(Ticket.id.desc())
        .all()
    )
    return [ticket_to_dict(t) for t in tickets]

