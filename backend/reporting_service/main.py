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

import os
import secrets
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import Base, engine, get_db, SessionLocal
from models import DailySalesStat, EventSalesSummary, SettlementReport
from utils import now_vn

load_dotenv()
Base.metadata.create_all(bind=engine)


def seed_initial_reporting_data():
    """Khởi tạo dữ liệu tổng hợp doanh thu và đối soát mẫu cho `reporting_db` nếu đang trống."""
    with SessionLocal() as db:
        try:
            if db.query(EventSalesSummary).count() == 0:
                now = now_vn()
                db.add_all([
                    EventSalesSummary(
                        event_id="1",
                        organizer_id="6",
                        total_seats_capacity=530,
                        total_tickets_reserved=1,
                        total_tickets_sold=3,
                        total_tickets_checked_in=1,
                        gross_revenue=Decimal("1100000.00"),
                        total_refunded_amount=Decimal("300000.00"),
                        net_revenue=Decimal("800000.00"),
                        last_event_time=now,
                        last_updated_at=now,
                    ),
                    EventSalesSummary(
                        event_id="2",
                        organizer_id="6",
                        total_seats_capacity=30,
                        total_tickets_reserved=0,
                        total_tickets_sold=1,
                        total_tickets_checked_in=0,
                        gross_revenue=Decimal("50000.00"),
                        total_refunded_amount=Decimal("0.00"),
                        net_revenue=Decimal("50000.00"),
                        last_event_time=now,
                        last_updated_at=now,
                    ),
                ])
                db.commit()
            if db.query(SettlementReport).count() == 0:
                now = now_vn()
                db.add_all([
                    SettlementReport(
                        settlement_code="STL-1-TDTU27",
                        event_id="1",
                        organizer_id="6",
                        gross_sales=Decimal("800000.00"),
                        platform_fee_percent=Decimal("5.00"),
                        platform_fee_amount=Decimal("40000.00"),
                        payout_amount=Decimal("760000.00"),
                        status="PENDING",
                        created_at=now,
                    ),
                    SettlementReport(
                        settlement_code="STL-4-ACOUSTIC26",
                        event_id="4",
                        organizer_id="6",
                        gross_sales=Decimal("30000000.00"),
                        platform_fee_percent=Decimal("5.00"),
                        platform_fee_amount=Decimal("1500000.00"),
                        payout_amount=Decimal("28500000.00"),
                        status="TRANSFERRED",
                        settled_at=now,
                        created_at=now,
                    ),
                ])
                db.commit()
        except Exception:
            db.rollback()


seed_initial_reporting_data()

PLATFORM_FEE_PERCENT = Decimal(os.getenv("PLATFORM_FEE_PERCENT", "5.0"))
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "super_secret_jwt_key_identity_service_2027_soa_tdtu").rstrip("`")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
security = HTTPBearer(auto_error=False)


class TokenUser(BaseModel):
    id: int
    email: Optional[str] = None
    role: str


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> TokenUser:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để xem báo cáo thống kê.",
        )
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        sub = payload.get("sub")
        if sub is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token không hợp lệ.")
        return TokenUser(id=int(sub), email=payload.get("email"), role=str(payload.get("role", "CUSTOMER")))
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn hoặc không hợp lệ.",
        )


def require_roles(allowed_roles: list[str]):
    def role_checker(current_user: TokenUser = Depends(get_current_user)) -> TokenUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Chức năng này yêu cầu quyền: {', '.join(allowed_roles)}",
            )
        return current_user
    return role_checker


def require_organizer_admin_or_internal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_internal_key: str = Header(default=""),
) -> Optional[TokenUser]:
    """Cho phép gọi nội bộ từ Event Service (x-internal-key) hoặc từ Organizer/Admin (JWT)."""
    if (
        INTERNAL_API_KEY
        and x_internal_key
        and secrets.compare_digest(x_internal_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8"))
    ):
        return None
    user = get_current_user(credentials)
    if user.role not in ("ORGANIZER", "ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chức năng này yêu cầu quyền: ORGANIZER, ADMIN",
        )
    return user


app = FastAPI(title="Reporting Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def safe_scalar(db: Session, sql: str, params: dict, default=0):
    try:
        val = db.execute(text(sql), params).scalar()
        return default if val is None else val
    except Exception:
        return default


def safe_fetchall(db: Session, sql: str, params: dict) -> list:
    try:
        return db.execute(text(sql), params).fetchall()
    except Exception:
        return []


def compute_event_metrics(db: Session, event_id: str) -> dict:
    """Tổng hợp số liệu trực tiếp từ event_db, booking_db, ticket_db."""
    event_row = safe_fetchall(
        db,
        "SELECT id, organizer_id, title, status, start_time, end_time "
        "FROM event_db.events WHERE id = :eid LIMIT 1",
        {"eid": event_id},
    )
    organizer_id = str(event_row[0][1]) if event_row else "0"
    event_title = str(event_row[0][2]) if event_row else f"Sự kiện #{event_id}"
    event_status = str(event_row[0][3]) if event_row else "UNKNOWN"

    # 1. Tổng sức chứa từ event_db.ticket_types (fallback sang booking_db.ticket_inventory)
    total_capacity = int(
        safe_scalar(
            db,
            "SELECT COALESCE(SUM(total_quantity), 0) FROM event_db.ticket_types WHERE event_id = :eid",
            {"eid": event_id},
            0,
        )
    )
    if total_capacity == 0:
        total_capacity = int(
            safe_scalar(
                db,
                "SELECT COALESCE(SUM(total_quantity), 0) FROM booking_db.ticket_inventory WHERE event_id = :eid",
                {"eid": event_id},
                0,
            )
        )

    # 2. Số vé đang giữ chỗ (PENDING_PAYMENT) & đã bán (CONFIRMED)
    held_count = int(
        safe_scalar(
            db,
            "SELECT COALESCE(SUM(bi.quantity), 0) "
            "FROM booking_db.booking_items bi "
            "JOIN booking_db.bookings b ON b.id = bi.booking_id "
            "WHERE b.event_id = :eid AND b.status = 'PENDING_PAYMENT'",
            {"eid": event_id},
            0,
        )
    )
    sold_count = int(
        safe_scalar(
            db,
            "SELECT COALESCE(SUM(bi.quantity), 0) "
            "FROM booking_db.booking_items bi "
            "JOIN booking_db.bookings b ON b.id = bi.booking_id "
            "WHERE b.event_id = :eid AND b.status = 'CONFIRMED'",
            {"eid": event_id},
            0,
        )
    )

    # 3. Số vé đã check-in từ ticket_db.tickets
    checked_in_count = int(
        safe_scalar(
            db,
            "SELECT COUNT(*) FROM ticket_db.tickets WHERE event_id = :eid AND status = 'CHECKED_IN'",
            {"eid": event_id},
            0,
        )
    )

    # 4. Doanh thu từ booking_db.bookings
    gross_revenue = Decimal(
        str(
            safe_scalar(
                db,
                "SELECT COALESCE(SUM(total_amount), 0) FROM booking_db.bookings "
                "WHERE event_id = :eid AND status = 'CONFIRMED'",
                {"eid": event_id},
                0,
            )
        )
    )
    refunded_amount = Decimal(
        str(
            safe_scalar(
                db,
                "SELECT COALESCE(SUM(pr.refund_amount), 0) "
                "FROM payment_db.payment_refunds pr "
                "JOIN booking_db.bookings b ON b.id = pr.booking_id "
                "WHERE b.event_id = :eid AND pr.status = 'SUCCESS'",
                {"eid": event_id},
                0,
            )
        )
    )
    net_revenue = max(Decimal("0.00"), gross_revenue - refunded_amount)

    # 5. Doanh thu & số lượng theo từng loại vé (kèm tên hạng vé từ event_db.ticket_types)
    by_type_rows = safe_fetchall(
        db,
        "SELECT bi.ticket_type_id, "
        "COALESCE(MAX(tt.name), CONCAT('Hạng vé #', bi.ticket_type_id)) AS ticket_type_name, "
        "COALESCE(SUM(CASE WHEN b.status = 'CONFIRMED' THEN bi.quantity ELSE 0 END), 0) AS sold_qty, "
        "COALESCE(SUM(CASE WHEN b.status = 'PENDING_PAYMENT' THEN bi.quantity ELSE 0 END), 0) AS held_qty, "
        "COALESCE(SUM(CASE WHEN b.status = 'CONFIRMED' THEN bi.quantity * bi.unit_price ELSE 0 END), 0) AS revenue "
        "FROM booking_db.booking_items bi "
        "JOIN booking_db.bookings b ON b.id = bi.booking_id "
        "LEFT JOIN event_db.ticket_types tt ON CAST(tt.id AS CHAR) = bi.ticket_type_id "
        "WHERE b.event_id = :eid "
        "GROUP BY bi.ticket_type_id "
        "ORDER BY revenue DESC",
        {"eid": event_id},
    )
    by_ticket_type = [
        {
            "ticket_type_id": str(r[0]),
            "ticket_type_name": str(r[1]),
            "sold_quantity": int(r[2]),
            "held_quantity": int(r[3]),
            "revenue": float(r[4]),
        }
        for r in by_type_rows
    ]

    # 6. Tốc độ bán vé theo ngày
    daily_rows = safe_fetchall(
        db,
        "SELECT DATE(b.created_at) AS d, "
        "COALESCE(SUM(bi.quantity), 0) AS qty, "
        "COALESCE(SUM(bi.quantity * bi.unit_price), 0) AS rev "
        "FROM booking_db.bookings b "
        "JOIN booking_db.booking_items bi ON bi.booking_id = b.id "
        "WHERE b.event_id = :eid AND b.status = 'CONFIRMED' "
        "GROUP BY DATE(b.created_at) "
        "ORDER BY d ASC",
        {"eid": event_id},
    )
    daily_sales = [
        {
            "date": r[0].isoformat() if hasattr(r[0], "isoformat") else str(r[0]),
            "tickets_sold": int(r[1]),
            "revenue": float(r[2]),
        }
        for r in daily_rows
    ]

    # Nếu chưa có dữ liệu realtime trong booking_db nhưng có bản snapshot lịch sử trong reporting_db (VD: sự kiện đã kết thúc #4)
    if sold_count == 0 and held_count == 0 and gross_revenue == Decimal("0"):
        snap = db.query(EventSalesSummary).filter(EventSalesSummary.event_id == str(event_id)).first()
        if snap and (snap.total_tickets_sold > 0 or Decimal(str(snap.gross_revenue)) > 0):
            total_capacity = max(total_capacity, int(snap.total_seats_capacity or 0))
            sold_count = int(snap.total_tickets_sold or 0)
            held_count = int(snap.total_tickets_reserved or 0)
            checked_in_count = max(checked_in_count, int(snap.total_tickets_checked_in or 0))
            gross_revenue = Decimal(str(snap.gross_revenue or 0))
            refunded_amount = Decimal(str(snap.total_refunded_amount or 0))
            net_revenue = Decimal(str(snap.net_revenue or 0))
            if not daily_sales:
                snap_daily = (
                    db.query(DailySalesStat)
                    .filter(DailySalesStat.event_id == str(event_id))
                    .order_by(DailySalesStat.stat_date.asc())
                    .all()
                )
                daily_sales = [
                    {
                        "date": d.stat_date.isoformat(),
                        "tickets_sold": int(d.tickets_sold_count),
                        "revenue": float(d.daily_revenue),
                    }
                    for d in snap_daily
                ]
        else:
            sync_summary_tables(
                db=db,
                event_id=event_id,
                organizer_id=organizer_id,
                total_capacity=total_capacity,
                held_count=held_count,
                sold_count=sold_count,
                checked_in_count=checked_in_count,
                gross_revenue=gross_revenue,
                refunded_amount=refunded_amount,
                net_revenue=net_revenue,
                daily_rows=daily_rows,
            )
    else:
        # Đồng bộ snapshot vào reporting_db
        sync_summary_tables(
            db=db,
            event_id=event_id,
            organizer_id=organizer_id,
            total_capacity=total_capacity,
            held_count=held_count,
            sold_count=sold_count,
            checked_in_count=checked_in_count,
            gross_revenue=gross_revenue,
            refunded_amount=refunded_amount,
            net_revenue=net_revenue,
            daily_rows=daily_rows,
        )

    available_count = max(0, total_capacity - sold_count - held_count) if total_capacity > 0 else 0
    return {
        "event_id": str(event_id),
        "organizer_id": organizer_id,
        "event_title": event_title,
        "event_status": event_status,
        "capacity": {
            "total": total_capacity,
            "sold": sold_count,
            "held": held_count,
            "available": available_count,
            "checked_in": checked_in_count,
        },
        "revenue": {
            "gross_revenue": float(gross_revenue),
            "refunded_amount": float(refunded_amount),
            "net_revenue": float(net_revenue),
        },
        "by_ticket_type": by_ticket_type,
        "daily_sales": daily_sales,
        "generated_at": now_vn(),
    }


def sync_summary_tables(
    db: Session,
    event_id: str,
    organizer_id: str,
    total_capacity: int,
    held_count: int,
    sold_count: int,
    checked_in_count: int,
    gross_revenue: Decimal,
    refunded_amount: Decimal,
    net_revenue: Decimal,
    daily_rows: list,
):
    try:
        summary = db.query(EventSalesSummary).filter(EventSalesSummary.event_id == str(event_id)).first()
        if not summary:
            summary = EventSalesSummary(event_id=str(event_id), organizer_id=organizer_id)
            db.add(summary)
        summary.organizer_id = organizer_id
        summary.total_seats_capacity = total_capacity
        summary.total_tickets_reserved = held_count
        summary.total_tickets_sold = sold_count
        summary.total_tickets_checked_in = checked_in_count
        summary.gross_revenue = gross_revenue
        summary.total_refunded_amount = refunded_amount
        summary.net_revenue = net_revenue
        summary.last_updated_at = now_vn()

        for r in daily_rows:
            stat_date = r[0]
            stat = (
                db.query(DailySalesStat)
                .filter(DailySalesStat.event_id == str(event_id), DailySalesStat.stat_date == stat_date)
                .first()
            )
            if not stat:
                stat = DailySalesStat(event_id=str(event_id), stat_date=stat_date)
                db.add(stat)
            stat.tickets_sold_count = int(r[1])
            stat.daily_revenue = Decimal(str(r[2]))

        db.commit()
    except Exception:
        db.rollback()


@app.get("/health")
def health():
    return {"status": "ok", "service": "reporting-service"}


# 1. Dashboard cho Ban tổ chức (Organizer)
@app.get("/api/v1/reports/events/{event_id}/dashboard")
@app.get("/reports/events/{event_id}/dashboard")
def get_event_dashboard(
    event_id: str,
    current_user: TokenUser = Depends(require_roles(["ORGANIZER", "ADMIN"])),
    db: Session = Depends(get_db),
):
    return compute_event_metrics(db, event_id)


# 2. Tìm kiếm người tham dự theo Tên, Email hoặc Mã vé
@app.get("/api/v1/reports/events/{event_id}/attendees")
@app.get("/reports/events/{event_id}/attendees")
def search_attendees(
    event_id: str,
    q: str = Query(default="", max_length=100),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: TokenUser = Depends(require_roles(["ORGANIZER", "ADMIN", "STAFF"])),
    db: Session = Depends(get_db),
):
    keyword = f"%{q.strip()}%"
    sql = (
        "SELECT t.ticket_code, t.booking_id, t.ticket_type_id, t.seat_id, "
        "t.owner_user_id, t.owner_name, u.email, t.status, t.issued_at, t.checked_in_at, "
        "COALESCE(tt.name, CONCAT('Hạng vé #', t.ticket_type_id)) AS ticket_type_name "
        "FROM ticket_db.tickets t "
        "LEFT JOIN identity_db.users u ON CAST(u.id AS CHAR) = t.owner_user_id "
        "LEFT JOIN event_db.ticket_types tt ON CAST(tt.id AS CHAR) = t.ticket_type_id "
        "WHERE t.event_id = :eid "
    )
    params: dict = {"eid": event_id, "limit": limit}
    if q.strip():
        sql += "AND (t.ticket_code LIKE :kw OR t.owner_name LIKE :kw OR COALESCE(u.email, '') LIKE :kw) "
        params["kw"] = keyword
    if status:
        sql += "AND t.status = :status "
        params["status"] = status.upper()
    sql += "ORDER BY t.id DESC LIMIT :limit"

    rows = safe_fetchall(db, sql, params)
    return {
        "event_id": event_id,
        "count": len(rows),
        "attendees": [
            {
                "ticket_code": r[0],
                "booking_id": r[1],
                "ticket_type_id": r[2],
                "seat_id": r[3],
                "owner_user_id": r[4],
                "owner_name": r[5],
                "email": r[6],
                "status": r[7],
                "issued_at": r[8],
                "checked_in_at": r[9],
                "ticket_type_name": r[10],
            }
            for r in rows
        ],
    }


# 3. Dashboard tổng quan cho Quản trị viên (Admin)
@app.get("/api/v1/reports/admin/overview")
@app.get("/reports/admin/overview")
def get_admin_overview(
    current_user: TokenUser = Depends(require_roles(["ADMIN"])),
    db: Session = Depends(get_db),
):
    total_events = int(safe_scalar(db, "SELECT COUNT(*) FROM event_db.events", {}, 0))
    events_by_status_rows = safe_fetchall(
        db, "SELECT status, COUNT(*) FROM event_db.events GROUP BY status", {}
    )
    events_by_status = {str(r[0]): int(r[1]) for r in events_by_status_rows}
    total_sold = int(
        safe_scalar(
            db,
            "SELECT COALESCE(SUM(bi.quantity), 0) "
            "FROM booking_db.booking_items bi "
            "JOIN booking_db.bookings b ON b.id = bi.booking_id "
            "WHERE b.status = 'CONFIRMED'",
            {},
            0,
        )
    )
    total_checked_in = int(
        safe_scalar(
            db,
            "SELECT COUNT(*) FROM ticket_db.tickets WHERE status = 'CHECKED_IN'",
            {},
            0,
        )
    )
    total_revenue = float(
        safe_scalar(
            db,
            "SELECT COALESCE(SUM(total_amount), 0) FROM booking_db.bookings WHERE status = 'CONFIRMED'",
            {},
            0,
        )
    )
    total_refunded = float(
        safe_scalar(
            db,
            "SELECT COALESCE(SUM(refund_amount), 0) FROM payment_db.payment_refunds WHERE status = 'SUCCESS'",
            {},
            0,
        )
    )
    total_net_revenue = max(0.0, total_revenue - total_refunded)
    top_events_rows = safe_fetchall(
        db,
        "SELECT b.event_id, "
        "COALESCE(MAX(e.title), CONCAT('Sự kiện #', b.event_id)) AS event_title, "
        "COALESCE(MAX(e.status), 'UNKNOWN') AS event_status, "
        "COUNT(DISTINCT b.id) AS total_orders, "
        "COALESCE(SUM(bi.quantity), 0) AS tickets_sold, "
        "COALESCE(SUM(bi.quantity * bi.unit_price), 0) AS revenue "
        "FROM booking_db.bookings b "
        "JOIN booking_db.booking_items bi ON bi.booking_id = b.id "
        "LEFT JOIN event_db.events e ON CAST(e.id AS CHAR) = b.event_id "
        "WHERE b.status = 'CONFIRMED' "
        "GROUP BY b.event_id "
        "ORDER BY revenue DESC LIMIT 10",
        {},
    )
    daily_rows = safe_fetchall(
        db,
        "SELECT DATE(b.created_at) AS d, "
        "COALESCE(SUM(bi.quantity), 0) AS qty, "
        "COALESCE(SUM(bi.quantity * bi.unit_price), 0) AS rev "
        "FROM booking_db.bookings b "
        "JOIN booking_db.booking_items bi ON bi.booking_id = b.id "
        "WHERE b.status = 'CONFIRMED' "
        "GROUP BY DATE(b.created_at) "
        "ORDER BY d ASC",
        {},
    )
    return {
        "total_events": total_events,
        "events_by_status": events_by_status,
        "active_events_count": events_by_status.get("ON_SALE", 0) + events_by_status.get("HAPPENING", 0) + events_by_status.get("PUBLISHED", 0),
        "total_tickets_sold": total_sold,
        "total_tickets_checked_in": total_checked_in,
        "total_gross_revenue": total_revenue,
        "total_refunded_amount": total_refunded,
        "total_net_revenue": total_net_revenue,
        "platform_fee_percent": float(PLATFORM_FEE_PERCENT),
        "estimated_platform_fee": round(total_net_revenue * float(PLATFORM_FEE_PERCENT) / 100.0, 2),
        "top_events": [
            {
                "event_id": str(r[0]),
                "event_title": str(r[1]),
                "event_status": str(r[2]),
                "confirmed_orders": int(r[3]),
                "tickets_sold": int(r[4]),
                "gross_revenue": float(r[5]),
            }
            for r in top_events_rows
        ],
        "daily_sales": [
            {
                "date": r[0].isoformat() if hasattr(r[0], "isoformat") else str(r[0]),
                "tickets_sold": int(r[1]),
                "revenue": float(r[2]),
            }
            for r in daily_rows
        ],
        "generated_at": now_vn(),
    }


# 4. Báo cáo đối soát doanh thu sau sự kiện (Settlement Report - phí sàn 5%)
def lookup_event_titles_map(db: Session) -> dict[str, str]:
    rows = safe_fetchall(db, "SELECT id, title FROM event_db.events", {})
    return {str(r[0]): str(r[1]) for r in rows}


def settlement_to_dict(s: SettlementReport, title_map: Optional[dict[str, str]] = None) -> dict:
    title = (title_map or {}).get(str(s.event_id), f"Sự kiện #{s.event_id}")
    return {
        "id": s.id,
        "settlement_code": s.settlement_code,
        "event_id": s.event_id,
        "event_title": title,
        "organizer_id": s.organizer_id,
        "gross_sales": float(s.gross_sales),
        "platform_fee_percent": float(s.platform_fee_percent),
        "platform_fee_amount": float(s.platform_fee_amount),
        "payout_amount": float(s.payout_amount),
        "status": s.status,
        "settled_at": s.settled_at,
        "created_at": s.created_at,
    }


@app.post("/api/v1/reports/events/{event_id}/settlement", status_code=201)
@app.post("/reports/events/{event_id}/settlement", status_code=201)
def create_or_refresh_settlement(
    event_id: str,
    current_user: Optional[TokenUser] = Depends(require_organizer_admin_or_internal),
    db: Session = Depends(get_db),
):
    metrics = compute_event_metrics(db, event_id)
    title_map = {str(event_id): metrics["event_title"]}
    gross_sales = Decimal(str(metrics["revenue"]["net_revenue"])).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    fee_amount = (gross_sales * PLATFORM_FEE_PERCENT / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    payout_amount = (gross_sales - fee_amount).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    existing = (
        db.query(SettlementReport)
        .filter(SettlementReport.event_id == str(event_id))
        .first()
    )
    if existing:
        if existing.status in ("APPROVED", "TRANSFERRED"):
            return {
                "status": "success",
                "already_settled": True,
                "settlement": settlement_to_dict(existing, title_map),
            }
        existing.organizer_id = metrics["organizer_id"]
        existing.gross_sales = gross_sales
        existing.platform_fee_percent = PLATFORM_FEE_PERCENT
        existing.platform_fee_amount = fee_amount
        existing.payout_amount = payout_amount
        db.commit()
        db.refresh(existing)
        return {
            "status": "success",
            "already_settled": False,
            "settlement": settlement_to_dict(existing, title_map),
        }

    report = SettlementReport(
        settlement_code=f"STL-{event_id}-{secrets.token_hex(3).upper()}",
        event_id=str(event_id),
        organizer_id=metrics["organizer_id"],
        gross_sales=gross_sales,
        platform_fee_percent=PLATFORM_FEE_PERCENT,
        platform_fee_amount=fee_amount,
        payout_amount=payout_amount,
        status="PENDING",
        created_at=now_vn(),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {
        "status": "success",
        "already_settled": False,
        "settlement": settlement_to_dict(report, title_map),
    }


@app.get("/api/v1/reports/settlements")
@app.get("/reports/settlements")
def list_settlements(
    organizer_id: Optional[str] = None,
    status: Optional[str] = None,
    current_user: TokenUser = Depends(require_roles(["ORGANIZER", "ADMIN"])),
    db: Session = Depends(get_db),
):
    q = db.query(SettlementReport)
    if current_user.role == "ORGANIZER":
        q = q.filter(SettlementReport.organizer_id == str(current_user.id))
    elif organizer_id:
        q = q.filter(SettlementReport.organizer_id == organizer_id)
    if status:
        q = q.filter(SettlementReport.status == status.upper())
    rows = q.order_by(SettlementReport.id.desc()).all()
    title_map = lookup_event_titles_map(db)
    return [settlement_to_dict(r, title_map) for r in rows]


class SettlementStatusAction(str, Enum):
    APPROVED = "APPROVED"
    TRANSFERRED = "TRANSFERRED"
    REJECTED = "REJECTED"


class SettlementUpdateRequest(BaseModel):
    status: SettlementStatusAction


@app.put("/api/v1/reports/settlements/{settlement_id}/status")
@app.put("/reports/settlements/{settlement_id}/status")
def update_settlement_status(
    settlement_id: int,
    req: SettlementUpdateRequest,
    current_user: TokenUser = Depends(require_roles(["ADMIN"])),
    db: Session = Depends(get_db),
):
    report = db.query(SettlementReport).filter(SettlementReport.id == settlement_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Không tìm thấy báo cáo đối soát!")
    report.status = req.status.value
    if req.status in (SettlementStatusAction.APPROVED, SettlementStatusAction.TRANSFERRED):
        report.settled_at = now_vn()
    db.commit()
    db.refresh(report)
    title_map = lookup_event_titles_map(db)
    return {"status": "success", "settlement": settlement_to_dict(report, title_map)}
