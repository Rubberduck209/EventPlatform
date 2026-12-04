import os
import secrets
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

load_dotenv()

# Dùng chung khóa ký JWT với Identity Service
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "super_secret_jwt_key_identity_service_2027_soa_tdtu").rstrip("`")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
IDENTITY_SERVICE_URL = os.getenv("IDENTITY_SERVICE_URL", "http://localhost:8001").rstrip("/")

bearer = HTTPBearer(auto_error=False)


class TokenUser:
    """Người dùng lấy từ JWT của Identity Service."""

    def __init__(self, id: str, email: str, role: str):
        self.id = id
        self.email = email
        self.role = role


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_user(credentials: Optional[HTTPAuthorizationCredentials]) -> TokenUser:
    if credentials is None:
        raise _unauthorized("Bạn cần đăng nhập để thực hiện thao tác này!")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise _unauthorized("Token không hợp lệ hoặc đã hết hạn")
    sub = payload.get("sub")
    if not sub:
        raise _unauthorized("Token thiếu định danh người dùng (sub)")
    return TokenUser(id=str(sub), email=payload.get("email", ""), role=payload.get("role", "CUSTOMER"))


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> TokenUser:
    return decode_user(credentials)


def require_roles(*roles: str):
    def checker(user: TokenUser = Depends(get_current_user)) -> TokenUser:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail=f"Bạn không có quyền thực hiện hành động này (cần: {', '.join(roles)})")
        return user

    return checker


def is_internal_call(x_internal_key: str) -> bool:
    return bool(INTERNAL_API_KEY) and secrets.compare_digest(
        x_internal_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8")
    )


def user_or_internal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    x_internal_key: str = Header(default=""),
) -> Optional[TokenUser]:
    """Cho phép service khác gọi bằng khóa nội bộ (trả None) hoặc người dùng đăng nhập (trả TokenUser)."""
    if is_internal_call(x_internal_key):
        return None
    return decode_user(credentials)


def ensure_event_permission(user: TokenUser, event_id: str, permission: str) -> None:
    """ADMIN/ORGANIZER được phép; STAFF phải được phân công đúng sự kiện và có quyền (CHECKIN / VIEW_ATTENDEES)."""
    if user.role in ("ADMIN", "ORGANIZER"):
        return
    if user.role != "STAFF":
        raise HTTPException(status_code=403, detail="Chỉ nhân viên được phân công mới thực hiện được thao tác này!")
    try:
        import requests

        resp = requests.get(
            f"{IDENTITY_SERVICE_URL}/api/v1/internal/staff/verify",
            params={"staff_user_id": user.id, "event_id": event_id, "permission": permission},
            headers={"x-internal-key": INTERNAL_API_KEY},
            timeout=3,
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Không kiểm tra được phân công nhân viên (Identity Service không phản hồi)!")
    if resp.status_code != 200:
        raise HTTPException(status_code=503, detail="Không kiểm tra được phân công nhân viên, vui lòng thử lại!")
    result = resp.json() or {}
    if not result.get("allowed"):
        raise HTTPException(status_code=403, detail=result.get("reason") or "Bạn không có quyền tại sự kiện này!")
