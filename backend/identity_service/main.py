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

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import os
import re
import secrets
import time
from typing import List, Optional
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from db import Base, engine, get_db
from model import (
    ApprovalStatus,
    EventStaffAssignment,
    OrganizerProfile,
    StaffProfile,
    User,
    UserRole,
    UserStatus
)
from schemas import (
    GoogleAuthRequest,
    OrganizerApplyRequest,
    OrganizerApprovalRequest,
    OrganizerProfileResponse,
    StaffAssignRequest,
    StaffAssignmentResponse,
    StaffCreateRequest,
    StaffLoginRequest,
    StaffUserResponse,
    StaffVerifyResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse
)
from auth import (
    check_login_rate_limit,
    clear_login_failures,
    close_http_client,
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    record_login_failure,
    require_roles,
    security,
    verify_google_id_token,
    verify_password
)


def seed_demo_accounts(db: Session):
    """Đảm bảo các tài khoản mẫu luôn tồn tại trong Database."""
    # 1. Tài khoản Admin mẫu: username = "admin", password = "admin123"
    admin_user = db.query(User).filter(User.email == "admin").first()
    if not admin_user:
        admin_user = User(
            email="admin",
            password_hash=hash_password("admin123"),
            full_name="Quản Trị Viên Hệ Thống",
            phone="0999999999",
            role=UserRole.ADMIN,
            status=UserStatus.ACTIVE,
            auth_provider="LOCAL"
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)

    # Giữ thêm admin@platform.com cho bộ Pytest tự động
    if not db.query(User).filter(User.email == "admin@platform.com").first():
        db.add(User(
            email="admin@platform.com",
            password_hash=hash_password("Admin@2027"),
            full_name="Platform Administrator",
            phone="0999999999",
            role=UserRole.ADMIN,
            status=UserStatus.ACTIVE,
            auth_provider="LOCAL"
        ))
        db.commit()

    # 2. Ba (03) Tài khoản Customer mẫu (password: 123456)
    sample_customers = [
        ("customer1@gmail.com", "Nguyễn Văn An", "0901111222"),
        ("customer2@gmail.com", "Trần Thị Bích", "0902222333"),
        ("customer3@gmail.com", "Lê Hoàng Nam", "0903333444"),
    ]
    for c_email, c_name, c_phone in sample_customers:
        existing_c = db.query(User).filter(User.email == c_email).first()
        if not existing_c:
            db.add(User(
                email=c_email,
                password_hash=hash_password("123456"),
                full_name=c_name,
                phone=c_phone,
                role=UserRole.CUSTOMER,
                status=UserStatus.ACTIVE,
                auth_provider="LOCAL"
            ))
        elif "(" in (existing_c.full_name or ""):
            existing_c.full_name = c_name
    db.commit()

    # 3. Một (01) Tài khoản Organization mẫu (organizer@gmail.com / 123456)
    org_email = "organizer@gmail.com"
    org_user = db.query(User).filter(User.email == org_email).first()
    if not org_user:
        org_user = User(
            email=org_email,
            password_hash=hash_password("123456"),
            full_name="Công ty Sự Kiện TDTU",
            phone="0918888999",
            role=UserRole.ORGANIZER,
            status=UserStatus.ACTIVE,
            auth_provider="LOCAL"
        )
        db.add(org_user)
        db.commit()
        db.refresh(org_user)
    elif "(" in (org_user.full_name or ""):
        org_user.full_name = "Công ty Sự Kiện TDTU"
        db.commit()

    if org_user and not db.query(OrganizerProfile).filter(OrganizerProfile.user_id == org_user.id).first():
        db.add(OrganizerProfile(
            user_id=org_user.id,
            organization_name="Công ty TNHH Tổ Chức Sự Kiện TDTU",
            tax_code="0312345678",
            contact_phone="0918888999",
            business_license_url="https://example.com/giay-phep-tdtu.pdf",
            approval_status=ApprovalStatus.APPROVED,
            approved_by_admin_id=admin_user.id if admin_user else 1,
            approved_at=datetime.utcnow()
        ))
        db.commit()

    # 4. Một (01) Tài khoản Staff mẫu thuộc quyền quản lý riêng của organizer@gmail.com
    staff_email = "staff@gmail.com"
    staff_user = db.query(User).filter(User.email == staff_email).first()
    if not staff_user and org_user:
        staff_user = User(
            email=staff_email,
            password_hash=hash_password("123456"),
            full_name="Phạm Minh Quân",
            phone="0987654321",
            role=UserRole.STAFF,
            status=UserStatus.ACTIVE,
            auth_provider="LOCAL"
        )
        db.add(staff_user)
        db.commit()
        db.refresh(staff_user)

        db.add(StaffProfile(
            user_id=staff_user.id,
            organizer_id=org_user.id,
            username=staff_email,
        ))
        db.add(EventStaffAssignment(
            event_id=1,
            event_title="TDTU Music Festival 2027",
            staff_user_id=staff_user.id,
            assigned_by_organizer_id=org_user.id,
            staff_role_title="Nhân viên Soát vé Cổng A",
            permissions=["CHECKIN", "VIEW_ATTENDEES"],
            is_active=True
        ))
        db.commit()
    elif staff_user:
        if "(" in (staff_user.full_name or ""):
            staff_user.full_name = "Phạm Minh Quân"
        if org_user and not db.query(StaffProfile).filter(StaffProfile.user_id == staff_user.id).first():
            db.add(StaffProfile(
                user_id=staff_user.id,
                organizer_id=org_user.id,
                username=display_staff_username(staff_user.email),
            ))
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Quản lý vòng đời ứng dụng (Lifespan): Khởi tạo DB, Index và đóng Connection Pool khi tắt."""
    Base.metadata.create_all(bind=engine)

    with engine.connect() as conn:
        for ddl_sql in [
            "ALTER TABLE users ADD COLUMN google_id VARCHAR(100) NULL AFTER status",
            "ALTER TABLE users ADD COLUMN auth_provider VARCHAR(20) NOT NULL DEFAULT 'LOCAL' AFTER google_id",
            "ALTER TABLE users ADD COLUMN avatar_url VARCHAR(255) NULL AFTER auth_provider",
            "ALTER TABLE event_staff_assignments ADD COLUMN event_title VARCHAR(255) NULL AFTER event_id",
            "ALTER TABLE event_staff_assignments ADD COLUMN staff_role_title VARCHAR(100) NOT NULL DEFAULT 'Nhân viên Soát vé' AFTER assigned_by_organizer_id",
            "CREATE INDEX ix_event_organizer_active ON event_staff_assignments (assigned_by_organizer_id, event_id, is_active)",
            "ALTER TABLE event_staff_assignments ADD CONSTRAINT uq_event_staff_user UNIQUE (event_id, staff_user_id)",
        ]:
            try:
                conn.execute(text(ddl_sql))
                conn.commit()
            except Exception:
                pass

        # Tự động di chuyển dữ liệu cũ từ users.created_by_organizer_id sang bảng staff_profiles (nếu DB cũ còn cột này)
        try:
            legacy_rows = conn.execute(
                text(
                    "SELECT id, email, created_by_organizer_id FROM users "
                    "WHERE role = 'STAFF' AND created_by_organizer_id IS NOT NULL"
                )
            ).fetchall()
            for uid, uemail, org_id in legacy_rows:
                clean_uname = display_staff_username(uemail)
                conn.execute(
                    text(
                        "INSERT IGNORE INTO staff_profiles (user_id, organizer_id, username) "
                        "VALUES (:uid, :org_id, :uname)"
                    ),
                    {"uid": uid, "org_id": org_id, "uname": clean_uname},
                )
            conn.commit()
            for drop_sql in [
                "DROP INDEX ix_user_role_organizer ON users",
                "DROP INDEX idx_users_organizer ON users",
                "ALTER TABLE users DROP COLUMN created_by_organizer_id",
            ]:
                try:
                    conn.execute(text(drop_sql))
                    conn.commit()
                except Exception:
                    pass
        except Exception:
            pass

    db = next(get_db())
    try:
        seed_demo_accounts(db)
    finally:
        db.close()

    yield

    await close_http_client()


app = FastAPI(
    title="Identity Service API",
    description="Dịch vụ Định danh, Phân quyền & Quản lý Nhân sự sự kiện (Môn Kiến trúc Hướng Dịch vụ - SOA)",
    version="1.1.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================================================================
# 1. AUTHENTICATION & GOOGLE OAUTH 2.0 ENDPOINTS
# ==============================================================================

@app.post("/api/v1/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register_customer(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Đăng ký tài khoản Khách hàng (Customer) bằng Email và Mật khẩu."""
    existing_user = db.query(User).filter(User.email == payload.email).first()
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email này đã được sử dụng")

    new_user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role=UserRole.CUSTOMER,
        status=UserStatus.ACTIVE,
        auth_provider="LOCAL"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@app.post("/api/v1/auth/login", response_model=TokenResponse, tags=["Auth"])
def login_with_password(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Đăng nhập bằng Email/Username và Mật khẩu, có bảo vệ chống Brute-force và trả về JWT Token."""
    check_login_rate_limit(payload.email)

    demo_identifiers = {"admin", "customer1@gmail.com", "customer2@gmail.com", "customer3@gmail.com", "organizer@gmail.com", "staff@gmail.com"}
    if payload.email in demo_identifiers and not db.query(User).filter(User.email == payload.email).first():
        seed_demo_accounts(db)

    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        record_login_failure(payload.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác"
        )

    if user.status == UserStatus.INACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tài khoản này đang bị khóa")

    if user.role == UserRole.STAFF:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản Nhân viên vui lòng chuyển sang tab 'Nhân viên' và nhập kèm Mã Ban tổ chức (VD: ORG-006).",
        )

    clear_login_failures(payload.email)

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role.value
    }
    access_token = create_access_token(token_data)

    return TokenResponse(access_token=access_token, user=UserResponse.model_validate(user))


def format_organizer_code(organizer_id: Optional[int]) -> Optional[str]:
    if not organizer_id:
        return None
    return f"ORG-{int(organizer_id):03d}"


def parse_organizer_code(raw_code: str) -> int:
    """Chuyển mã Ban tổ chức ('ORG-006', '#ORG-006', '6') thành organizer_id (int)."""
    cleaned = (raw_code or "").strip().upper().lstrip("#")
    m = re.fullmatch(r"(?:ORG[-_]?)?0*(\d+)", cleaned)
    if not m:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã Ban tổ chức không hợp lệ (ví dụ hợp lệ: ORG-006 hoặc 6).",
        )
    return int(m.group(1))


def encode_staff_login(organizer_id: int, raw_username: str) -> str:
    """Gắn tiền tố tổ chức (org<id>:<username>) để nhiều Ban tổ chức có thể dùng trùng tên đăng nhập nhân viên."""
    clean = raw_username.strip().lower()
    if ":" in clean and clean.startswith("org"):
        return clean
    return f"org{int(organizer_id)}:{clean}"


def display_staff_username(stored_email: Optional[str]) -> str:
    """Tách tiền tố 'org<id>:' để hiển thị tên đăng nhập sạch cho người dùng."""
    val = (stored_email or "").strip()
    m = re.match(r"^org\d+:(.+)$", val, flags=re.IGNORECASE)
    return m.group(1) if m else val


@app.post("/api/v1/auth/staff-login", response_model=TokenResponse, tags=["Auth"])
def login_staff_portal(payload: StaffLoginRequest, db: Session = Depends(get_db)):
    """Cổng đăng nhập riêng cho Nhân viên sự kiện (STAFF): yêu cầu Mã Ban tổ chức + Tên đăng nhập + Mật khẩu."""
    org_id = parse_organizer_code(payload.organizer_code)
    username = payload.username.strip().lower()
    rate_key = f"staff:{org_id}:{username}"
    check_login_rate_limit(rate_key)

    organizer = (
        db.query(User)
        .filter(User.id == org_id, User.role.in_([UserRole.ORGANIZER, UserRole.ADMIN]))
        .first()
    )
    if not organizer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy Ban tổ chức với mã '{payload.organizer_code.strip()}'.",
        )

    staff_profile = (
        db.query(StaffProfile)
        .options(joinedload(StaffProfile.user))
        .filter(
            StaffProfile.organizer_id == org_id,
            StaffProfile.username.ilike(username),
        )
        .first()
    )
    staff_user = staff_profile.user if staff_profile and staff_profile.user and staff_profile.user.role == UserRole.STAFF else None

    if not staff_user or not verify_password(payload.password, staff_user.password_hash):
        record_login_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mã Ban tổ chức, tên đăng nhập hoặc mật khẩu không chính xác.",
        )

    if staff_user.status == UserStatus.INACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tài khoản nhân viên đang bị khóa.")

    clear_login_failures(rate_key)

    clean_username = staff_profile.username if staff_profile else display_staff_username(staff_user.email)
    token_data = {
        "sub": str(staff_user.id),
        "email": clean_username,
        "role": staff_user.role.value,
    }
    access_token = create_access_token(token_data)
    user_resp = UserResponse.model_validate(staff_user)
    user_resp.email = clean_username
    return TokenResponse(access_token=access_token, user=user_resp)


@app.post("/api/v1/auth/google", response_model=TokenResponse, tags=["Auth"])
async def login_with_google(payload: GoogleAuthRequest, db: Session = Depends(get_db)):
    """
    Đăng nhập / Đăng ký nhanh qua Google OAuth 2.0 bằng Google ID Token.
    - Xác thực ID Token với máy chủ Google (có Connection Pooling & Cache)
    - Nếu email chưa có trong DB: tự động tạo mới tài khoản Customer
    - Trả về JWT Access Token của hệ thống
    """
    google_info = await verify_google_id_token(payload.id_token)
    email = google_info.get("email")
    google_sub = google_info.get("sub")
    full_name = google_info.get("name") or email.split("@")[0]
    avatar_url = google_info.get("picture")

    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không tìm thấy email từ tài khoản Google")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            password_hash=None,
            full_name=full_name,
            role=UserRole.CUSTOMER,
            status=UserStatus.ACTIVE,
            google_id=google_sub,
            auth_provider="GOOGLE",
            avatar_url=avatar_url
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        if not user.google_id:
            user.google_id = google_sub
            user.avatar_url = avatar_url or user.avatar_url
            db.commit()

    if user.status == UserStatus.INACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tài khoản này đang bị khóa")

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role.value
    }
    access_token = create_access_token(token_data)

    return TokenResponse(access_token=access_token, user=UserResponse.model_validate(user))


@app.get("/api/v1/auth/me", response_model=UserResponse, tags=["Auth"])
def get_my_profile(current_user: User = Depends(get_current_user)):
    """Lấy thông tin cá nhân của người dùng hiện tại thông qua JWT Token."""
    resp = UserResponse.model_validate(current_user)
    if current_user.role == UserRole.STAFF:
        resp.email = display_staff_username(current_user.email)
    return resp


@app.post("/api/v1/auth/refresh", response_model=TokenResponse, tags=["Auth"])
def refresh_jwt_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: User = Depends(get_current_user)
):
    """
    Làm mới JWT Access Token để đồng bộ Role mới nhất từ Database
    (ví dụ: ngay sau khi Customer được Admin phê duyệt nâng cấp lên ORGANIZER),
    nhưng giữ nguyên thời hạn tối đa 2 tiếng của phiên đăng nhập ban đầu.
    """
    payload = decode_access_token(credentials.credentials)
    orig_exp = payload.get("exp")
    remaining_delta = None
    if orig_exp:
        remaining_sec = float(orig_exp) - time.time()
        if remaining_sec <= 0:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Phiên đăng nhập 2 giờ đã hết hạn, vui lòng đăng nhập lại",
                headers={"WWW-Authenticate": "Bearer"},
            )
        remaining_delta = timedelta(seconds=remaining_sec)

    clean_email = display_staff_username(current_user.email) if current_user.role == UserRole.STAFF else current_user.email
    token_data = {
        "sub": str(current_user.id),
        "email": clean_email,
        "role": current_user.role.value
    }
    new_token = create_access_token(token_data, expires_delta=remaining_delta)
    user_resp = UserResponse.model_validate(current_user)
    user_resp.email = clean_email
    return TokenResponse(access_token=new_token, user=user_resp)


# ==============================================================================
# 2. ORGANIZER APPLICATION & APPROVAL ENDPOINTS
# ==============================================================================

@app.post("/api/v1/organizers/apply", response_model=OrganizerProfileResponse, tags=["Organizer"])
def apply_organizer(
    payload: OrganizerApplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Khách hàng nộp hồ sơ xin nâng cấp tài khoản lên Ban tổ chức (Organizer)."""
    existing_profile = db.query(OrganizerProfile).filter(OrganizerProfile.user_id == current_user.id).first()
    if existing_profile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bạn đã nộp hồ sơ trước đó. Trạng thái hiện tại: {existing_profile.approval_status.value}"
        )

    profile = OrganizerProfile(
        user_id=current_user.id,
        organization_name=payload.organization_name,
        tax_code=payload.tax_code,
        contact_phone=payload.contact_phone,
        business_license_url=payload.business_license_url,
        approval_status=ApprovalStatus.PENDING
    )

    current_user.status = UserStatus.PENDING_APPROVAL

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@app.get("/api/v1/organizers/my-profile", response_model=OrganizerProfileResponse, tags=["Organizer"])
def get_organizer_profile(
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.CUSTOMER])),
    db: Session = Depends(get_db)
):
    """Ban tổ chức xem lại thông tin hồ sơ doanh nghiệp của mình."""
    profile = db.query(OrganizerProfile).filter(OrganizerProfile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chưa tìm thấy hồ sơ ban tổ chức")
    return profile


@app.get("/api/v1/admin/organizers", response_model=List[OrganizerProfileResponse], tags=["Admin"])
def get_all_organizers(
    status: Optional[str] = None,
    current_user: User = Depends(require_roles([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Admin xem danh sách tất cả các Ban tổ chức trong hệ thống (PENDING, APPROVED, REJECTED)."""
    query = db.query(OrganizerProfile).options(joinedload(OrganizerProfile.user))
    if status and status.upper() in ["PENDING", "APPROVED", "REJECTED"]:
        query = query.filter(OrganizerProfile.approval_status == status.upper())
    return query.order_by(OrganizerProfile.created_at.desc()).all()


@app.get("/api/v1/admin/organizers/pending", response_model=List[OrganizerProfileResponse], tags=["Admin"])
def get_pending_organizers(
    current_user: User = Depends(require_roles([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Admin xem danh sách các hồ sơ Ban tổ chức đang chờ duyệt."""
    return (
        db.query(OrganizerProfile)
        .filter(OrganizerProfile.approval_status == ApprovalStatus.PENDING)
        .order_by(OrganizerProfile.created_at.desc())
        .all()
    )


@app.patch("/api/v1/admin/organizers/{user_id}/approve", response_model=OrganizerProfileResponse, tags=["Admin"])
def review_organizer(
    user_id: int,
    payload: OrganizerApprovalRequest,
    current_user: User = Depends(require_roles([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Admin duyệt (APPROVED) hoặc từ chối (REJECTED) hồ sơ Ban tổ chức."""
    profile = db.query(OrganizerProfile).filter(OrganizerProfile.user_id == user_id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ")

    applicant = db.query(User).filter(User.id == user_id).first()
    if not applicant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Người dùng không tồn tại")

    profile.approval_status = payload.status
    profile.approved_by_admin_id = current_user.id
    profile.approved_at = datetime.utcnow()

    if payload.status == ApprovalStatus.APPROVED:
        applicant.role = UserRole.ORGANIZER
        applicant.status = UserStatus.ACTIVE
    else:
        applicant.status = UserStatus.ACTIVE

    db.commit()
    db.refresh(profile)
    return profile


# ==============================================================================
# 3. EVENT STAFF MANAGEMENT & ASSIGNMENT ENDPOINTS
# ==============================================================================

def format_staff_user_response(staff: User, org_staff_id: int) -> StaffUserResponse:
    org_id = staff.staff_profile.organizer_id if staff.staff_profile else None
    clean_username = staff.staff_profile.username if staff.staff_profile else display_staff_username(staff.email)
    return StaffUserResponse(
        id=staff.id,
        org_staff_id=org_staff_id,
        organizer_code=format_organizer_code(org_id),
        email=clean_username,
        full_name=staff.full_name,
        phone=staff.phone,
        role=staff.role,
        status=staff.status,
        created_by_organizer_id=org_id,
        created_at=staff.created_at,
    )


def get_org_staff_seq_map(db: Session, organizer_id: Optional[int]) -> dict:
    if not organizer_id:
        return {}
    staff_asc = (
        db.query(StaffProfile.user_id)
        .filter(StaffProfile.organizer_id == organizer_id)
        .order_by(StaffProfile.user_id.asc())
        .all()
    )
    return {uid: idx + 1 for idx, (uid,) in enumerate(staff_asc)}


@app.post("/api/v1/organizers/staff", response_model=StaffUserResponse, status_code=status.HTTP_201_CREATED, tags=["Staff Management"])
def create_staff_account(
    payload: StaffCreateRequest,
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Ban tổ chức tạo tài khoản riêng biệt cho Nhân viên (STAFF) — lưu hồ sơ nhân sự trong bảng staff_profiles."""
    normalized_username = payload.email.strip().lower()
    if " " in normalized_username or ":" in normalized_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tên đăng nhập nhân viên không được chứa dấu cách hoặc dấu hai chấm (:).",
        )

    existing_in_org = (
        db.query(StaffProfile)
        .filter(
            StaffProfile.organizer_id == current_user.id,
            StaffProfile.username.ilike(normalized_username),
        )
        .first()
    )
    if existing_in_org:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tên đăng nhập '{normalized_username}' đã có trong danh sách nhân sự của Ban tổ chức bạn rồi.",
        )

    scoped_login = encode_staff_login(current_user.id, normalized_username)
    new_staff = User(
        email=scoped_login,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role=UserRole.STAFF,
        status=UserStatus.ACTIVE,
        auth_provider="LOCAL"
    )
    db.add(new_staff)
    db.flush()

    profile = StaffProfile(
        user_id=new_staff.id,
        organizer_id=current_user.id,
        username=normalized_username,
    )
    db.add(profile)
    db.commit()
    db.refresh(new_staff)
    seq_map = get_org_staff_seq_map(db, current_user.id)
    return format_staff_user_response(new_staff, org_staff_id=seq_map.get(new_staff.id, 1))


@app.get("/api/v1/organizers/staff", response_model=List[StaffUserResponse], tags=["Staff Management"])
def list_my_managed_staff(
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Ban tổ chức xem danh sách nhân viên độc lập do chính mình tạo và quản lý (đánh mã #1, #2, #3 riêng từng tổ chức)."""
    if current_user.role == UserRole.ORGANIZER:
        staff_asc = (
            db.query(User)
            .join(StaffProfile, StaffProfile.user_id == User.id)
            .options(joinedload(User.staff_profile))
            .filter(User.role == UserRole.STAFF, StaffProfile.organizer_id == current_user.id)
            .order_by(User.id.asc())
            .all()
        )
        return [format_staff_user_response(s, org_staff_id=idx + 1) for idx, s in enumerate(staff_asc)]

    # Với ADMIN: vẫn đánh số thứ tự độc lập theo từng organizer_id trong staff_profiles
    all_staff_asc = (
        db.query(User)
        .options(joinedload(User.staff_profile))
        .filter(User.role == UserRole.STAFF)
        .order_by(User.id.asc())
        .all()
    )
    counters = {}
    result = []
    for s in all_staff_asc:
        org_key = s.staff_profile.organizer_id if s.staff_profile else 0
        counters[org_key] = counters.get(org_key, 0) + 1
        result.append(format_staff_user_response(s, org_staff_id=counters[org_key]))
    return result


@app.delete("/api/v1/organizers/staff/{staff_id}", status_code=status.HTTP_200_OK, tags=["Staff Management"])
def delete_my_managed_staff(
    staff_id: int,
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Ban tổ chức xóa nhân viên thuộc danh sách quản lý riêng của mình."""
    staff_user = (
        db.query(User)
        .options(joinedload(User.staff_profile))
        .filter(User.id == staff_id, User.role == UserRole.STAFF)
        .first()
    )
    if not staff_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy nhân viên")

    staff_org_id = staff_user.staff_profile.organizer_id if staff_user.staff_profile else None
    if current_user.role == UserRole.ORGANIZER and staff_org_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn chỉ có quyền xóa nhân viên thuộc danh sách riêng của Ban tổ chức mình."
        )

    staff_label = staff_user.staff_profile.username if staff_user.staff_profile else display_staff_username(staff_user.email)
    db.delete(staff_user)
    db.commit()
    return {"message": f"Đã xóa nhân viên '{staff_label}' khỏi danh sách của bạn."}


@app.post("/api/v1/staff/assign", response_model=StaffAssignmentResponse, tags=["Staff Management"])
def assign_event_staff(
    payload: StaffAssignRequest,
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Ban tổ chức phân công nhân viên cho một sự kiện cụ thể kèm danh sách quyền hạn.
    - RÀNG BUỘC 1: Chỉ cho phép phân công người có role là STAFF (không gán Customer).
    - RÀNG BUỘC 2: Mỗi Ban tổ chức chỉ được phân công nhân viên nằm trong danh sách nhân viên riêng của mình.
    """
    normalized_staff_email = payload.staff_email.strip().lower()
    staff_profile = (
        db.query(StaffProfile)
        .options(joinedload(StaffProfile.user))
        .filter(
            StaffProfile.organizer_id == current_user.id,
            StaffProfile.username.ilike(normalized_staff_email),
        )
        .first()
    )
    staff_user = staff_profile.user if staff_profile else None
    if not staff_user:
        staff_user = (
            db.query(User)
            .options(joinedload(User.staff_profile))
            .filter(User.email.ilike(normalized_staff_email))
            .first()
        )
    if not staff_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy tài khoản nhân viên '{normalized_staff_email}'."
        )

    if staff_user.role != UserRole.STAFF:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Tài khoản '{payload.staff_email}' đang là '{staff_user.role.value}', KHÔNG PHẢI là Nhân viên (STAFF). "
                f"Hệ thống không cho phép gán quyền sự kiện cho tài khoản Khách hàng (Customer) để tránh nhầm lẫn. "
                f"Vui lòng tạo tài khoản nhân viên trước trong mục 'Quản lý Nhân sự'."
            )
        )

    staff_org_id = staff_user.staff_profile.organizer_id if staff_user.staff_profile else None
    if current_user.role == UserRole.ORGANIZER and staff_org_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Nhân viên '{payload.staff_email}' không thuộc danh sách nhân sự của Ban tổ chức bạn. "
                f"Mỗi Ban tổ chức chỉ được phép phân công nhân viên do chính đơn vị mình quản lý."
            )
        )

    existing_assignment = db.query(EventStaffAssignment).filter(
        EventStaffAssignment.event_id == payload.event_id,
        EventStaffAssignment.staff_user_id == staff_user.id
    ).first()

    if existing_assignment:
        existing_assignment.event_title = payload.event_title
        existing_assignment.assigned_by_organizer_id = current_user.id
        existing_assignment.staff_role_title = payload.staff_role_title
        existing_assignment.permissions = payload.permissions
        existing_assignment.is_active = True
        db.commit()
        db.refresh(existing_assignment)
        assignment = existing_assignment
    else:
        assignment = EventStaffAssignment(
            event_id=payload.event_id,
            event_title=payload.event_title,
            staff_user_id=staff_user.id,
            assigned_by_organizer_id=current_user.id,
            staff_role_title=payload.staff_role_title,
            permissions=payload.permissions,
            is_active=True
        )
        db.add(assignment)
        db.commit()
        db.refresh(assignment)

    seq_map = get_org_staff_seq_map(db, staff_org_id or current_user.id)
    staff_label = staff_user.staff_profile.username if staff_user.staff_profile else display_staff_username(staff_user.email)
    return StaffAssignmentResponse(
        id=assignment.id,
        event_id=assignment.event_id,
        event_title=assignment.event_title,
        staff_user_id=staff_user.id,
        org_staff_id=seq_map.get(staff_user.id, 1),
        staff_name=staff_user.full_name,
        staff_email=staff_label,
        staff_role_title=assignment.staff_role_title,
        permissions=assignment.permissions,
        is_active=assignment.is_active,
        created_at=assignment.created_at
    )


@app.get("/api/v1/staff/events/{event_id}", response_model=List[StaffAssignmentResponse], tags=["Staff Management"])
def list_event_staff(
    event_id: int,
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Ban tổ chức xem danh sách nhân viên của đơn vị mình được phân công vào sự kiện.
    Đã tối ưu bằng joinedload(EventStaffAssignment.staff_user) để loại bỏ triệt để lỗi N+1 Query.
    """
    query = (
        db.query(EventStaffAssignment)
        .options(joinedload(EventStaffAssignment.staff_user).joinedload(User.staff_profile))
        .filter(
            EventStaffAssignment.event_id == event_id,
            EventStaffAssignment.is_active == True
        )
    )
    if current_user.role == UserRole.ORGANIZER:
        query = query.filter(EventStaffAssignment.assigned_by_organizer_id == current_user.id)

    assignments = query.order_by(EventStaffAssignment.staff_user_id.asc()).all()
    seq_cache = {}
    result = []
    for a in assignments:
        org_id = (
            a.staff_user.staff_profile.organizer_id
            if a.staff_user and a.staff_user.staff_profile
            else None
        ) or a.assigned_by_organizer_id
        if org_id not in seq_cache:
            seq_cache[org_id] = get_org_staff_seq_map(db, org_id)
        staff_label = (
            a.staff_user.staff_profile.username
            if a.staff_user and a.staff_user.staff_profile
            else (display_staff_username(a.staff_user.email) if a.staff_user else "Unknown")
        )
        result.append(
            StaffAssignmentResponse(
                id=a.id,
                event_id=a.event_id,
                event_title=a.event_title,
                staff_user_id=a.staff_user_id,
                org_staff_id=seq_cache[org_id].get(a.staff_user_id, 1),
                staff_name=a.staff_user.full_name if a.staff_user else "Unknown",
                staff_email=staff_label,
                staff_role_title=a.staff_role_title or "Nhân viên Sự kiện",
                permissions=a.permissions,
                is_active=a.is_active,
                created_at=a.created_at
            )
        )
    return result


@app.delete("/api/v1/staff/events/{event_id}/{staff_user_id}", status_code=status.HTTP_200_OK, tags=["Staff Management"])
def unassign_event_staff(
    event_id: int,
    staff_user_id: int,
    current_user: User = Depends(require_roles([UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Ban tổ chức gỡ (thu hồi phân công) một nhân viên khỏi sự kiện cụ thể,
    nhưng vẫn giữ tài khoản nhân viên đó trong danh sách nhân sự riêng của Ban tổ chức.
    """
    query = db.query(EventStaffAssignment).filter(
        EventStaffAssignment.event_id == event_id,
        EventStaffAssignment.staff_user_id == staff_user_id,
        EventStaffAssignment.is_active == True
    )
    if current_user.role == UserRole.ORGANIZER:
        query = query.filter(EventStaffAssignment.assigned_by_organizer_id == current_user.id)

    assignment = query.first()
    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy phân công của nhân viên này tại sự kiện."
        )

    assignment.is_active = False
    db.commit()
    return {"message": f"Đã gỡ nhân viên #{staff_user_id} khỏi Sự kiện #{event_id}."}


@app.get("/api/v1/staff/my-assignments", tags=["Staff Management"])
def get_my_staff_assignments(
    current_user: User = Depends(require_roles([UserRole.STAFF, UserRole.ORGANIZER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """Nhân viên xem danh sách các sự kiện mình được phân công trực và vai trò/quyền hạn trong từng sự kiện."""
    assignments = db.query(EventStaffAssignment).filter(
        EventStaffAssignment.staff_user_id == current_user.id,
        EventStaffAssignment.is_active == True
    ).all()

    return [
        {
            "id": a.id,
            "event_id": a.event_id,
            "event_title": a.event_title or f"Sự kiện #{a.event_id}",
            "assigned_by_organizer_id": a.assigned_by_organizer_id,
            "staff_role_title": a.staff_role_title or "Nhân viên Soát vé",
            "permissions": a.permissions,
            "is_active": a.is_active,
            "created_at": a.created_at
        }
        for a in assignments
    ]


# ==============================================================================
# 4. INTERNAL SOA INTER-SERVICE ENDPOINTS (CHO TICKET SERVICE / EVENT SERVICE / BOOKING SERVICE)
# ==============================================================================

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")


def require_internal_key(x_internal_key: str = Header(default="")):
    if not INTERNAL_API_KEY or not secrets.compare_digest(
        x_internal_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8")
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Thiếu hoặc sai khóa nội bộ!")


@app.get("/internal/users/{user_id}", dependencies=[Depends(require_internal_key)], tags=["Internal SOA"])
@app.get("/api/v1/internal/users/{user_id}", dependencies=[Depends(require_internal_key)], tags=["Internal SOA"])
def get_internal_user_info(user_id: int, db: Session = Depends(get_db)):
    """Endpoint nội bộ (Service-to-Service) cho phép Booking/Ticket/Payment/Reporting lấy email và họ tên khách hàng."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người dùng")
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "role": user.role.value,
        "status": user.status.value,
    }


@app.get("/api/v1/internal/staff/verify", response_model=StaffVerifyResponse, tags=["Internal SOA"])
def verify_staff_event_permission(
    staff_user_id: int = Query(..., description="ID của nhân viên đang thao tác"),
    event_id: int = Query(..., description="ID của sự kiện cần kiểm tra quyền"),
    permission: Optional[str] = Query("CHECKIN", description="Quyền cần kiểm tra: CHECKIN hoặc VIEW_ATTENDEES"),
    db: Session = Depends(get_db)
):
    """
    Endpoint nội bộ (Service-to-Service) giúp Ticket Service / Event Service kiểm tra nhanh
    xem một nhân viên (staff_user_id) có được phép thực hiện quyền (CHECKIN / VIEW_ATTENDEES)
    tại sự kiện (event_id) hay không mà không vi phạm nguyên tắc Database-per-Service.
    """
    assignment = (
        db.query(EventStaffAssignment)
        .options(joinedload(EventStaffAssignment.staff_user))
        .filter(
            EventStaffAssignment.event_id == event_id,
            EventStaffAssignment.staff_user_id == staff_user_id,
            EventStaffAssignment.is_active == True
        )
        .first()
    )

    if not assignment or not assignment.staff_user or assignment.staff_user.status != UserStatus.ACTIVE:
        return StaffVerifyResponse(
            allowed=False,
            staff_user_id=staff_user_id,
            event_id=event_id,
            reason="Nhân viên chưa được phân công vào sự kiện này hoặc tài khoản không hoạt động."
        )

    perms = assignment.permissions or []
    if permission and permission not in perms:
        return StaffVerifyResponse(
            allowed=False,
            staff_user_id=staff_user_id,
            event_id=event_id,
            staff_role_title=assignment.staff_role_title,
            permissions=perms,
            reason=f"Nhân viên không có quyền '{permission}' tại sự kiện #{event_id}."
        )

    return StaffVerifyResponse(
        allowed=True,
        staff_user_id=staff_user_id,
        event_id=event_id,
        staff_role_title=assignment.staff_role_title,
        permissions=perms
    )
