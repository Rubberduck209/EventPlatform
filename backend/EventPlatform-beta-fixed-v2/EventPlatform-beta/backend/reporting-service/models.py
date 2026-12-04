from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)

from database import Base
from utils import now_vn


class EventSalesSummary(Base):
    """Tổng hợp số liệu bán vé và doanh thu theo từng sự kiện."""

    __tablename__ = "event_sales_summaries"

    event_id = Column(String(50), primary_key=True)
    organizer_id = Column(String(50), nullable=False, index=True, default="0")
    total_seats_capacity = Column(Integer, nullable=False, default=0)
    total_tickets_reserved = Column(Integer, nullable=False, default=0)
    total_tickets_sold = Column(Integer, nullable=False, default=0)
    total_tickets_checked_in = Column(Integer, nullable=False, default=0)
    gross_revenue = Column(Numeric(15, 2), nullable=False, default=0)
    total_refunded_amount = Column(Numeric(15, 2), nullable=False, default=0)
    net_revenue = Column(Numeric(15, 2), nullable=False, default=0)
    last_event_time = Column(DateTime, nullable=True)
    last_updated_at = Column(DateTime, nullable=False, default=now_vn, onupdate=now_vn)


class DailySalesStat(Base):
    """Thống kê số vé bán và doanh thu theo từng ngày của sự kiện."""

    __tablename__ = "daily_sales_stats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(50), nullable=False, index=True)
    stat_date = Column(Date, nullable=False)
    tickets_sold_count = Column(Integer, nullable=False, default=0)
    daily_revenue = Column(Numeric(14, 2), nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("event_id", "stat_date", name="uk_event_daily_stat"),
    )


class SettlementReport(Base):
    """Bản kê đối soát tài chính sau sự kiện cho Ban tổ chức."""

    __tablename__ = "settlement_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    settlement_code = Column(String(50), nullable=False, unique=True)
    event_id = Column(String(50), nullable=False, unique=True)
    organizer_id = Column(String(50), nullable=False, index=True, default="0")
    gross_sales = Column(Numeric(15, 2), nullable=False)
    platform_fee_percent = Column(Numeric(5, 2), nullable=False, default=5.00)
    platform_fee_amount = Column(Numeric(15, 2), nullable=False)
    payout_amount = Column(Numeric(15, 2), nullable=False)
    # PENDING, APPROVED, TRANSFERRED, REJECTED
    status = Column(String(20), nullable=False, default="PENDING")
    settled_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_vn)
