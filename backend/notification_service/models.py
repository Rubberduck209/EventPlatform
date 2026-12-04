from sqlalchemy import Column, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT

from database import Base
from utils import now_vn


class NotificationTemplate(Base):
    """Mẫu thông báo, lưu dưới dạng template Jinja2."""

    __tablename__ = "notification_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    template_code = Column(String(50), nullable=False)
    channel = Column(String(10), nullable=False, default="EMAIL")
    subject_template = Column(String(255), nullable=False)
    body_template = Column(LONGTEXT, nullable=False)
    created_at = Column(DateTime, nullable=False, default=now_vn)
    updated_at = Column(DateTime, nullable=False, default=now_vn, onupdate=now_vn)

    __table_args__ = (
        UniqueConstraint("template_code", "channel", name="uk_template_code_channel"),
    )


class Notification(Base):
    """Nhật ký mọi thông báo đã nhận yêu cầu gửi, kèm trạng thái và số lần thử lại."""

    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dedupe_key = Column(String(120), unique=True, nullable=True)  # chống gửi trùng khi service khác gọi lặp
    recipient_user_id = Column(String(50), nullable=True)
    recipient_destination = Column(String(191), nullable=False)  # email người nhận
    channel = Column(String(10), nullable=False, default="EMAIL")
    template_code = Column(String(50), nullable=False)
    rendered_subject = Column(String(255), nullable=False)
    rendered_content = Column(LONGTEXT, nullable=False)
    attachment_name = Column(String(120), nullable=True)
    attachment_content = Column(LONGTEXT, nullable=True)
    event_reference_id = Column(String(50), nullable=True)  # mã đơn, mã vé, mã sự kiện liên quan
    status = Column(String(15), nullable=False, default="PENDING")  # PENDING, PROCESSING, SENT, FAILED
    retry_count = Column(Integer, nullable=False, default=0)
    next_retry_at = Column(DateTime, nullable=True)
    error_log = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_vn)
    sent_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_noti_status_next_retry", "status", "next_retry_at"),
        Index("idx_noti_recipient", "recipient_user_id"),
    )