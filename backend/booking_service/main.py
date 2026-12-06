from dotenv import load_dotenv
load_dotenv()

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

import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from database import engine, Base, get_db, SessionLocal
from models import Booking, BookingItem, SeatReservation, TicketInventory
from utils import now_vn
from enum import Enum

Base.metadata.create_all(bind=engine)

HOLD_MINUTES = 10
AUTO_RELEASE_SECONDS = 30
# Giới hạn số vé tối đa mỗi đơn theo loại vé (đề bài: vé Student tối đa 4 vé/đơn)
MAX_PER_ORDER = {"STUDENT": 4}

IDENTITY_SERVICE_URL = os.getenv("IDENTITY_SERVICE_URL", "http://localhost:8001").rstrip("/")
EVENT_SERVICE_URL = os.getenv("EVENT_SERVICE_URL", "http://localhost:8002").rstrip("/")
TICKET_SERVICE_URL = os.getenv("TICKET_SERVICE_URL", "http://localhost:8005").rstrip("/")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
NOTIFICATION_SERVICE_URL = os.getenv("NOTIFICATION_SERVICE_URL", "http://localhost:8006").rstrip("/")


def require_internal_key(x_internal_key: str = Header(default="")):
    if not INTERNAL_API_KEY or not secrets.compare_digest(
        x_internal_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai khóa nội bộ!")


def lookup_user_contact(db: Session, user_id: str) -> tuple[Optional[str], str]:
    """Lấy email và tên khách hàng từ Identity Service qua REST nội bộ (Database-per-Service)."""
    try:
        import requests
        resp = requests.get(
            f"{IDENTITY_SERVICE_URL}/internal/users/{user_id}",
            headers={"x-internal-key": INTERNAL_API_KEY},
            timeout=3,
        )
        if resp.status_code == 200:
            data = resp.json() or {}
            email = data.get("email")
            full_name = str(data.get("full_name") or "").strip() or f"Khách hàng #{user_id}"
            return (email, full_name)
    except Exception:
        pass
    return (None, f"Khách hàng #{user_id}")


def lookup_owner_name(db: Session, user_id: str) -> str:
    _, full_name = lookup_user_contact(db, user_id)
    return full_name


def issue_tickets_for_booking(db: Session, booking_id: int, owner_name: Optional[str] = None):
    """Gọi sang Ticket Service (Port 8005) để phát hành vé điện tử QR sau khi đơn CONFIRMED."""
    try:
        import requests
        booking = db.query(Booking).filter(Booking.id == booking_id).first()
        if not booking or not booking.items:
            return None
        resolved_name = (owner_name or "").strip() or lookup_owner_name(db, str(booking.user_id))
        payload = {
            "booking_id": booking.id,
            "event_id": str(booking.event_id),
            "owner_user_id": str(booking.user_id),
            "owner_name": resolved_name[:100],
            "items": [
                {
                    "ticket_type_id": str(item.ticket_type_id),
                    "seat_id": item.seat_id,
                    "quantity": int(item.quantity),
                }
                for item in booking.items
            ],
        }
        resp = requests.post(
            f"{TICKET_SERVICE_URL}/tickets/issue",
            headers={"x-internal-key": INTERNAL_API_KEY},
            json=payload,
            timeout=5,
        )
        if resp.status_code in (200, 201):
            return resp.json().get("tickets", [])
    except Exception as e:
        print(f"[Booking->Ticket] Không thể phát hành vé cho đơn #{booking_id}: {e}")
    return None


def cancel_tickets_for_booking(booking_id: int):
    """Khi đơn đã thanh toán bị hoàn tiền/hủy -> gọi Ticket Service hủy toàn bộ vé QR của đơn."""
    try:
        import requests
        resp = requests.get(
            f"{TICKET_SERVICE_URL}/bookings/{booking_id}/tickets",
            headers={"x-internal-key": INTERNAL_API_KEY},
            timeout=5,
        )
        if resp.status_code == 200:
            for t in resp.json() or []:
                code = t.get("ticket_code")
                if code and t.get("status") == "ISSUED":
                    requests.post(
                        f"{TICKET_SERVICE_URL}/tickets/{code}/cancel",
                        headers={"x-internal-key": INTERNAL_API_KEY},
                        timeout=5,
                    )
    except Exception as e:
        print(f"[Booking->Ticket] Không thể hủy vé của đơn #{booking_id}: {e}")

def ensure_standing_inventory_seeded(db: Session, event_id: str, ticket_type_id: str) -> None:
    """Nếu ticket_inventory chưa có dòng của loại vé đứng này, tự đồng bộ total_quantity từ Event Service."""
    exists = (
        db.query(TicketInventory.id)
        .filter(
            TicketInventory.event_id == event_id,
            TicketInventory.ticket_type_id == ticket_type_id,
        )
        .first()
    )
    if exists:
        return
    try:
        import requests
        resp = requests.get(
            f"{EVENT_SERVICE_URL}/api/v1/events/{event_id}/ticket-types",
            timeout=3,
        )
        if resp.status_code == 200:
            for tt in resp.json() or []:
                if str(tt.get("id")) == str(ticket_type_id):
                    total_qty = int(tt.get("total_quantity") or 0)
                    if total_qty > 0:
                        db.add(
                            TicketInventory(
                                event_id=str(event_id),
                                ticket_type_id=str(ticket_type_id),
                                total_quantity=total_qty,
                                held_quantity=0,
                                sold_quantity=0,
                            )
                        )
                        db.flush()
                    break
    except Exception:
        pass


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


def send_notification(
    template_code: str,
    recipient_email: Optional[str],
    recipient_user_id: str,
    event_reference_id: str,
    dedupe_key: str,
    variables: dict,
):
    if not recipient_email:
        return
    try:
        import requests
        requests.post(
            f"{NOTIFICATION_SERVICE_URL}/api/v1/notifications/send",
            headers={"x-internal-key": INTERNAL_API_KEY},
            json={
                "template_code": template_code,
                "recipient_email": recipient_email,
                "recipient_user_id": str(recipient_user_id),
                "event_reference_id": str(event_reference_id),
                "dedupe_key": dedupe_key,
                "variables": variables,
            },
            timeout=3,
        )
    except Exception as e:
        print(f"[Booking->Notification] Không gửi được {template_code}: {e}")


# ---------- Schemas (dữ liệu client gửi lên) ----------
class HoldItem(BaseModel):
    ticket_type_id: str
    seat_id: Optional[str] = None      # có seat_id = ghế ngồi; để trống = vé đứng
    quantity: int = Field(default=1, ge=1)
    unit_price: Decimal = Field(ge=0)  # tạm thời client gửi, sau này lấy từ Event Service


class HoldRequest(BaseModel):
    event_id: str
    user_id: str                       # tạm thời client gửi, sau này lấy từ JWT
    items: list[HoldItem] = Field(min_length=1)


class SoldOut(Exception):
    """Hết vé đứng."""


# ---------- Hàm dùng chung ----------
def validate_hold_request(req: HoldRequest):
    seats = [i.seat_id for i in req.items if i.seat_id]
    if len(seats) != len(set(seats)):
        raise HTTPException(status_code=422, detail="Danh sách ghế bị trùng nhau!")

    per_type: dict[str, int] = {}
    for item in req.items:
        if item.seat_id and item.quantity != 1:
            raise HTTPException(status_code=422, detail="Mỗi ghế ngồi chỉ đặt số lượng 1!")
        per_type[item.ticket_type_id] = per_type.get(item.ticket_type_id, 0) + item.quantity

    for ticket_type, limit in MAX_PER_ORDER.items():
        if per_type.get(ticket_type, 0) > limit:
            raise HTTPException(
                status_code=422,
                detail=f"Loại vé {ticket_type} chỉ được mua tối đa {limit} vé mỗi đơn!",
            )


def release_booking_resources(db: Session, booking_id: int):
    """Trả ghế và vé đứng của một đơn về kho (dùng khi đơn hết hạn hoặc bị hủy)."""
    event_id = db.query(Booking.event_id).filter(Booking.id == booking_id).scalar()

    # Ghế ngồi: HELD -> RELEASED (cột active_seat_key tự thành NULL, ghế đặt lại được)
    db.query(SeatReservation).filter(
        SeatReservation.booking_id == booking_id,
        SeatReservation.status == "HELD",
    ).update({"status": "RELEASED"}, synchronize_session=False)

    # Vé đứng: trừ số đang giữ
    standing_items = db.query(BookingItem).filter(
        BookingItem.booking_id == booking_id,
        BookingItem.seat_id.is_(None),
    ).all()
    for item in standing_items:
        db.query(TicketInventory).filter(
            TicketInventory.event_id == event_id,
            TicketInventory.ticket_type_id == item.ticket_type_id,
            TicketInventory.held_quantity >= item.quantity,
        ).update(
            {"held_quantity": TicketInventory.held_quantity - item.quantity},
            synchronize_session=False,
        )


def expire_pending_bookings(db: Session, event_id: Optional[str] = None) -> int:
    """Hủy mọi đơn PENDING_PAYMENT đã quá hạn và trả ghế/vé về kho. Trả về số đơn đã hủy."""
    query = db.query(Booking.id).filter(
        Booking.status == "PENDING_PAYMENT",
        Booking.expires_at <= now_vn(),
    )
    if event_id:
        query = query.filter(Booking.event_id == event_id)

    count = 0
    for (booking_id,) in query.all():
        # "Giành quyền" xử lý đơn: chỉ 1 nơi thành công, tránh trả kho 2 lần
        claimed = db.query(Booking).filter(
            Booking.id == booking_id,
            Booking.status == "PENDING_PAYMENT",
        ).update({"status": "EXPIRED"}, synchronize_session=False)
        if claimed == 1:
            release_booking_resources(db, booking_id)
            count += 1
        db.commit()
    return count


def _release_job() -> int:
    db = SessionLocal()
    try:
        return expire_pending_bookings(db)
    finally:
        db.close()


async def auto_release_loop():
    """Chạy nền: cứ mỗi 30 giây quét và hủy đơn hết hạn."""
    while True:
        await asyncio.sleep(AUTO_RELEASE_SECONDS)
        try:
            released = await asyncio.to_thread(_release_job)
            if released:
                print(f"[auto-release] Đã hủy {released} đơn hết hạn")
        except Exception as e:
            print("[auto-release] Lỗi:", e)


def seed_initial_booking_data(db: Session):
    """Khởi tạo dữ liệu tồn kho và đơn hàng mẫu cho `booking_db` nếu đang trống."""
    if db.query(TicketInventory).count() == 0:
        db.add_all([
            TicketInventory(event_id="1", ticket_type_id="1", total_quantity=16, held_quantity=0, sold_quantity=2),
            TicketInventory(event_id="1", ticket_type_id="2", total_quantity=14, held_quantity=1, sold_quantity=0),
            TicketInventory(event_id="1", ticket_type_id="3", total_quantity=300, held_quantity=0, sold_quantity=1),
            TicketInventory(event_id="1", ticket_type_id="4", total_quantity=200, held_quantity=0, sold_quantity=0),
            TicketInventory(event_id="2", ticket_type_id="5", total_quantity=20, held_quantity=0, sold_quantity=0),
            TicketInventory(event_id="2", ticket_type_id="6", total_quantity=10, held_quantity=0, sold_quantity=1),
        ])
        db.commit()

    if db.query(Booking).count() == 0:
        now = now_vn()
        b101 = Booking(id=101, user_id="3", event_id="1", status="CONFIRMED", total_amount=Decimal("650000.00"), created_at=now - timedelta(days=2), expires_at=now - timedelta(days=2) + timedelta(minutes=10))
        b102 = Booking(id=102, user_id="3", event_id="1", status="PENDING_PAYMENT", total_amount=Decimal("300000.00"), created_at=now, expires_at=now + timedelta(minutes=10))
        b103 = Booking(id=103, user_id="4", event_id="1", status="CONFIRMED", total_amount=Decimal("450000.00"), created_at=now - timedelta(days=1), expires_at=now - timedelta(days=1) + timedelta(minutes=10))
        b104 = Booking(id=104, user_id="3", event_id="1", status="CANCELLED", total_amount=Decimal("300000.00"), created_at=now - timedelta(days=3), expires_at=now - timedelta(days=3) + timedelta(minutes=10))
        b105 = Booking(id=105, user_id="5", event_id="2", status="CONFIRMED", total_amount=Decimal("50000.00"), created_at=now - timedelta(hours=12), expires_at=now - timedelta(hours=12) + timedelta(minutes=10))
        db.add_all([b101, b102, b103, b104, b105])
        db.flush()
        db.add_all([
            BookingItem(booking_id=101, ticket_type_id="1", seat_id="A01", quantity=1, unit_price=Decimal("450000.00")),
            BookingItem(booking_id=101, ticket_type_id="3", seat_id=None, quantity=1, unit_price=Decimal("200000.00")),
            BookingItem(booking_id=102, ticket_type_id="2", seat_id="C01", quantity=1, unit_price=Decimal("300000.00")),
            BookingItem(booking_id=103, ticket_type_id="1", seat_id="B01", quantity=1, unit_price=Decimal("450000.00")),
            BookingItem(booking_id=104, ticket_type_id="2", seat_id="C02", quantity=1, unit_price=Decimal("300000.00")),
            BookingItem(booking_id=105, ticket_type_id="6", seat_id="A01", quantity=1, unit_price=Decimal("50000.00")),
            SeatReservation(event_id="1", seat_id="A01", booking_id=101, status="SOLD"),
            SeatReservation(event_id="1", seat_id="C01", booking_id=102, status="HELD"),
            SeatReservation(event_id="1", seat_id="B01", booking_id=103, status="SOLD"),
            SeatReservation(event_id="1", seat_id="C02", booking_id=104, status="RELEASED"),
            SeatReservation(event_id="2", seat_id="A01", booking_id=105, status="SOLD"),
        ])
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    with SessionLocal() as db:
        try:
            seed_initial_booking_data(db)
        except Exception:
            db.rollback()
    task = asyncio.create_task(auto_release_loop())
    yield
    task.cancel()


app = FastAPI(title="Booking Service", lifespan=lifespan)

# Cho phép Frontend React (localhost:3000) gọi API mà không bị chặn CORS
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


# ---------- API ----------
# 1. Đặt vé và giữ chỗ 10 phút: nhiều ghế + vé đứng, "giữ tất cả hoặc không giữ gì"
@app.post("/bookings/hold", status_code=201)
def hold(req: HoldRequest, db: Session = Depends(get_db)):
    validate_hold_request(req)

    # Dọn các đơn đã hết hạn của sự kiện này để ghế/vé được trả về kho
    expire_pending_bookings(db, event_id=req.event_id)

    now = now_vn()
    total = sum((i.unit_price * i.quantity for i in req.items), Decimal("0"))

    # Sắp xếp ghế theo thứ tự cố định để 2 đơn không khóa chéo nhau (deadlock)
    items = sorted(req.items, key=lambda i: (i.seat_id is None, i.seat_id or "", i.ticket_type_id))

    try:
        booking = Booking(
            user_id=req.user_id,
            event_id=req.event_id,
            status="PENDING_PAYMENT",
            total_amount=total,
            created_at=now,
            expires_at=now + timedelta(minutes=HOLD_MINUTES),
        )
        db.add(booking)
        db.flush()  # lấy booking.id

        for item in items:
            db.add(BookingItem(
                booking_id=booking.id,
                ticket_type_id=item.ticket_type_id,
                seat_id=item.seat_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
            ))

            if item.seat_id:
                # Ghế ngồi: UNIQUE sẽ từ chối nếu ghế đã có người giữ/mua
                db.add(SeatReservation(
                    event_id=req.event_id,
                    seat_id=item.seat_id,
                    booking_id=booking.id,
                    status="HELD",
                ))
                db.flush()
            else:
                # Tự đồng bộ tồn kho vé đứng từ Event Service nếu là sự kiện/hạng vé mới tạo
                ensure_standing_inventory_seeded(db, req.event_id, item.ticket_type_id)
                # Vé đứng: 1 câu UPDATE nguyên tử, chỉ cộng khi còn đủ chỗ
                updated = db.query(TicketInventory).filter(
                    TicketInventory.event_id == req.event_id,
                    TicketInventory.ticket_type_id == item.ticket_type_id,
                    (TicketInventory.total_quantity
                     - TicketInventory.held_quantity
                     - TicketInventory.sold_quantity) >= item.quantity,
                ).update(
                    {"held_quantity": TicketInventory.held_quantity + item.quantity},
                    synchronize_session=False,
                )
                if updated == 0:
                    raise SoldOut(item.ticket_type_id)

        db.commit()  # chỉ đến đây thì cả đơn mới thật sự được lưu

    except IntegrityError:
        db.rollback()
        req_seats = [it.seat_id for it in req.items if it.seat_id]
        taken = []
        if req_seats:
            rows = (
                db.query(SeatReservation.seat_id)
                .filter(
                    SeatReservation.event_id == req.event_id,
                    SeatReservation.seat_id.in_(req_seats),
                    SeatReservation.status.in_(["HELD", "SOLD"]),
                )
                .all()
            )
            taken = sorted({r[0] for r in rows})
        if taken:
            raise HTTPException(
                status_code=409,
                detail=f"Ghế {', '.join(taken)} đã được bán hoặc đang có người giữ chỗ!",
            )
        raise HTTPException(status_code=409, detail="Có ghế đã được bán hoặc đang có người giữ chỗ!")
    except SoldOut as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Loại vé {e} đã hết hoặc không đủ số lượng!")
    except OperationalError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Hệ thống đang bận, vui lòng thử lại!")

    db.refresh(booking)
    return {
        "status": "success",
        "message": f"Giữ chỗ thành công trong {HOLD_MINUTES} phút.",
        "booking_id": booking.id,
        "total_amount": float(booking.total_amount),
        "created_at": booking.created_at,
        "expires_at": booking.expires_at,
    }


# 2. Hủy đơn hết hạn thủ công (hệ thống đã tự chạy nền, API này để test/demo)
@app.post("/bookings/release-expired")
def release_expired_bookings(db: Session = Depends(get_db)):
    count = expire_pending_bookings(db)
    return {"status": "success", "released_count": count}

# 3. Xem trạng thái ghế của một sự kiện (để giao diện tô xám ghế đã có người)
@app.get("/bookings/events/{event_id}/seat-status")
def get_seat_status(event_id: str, db: Session = Depends(get_db)):
    # Dọn đơn hết hạn trước để danh sách ghế chính xác
    expire_pending_bookings(db, event_id=event_id)

    rows = db.query(SeatReservation.seat_id, SeatReservation.status).filter(
        SeatReservation.event_id == event_id,
        SeatReservation.status.in_(["HELD", "SOLD"]),
    ).all()
    return {
        "event_id": event_id,
        "held": sorted(seat for seat, status in rows if status == "HELD"),
        "sold": sorted(seat for seat, status in rows if status == "SOLD"),
    }


# 4. Xem số vé đứng còn lại của một sự kiện
@app.get("/bookings/events/{event_id}/standing-availability")
def get_standing_availability(event_id: str, db: Session = Depends(get_db)):
    expire_pending_bookings(db, event_id=event_id)

    rows = db.query(TicketInventory).filter(TicketInventory.event_id == event_id).all()
    return [
        {
            "ticket_type_id": r.ticket_type_id,
            "total": r.total_quantity,
            "available": r.total_quantity - r.held_quantity - r.sold_quantity,
        }
        for r in rows
    ]

# ---------- Lượt cuối: xác nhận thanh toán, hủy đơn, xem đơn ----------
class PaymentResult(str, Enum):
    """Chỉ cho phép Payment Service báo 2 kết quả này."""
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


def confirm_booking_resources(db: Session, booking_id: int):
    """Đơn đã thanh toán: ghế HELD -> SOLD, vé đứng chuyển từ 'đang giữ' sang 'đã bán'."""
    event_id = db.query(Booking.event_id).filter(Booking.id == booking_id).scalar()

    db.query(SeatReservation).filter(
        SeatReservation.booking_id == booking_id,
        SeatReservation.status == "HELD",
    ).update({"status": "SOLD"}, synchronize_session=False)

    standing_items = db.query(BookingItem).filter(
        BookingItem.booking_id == booking_id,
        BookingItem.seat_id.is_(None),
    ).all()
    for item in standing_items:
        db.query(TicketInventory).filter(
            TicketInventory.event_id == event_id,
            TicketInventory.ticket_type_id == item.ticket_type_id,
            TicketInventory.held_quantity >= item.quantity,
        ).update(
            {
                "held_quantity": TicketInventory.held_quantity - item.quantity,
                "sold_quantity": TicketInventory.sold_quantity + item.quantity,
            },
            synchronize_session=False,
        )


def booking_to_dict(b: Booking) -> dict:
    return {
        "booking_id": b.id,
        "event_id": b.event_id,
        "user_id": b.user_id,
        "status": b.status,
        "total_amount": float(b.total_amount),
        "created_at": b.created_at,
        "expires_at": b.expires_at,
        "items": [
            {
                "ticket_type_id": i.ticket_type_id,
                "seat_id": i.seat_id,
                "quantity": i.quantity,
                "unit_price": float(i.unit_price),
            }
            for i in b.items
        ],
    }


# 5. Nhận kết quả thanh toán từ Payment Service
@app.put("/bookings/{booking_id}/status", dependencies=[Depends(require_internal_key)])
@app.put("/api/v1/bookings/{booking_id}/status", dependencies=[Depends(require_internal_key)])
def update_booking_status(booking_id: int, status: PaymentResult, db: Session = Depends(get_db)):
    now = now_vn()

    # "Giành quyền" xử lý đơn bằng 1 câu UPDATE có điều kiện (nguyên tử).
    # CONFIRMED: đơn phải đang chờ thanh toán VÀ chưa hết hạn.
    conditions = [Booking.id == booking_id, Booking.status == "PENDING_PAYMENT"]
    if status == PaymentResult.CONFIRMED:
        conditions.append(Booking.expires_at > now)

    claimed = db.query(Booking).filter(*conditions).update(
        {"status": status.value}, synchronize_session=False
    )

    if claimed == 1:
        # Cùng 1 transaction: đổi trạng thái đơn + cập nhật ghế/vé đứng, xong mới commit
        if status == PaymentResult.CONFIRMED:
            confirm_booking_resources(db, booking_id)
        else:
            release_booking_resources(db, booking_id)
        db.commit()
        if status == PaymentResult.CONFIRMED:
            issue_tickets_for_booking(db, booking_id)
        return {"status": "success", "message": f"Đã cập nhật trạng thái đơn hàng thành {status.value}"}

    db.rollback()

    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng!")

    # Trường hợp hoàn tiền (Refund) cho đơn đã CONFIRMED: hủy đơn, trả ghế SOLD về kho và hủy vé QR
    if status == PaymentResult.CANCELLED and booking.status == "CONFIRMED":
        refund_claimed = db.query(Booking).filter(
            Booking.id == booking_id, Booking.status == "CONFIRMED"
        ).update({"status": "CANCELLED"}, synchronize_session=False)
        if refund_claimed == 1:
            db.query(SeatReservation).filter(
                SeatReservation.booking_id == booking_id,
                SeatReservation.status.in_(["HELD", "SOLD"]),
            ).update({"status": "RELEASED"}, synchronize_session=False)
            standing_items = db.query(BookingItem).filter(
                BookingItem.booking_id == booking_id,
                BookingItem.seat_id.is_(None),
            ).all()
            for item in standing_items:
                db.query(TicketInventory).filter(
                    TicketInventory.event_id == booking.event_id,
                    TicketInventory.ticket_type_id == item.ticket_type_id,
                    TicketInventory.sold_quantity >= item.quantity,
                ).update(
                    {"sold_quantity": TicketInventory.sold_quantity - item.quantity},
                    synchronize_session=False,
                )
            db.commit()
            cancel_tickets_for_booking(booking_id)
            email, user_name = lookup_user_contact(db, str(booking.user_id))
            send_notification(
                template_code="PAYMENT_REFUNDED",
                recipient_email=email,
                recipient_user_id=str(booking.user_id),
                event_reference_id=str(booking.id),
                dedupe_key=f"PAYMENT_REFUNDED:{booking.id}",
                variables={
                    "user_name": user_name,
                    "booking_id": booking.id,
                    "refund_amount": float(booking.total_amount),
                    "reason": "Đơn hàng đã được hủy và hoàn tiền",
                },
            )
            return {"status": "success", "message": "Đã hủy đơn hoàn tiền, trả ghế và vô hiệu hóa vé QR."}

    # Thanh toán đến trễ: đơn đã hết hạn -> trả ghế/vé về kho, báo cần hoàn tiền
    if status == PaymentResult.CONFIRMED and booking.status in ("PENDING_PAYMENT", "EXPIRED"):
        if booking.status == "PENDING_PAYMENT":
            expire_pending_bookings(db, event_id=booking.event_id)
        raise HTTPException(
            status_code=409,
            detail="Đơn đã hết hạn giữ chỗ, không thể xác nhận. Cần hoàn tiền cho khách!",
        )

    raise HTTPException(status_code=409, detail=f"Đơn hàng đã được xử lý trước đó (trạng thái: {booking.status})!")


# 6. Khách tự hủy đơn khi CHƯA thanh toán -> trả ghế/vé về kho ngay
@app.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, user_id: str, db: Session = Depends(get_db)):
    claimed = db.query(Booking).filter(
        Booking.id == booking_id,
        Booking.user_id == user_id,
        Booking.status == "PENDING_PAYMENT",
    ).update({"status": "CANCELLED"}, synchronize_session=False)

    if claimed == 1:
        release_booking_resources(db, booking_id)
        db.commit()
        try:
            import requests as _req
            _pay_url = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:8004").rstrip("/")
            _req.post(f"{_pay_url}/api/v1/payments/internal/booking/{booking_id}/cancel", timeout=2)
        except Exception:
            pass
        return {"status": "success", "message": "Đã hủy đơn, ghế và vé được trả lại."}

    db.rollback()

    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng!")
    if booking.user_id != user_id:
        raise HTTPException(status_code=403, detail="Bạn không phải chủ của đơn này!")
    if booking.status == "CONFIRMED":
        raise HTTPException(
            status_code=409,
            detail="Đơn đã thanh toán, cần hủy theo quy trình hoàn tiền (làm ở bước nối với Payment).",
        )

    messages = {
        "CANCELLED": "Đơn này đã được hủy trước đó.",
        "EXPIRED": "Đơn này đã hết hạn giữ chỗ nên không thể hủy.",
    }
    raise HTTPException(
        status_code=409,
        detail=messages.get(booking.status, f"Đơn không thể hủy (trạng thái: {booking.status})!"),
    )


# 7. Xem chi tiết một đơn
@app.get("/bookings/{booking_id}")
def get_booking(booking_id: int, db: Session = Depends(get_db)):
    expire_pending_bookings(db)
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng!")
    return booking_to_dict(booking)


# 8. Xem danh sách đơn của một người dùng (mới nhất trước)
@app.get("/bookings/user/{user_id}")
def list_user_bookings(user_id: str, db: Session = Depends(get_db)):
    expire_pending_bookings(db)
    bookings = (
        db.query(Booking)
        .filter(Booking.user_id == user_id)
        .order_by(Booking.id.desc())
        .all()
    )
    return [booking_to_dict(b) for b in bookings]


# 9. Xem danh sách đơn hàng của một sự kiện (phục vụ hoàn tiền theo sự kiện hoặc đối soát)
@app.get("/bookings/events/{event_id}")
def list_event_bookings(event_id: str, db: Session = Depends(get_db)):
    expire_pending_bookings(db, event_id=event_id)
    bookings = (
        db.query(Booking)
        .filter(Booking.event_id == str(event_id))
        .order_by(Booking.id.desc())
        .all()
    )
    return [booking_to_dict(b) for b in bookings]


# 10. Đảm bảo đơn đã CONFIRMED được phát hành vé điện tử bên Ticket Service (Idempotent)
@app.post("/bookings/{booking_id}/ensure-tickets")
def ensure_booking_tickets(
    booking_id: int, owner_name: Optional[str] = None, db: Session = Depends(get_db)
):
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng!")
    if booking.status != "CONFIRMED":
        raise HTTPException(
            status_code=409,
            detail=f"Chỉ phát hành vé cho đơn đã CONFIRMED (trạng thái hiện tại: {booking.status})!",
        )
    tickets = issue_tickets_for_booking(db, booking_id, owner_name=owner_name) or []
    return {"status": "success", "booking_id": booking_id, "tickets": tickets}
