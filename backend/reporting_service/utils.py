from datetime import datetime
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def now_vn() -> datetime:
    """Giờ Việt Nam (UTC+7) không kèm múi giờ để lưu vào MySQL DATETIME."""
    return datetime.now(VN_TZ).replace(tzinfo=None)
