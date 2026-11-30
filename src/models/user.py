import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, CheckConstraint
from src.core.database import Base


class UserRole(str, enum.Enum):
    DSP = "DSP"   # Dispatcher - Điều phối viên
    SAL = "SAL"   # Sales - Nhân viên kinh doanh
    MGR = "MGR"   # Manager - Quản lý / Giám đốc
    ADM = "ADM"   # Administrator - Quản trị hệ thống & nội dung website
    WHS = "WHS"   # Warehouse - Nhân viên Kho bãi
    FIN = "FIN"   # Finance - Kế toán / Tài chính


def utcnow_naive() -> datetime:
    """Return current UTC datetime as naive UTC for consistent SQLite comparison."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    """
    SQLAlchemy Model for User.
    Canonical constraints cited from data-model.md:
    - User.username: VARCHAR(50), NOT NULL, UNIQUE, INDEX, length >= 3
    - User.password_hash: VARCHAR(255), NOT NULL
    - User.full_name: VARCHAR(100), NOT NULL
    - User.role: VARCHAR(20), NOT NULL, DEFAULT 'DSP', CHECK role IN ('DSP', 'SAL', 'MGR', 'ADM', 'WHS', 'FIN')
    - User.is_active: BOOLEAN, NOT NULL, DEFAULT TRUE
    - User.session_version: INTEGER, NOT NULL, DEFAULT 1
    - User.failed_login_count: INTEGER, NOT NULL, DEFAULT 0
    - User.failed_window_started_at: DATETIME, NULL
    - User.locked_until: DATETIME, NULL
    """
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('DSP', 'SAL', 'MGR', 'ADM', 'WHS', 'FIN')", name="ck_user_role_valid"),
        CheckConstraint("length(username) >= 3", name="ck_username_length"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(50), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    role = Column(String(20), nullable=False, default=UserRole.DSP.value)
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=False)
    session_version = Column(Integer, nullable=False, default=1)
    failed_login_count = Column(Integer, nullable=False, default=0)
    failed_window_started_at = Column(DateTime, nullable=True)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=utcnow_naive,
        onupdate=utcnow_naive,
    )
