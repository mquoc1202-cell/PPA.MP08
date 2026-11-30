import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.logging import get_logger
from src.core.security import hash_password, hash_session_token, verify_password
from src.models.account_audit_log import AccountAuditAction
from src.models.auth_audit_log import AuthEventType
from src.models.user import User
from src.repositories.account_audit_repo import AccountAuditRepository
from src.repositories.auth_audit_repo import AuthAuditRepository
from src.repositories.auth_session_repo import AuthSessionRepository
from src.repositories.user_repo import UserRepository
from src.schemas.auth import AuthLoginResult, UserSession

logger = get_logger("auth_service")

GENERIC_LOGIN_ERROR = "Tên đăng nhập hoặc mật khẩu không chính xác."
LOCKOUT_LOGIN_ERROR = (
    "Tài khoản đã bị tạm khóa 15 phút do đăng nhập sai nhiều lần. "
    "Vui lòng thử lại sau 15 phút hoặc liên hệ quản trị viên."
)

_LOCK_REGISTRY_MUTEX = threading.Lock()
_USERNAME_LOCKS: Dict[str, threading.Lock] = {}


def _get_username_lock(normalized_username: str) -> threading.Lock:
    with _LOCK_REGISTRY_MUTEX:
        lock = _USERNAME_LOCKS.get(normalized_username)
        if lock is None:
            lock = threading.Lock()
            _USERNAME_LOCKS[normalized_username] = lock
        return lock


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class InvalidCredentialsError(Exception):
    """Raised on bad username/password or locked/inactive account without enumerating account existence."""

    def __init__(self, message: str = GENERIC_LOGIN_ERROR):
        self.message = message
        super().__init__(self.message)


class AccountLockedOutError(Exception):
    """Raised when an ACTIVE user exceeds the failed-login threshold within the lockout window."""

    def __init__(self, message: str = LOCKOUT_LOGIN_ERROR, retry_after_seconds: int = 900):
        self.message = message
        self.retry_after_seconds = retry_after_seconds
        super().__init__(self.message)


class SessionValidationResult:
    """Result of server-side session validation & live DB account/role check."""

    def __init__(self, user: Optional[UserSession], expired: bool = False):
        self.user = user
        self.expired = expired


class AuthService:
    """Service handling authentication, brute-force lockout, server session lifecycle, and audit logging."""

    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.session_repo = AuthSessionRepository(db)
        self.audit_repo = AuthAuditRepository(db)
        self.account_audit_repo = AccountAuditRepository(db)

    def _safe_username_label(self, username: str) -> str:
        norm = UserRepository.normalize_username(username)
        return norm[:100] if norm else "<empty>"

    def login_with_session(
        self,
        username: str,
        password: str,
        *,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        now_override: Optional[datetime] = None,
    ) -> AuthLoginResult:
        """
        Authenticate user under brute-force protection (5 fails / 15 min -> 15 min lockout)
        and create a persisted server-side UserAuthSession.
        """
        now = normalize_utc_naive(now_override or utcnow_naive())
        norm_username = UserRepository.normalize_username(username)
        audit_username = self._safe_username_label(username)

        if not norm_username:
            self.audit_repo.record_event(
                username_input=audit_username,
                event_type=AuthEventType.LOGIN_FAILED_UNKNOWN_USER,
                created_at=now,
                client_ip=client_ip,
                user_agent=user_agent,
                detail="Empty username rejected",
            )
            raise InvalidCredentialsError()

        user_lock = _get_username_lock(norm_username)
        with user_lock:
            user = self.user_repo.get_by_normalized_username(norm_username)
            if not user:
                logger.warning("Authentication rejected for unknown username '%s'.", audit_username)
                self.audit_repo.record_event(
                    username_input=audit_username,
                    event_type=AuthEventType.LOGIN_FAILED_UNKNOWN_USER,
                    created_at=now,
                    client_ip=client_ip,
                    user_agent=user_agent,
                    detail="Account does not exist",
                )
                raise InvalidCredentialsError()

            # Ensure fresh state for multi-thread / concurrent login requests
            self.db.refresh(user)

            if not user.is_active:
                logger.warning("Authentication rejected: inactive account '%s'.", user.username)
                self.audit_repo.record_event(
                    username_input=audit_username,
                    user_id=user.id,
                    event_type=AuthEventType.LOGIN_FAILED_INACTIVE_ACCOUNT,
                    created_at=now,
                    client_ip=client_ip,
                    user_agent=user_agent,
                    detail="Inactive/locked account login blocked",
                )
                raise InvalidCredentialsError()

            # Check temporary brute-force lockout prior to password validation
            if user.locked_until is not None:
                locked_until = normalize_utc_naive(user.locked_until)
                if locked_until > now:
                    remaining_seconds = max(1, int((locked_until - now).total_seconds()))
                    logger.warning(
                        "Login blocked due to active temporary lockout for user '%s' (%ss remaining).",
                        user.username,
                        remaining_seconds,
                    )
                    self.audit_repo.record_event(
                        username_input=audit_username,
                        user_id=user.id,
                        event_type=AuthEventType.LOGIN_BLOCKED_LOCKOUT,
                        created_at=now,
                        client_ip=client_ip,
                        user_agent=user_agent,
                        detail=f"Temporary lockout active ({remaining_seconds}s remaining)",
                    )
                    raise AccountLockedOutError(
                        message=LOCKOUT_LOGIN_ERROR,
                        retry_after_seconds=remaining_seconds,
                    )
                # Lockout expired: reset window cleanly before authenticating
                self.user_repo.reset_lockout_state(user)

            if not verify_password(password, user.password_hash):
                window_delta = timedelta(minutes=settings.AUTH_LOCKOUT_WINDOW_MINUTES)
                if (
                    user.failed_window_started_at is None
                    or (now - normalize_utc_naive(user.failed_window_started_at)) > window_delta
                ):
                    new_count = 1
                    window_start = now
                else:
                    new_count = (user.failed_login_count or 0) + 1
                    window_start = normalize_utc_naive(user.failed_window_started_at)

                locked_until_val: Optional[datetime] = None
                if new_count >= settings.AUTH_MAX_FAILED_ATTEMPTS:
                    locked_until_val = now + timedelta(minutes=settings.AUTH_LOCKOUT_DURATION_MINUTES)

                self.user_repo.save_lockout_state(
                    user,
                    failed_login_count=new_count,
                    failed_window_started_at=window_start,
                    locked_until=locked_until_val,
                )
                logger.warning(
                    "Invalid password for user '%s' (failed_count=%s).",
                    user.username,
                    new_count,
                )
                self.audit_repo.record_event(
                    username_input=audit_username,
                    user_id=user.id,
                    event_type=AuthEventType.LOGIN_FAILED_BAD_CREDENTIALS,
                    created_at=now,
                    client_ip=client_ip,
                    user_agent=user_agent,
                    detail=f"Failed attempt {new_count}/{settings.AUTH_MAX_FAILED_ATTEMPTS}",
                )
                raise InvalidCredentialsError()

            # Valid credentials: reset brute-force counters and issue server-side session
            self.user_repo.reset_lockout_state(user)
            raw_token = secrets.token_urlsafe(32)
            token_hash = hash_session_token(raw_token)
            idle_expires_at = now + timedelta(minutes=settings.SESSION_IDLE_TIMEOUT_MINUTES)

            self.session_repo.create_session(
                session_token_hash=token_hash,
                user_id=user.id,
                user_session_version=user.session_version or 1,
                now=now,
                expires_at=idle_expires_at,
                client_ip=client_ip,
                user_agent=user_agent,
            )

            self.audit_repo.record_event(
                username_input=audit_username,
                user_id=user.id,
                event_type=AuthEventType.LOGIN_SUCCESS,
                created_at=now,
                client_ip=client_ip,
                user_agent=user_agent,
                detail=f"Session issued for role {user.role}",
            )
            logger.info("User '%s' authenticated successfully with role '%s'.", user.username, user.role)

            roles = self.user_repo.get_roles_for_user(user)
            return AuthLoginResult(
                user=UserSession(
                    id=user.id,
                    username=user.username,
                    full_name=user.full_name,
                    role=roles[0] if roles else user.role,
                    roles=roles,
                    must_change_password=bool(getattr(user, "must_change_password", False)),
                ),
                session_token=raw_token,
            )

    def authenticate(self, username: str, password: str) -> Optional[UserSession]:
        """Backward-compatible helper returning UserSession on success, or None on rejection/lockout."""
        try:
            return self.login_with_session(username, password).user
        except (InvalidCredentialsError, AccountLockedOutError):
            return None

    def validate_and_touch_session(
        self,
        raw_session_token: Optional[str],
        *,
        cached_role: Optional[str] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        now_override: Optional[datetime] = None,
    ) -> SessionValidationResult:
        """
        Validate server-side session existence, 30-min sliding idle deadline,
        live User.is_active & User.session_version, and synchronize live User.role (NEG-22).
        """
        if not raw_session_token:
            return SessionValidationResult(user=None, expired=False)

        now = normalize_utc_naive(now_override or utcnow_naive())
        token_hash = hash_session_token(raw_session_token)
        auth_sess = self.session_repo.get_by_token_hash(token_hash)

        if not auth_sess or auth_sess.revoked_at is not None:
            return SessionValidationResult(user=None, expired=False)

        idle_limit = timedelta(minutes=settings.SESSION_IDLE_TIMEOUT_MINUTES)
        last_activity = normalize_utc_naive(auth_sess.last_activity_at)
        if (now - last_activity) > idle_limit:
            self.session_repo.revoke_session(auth_sess, now=now, reason="IDLE_TIMEOUT")
            user = self.user_repo.get_by_id(auth_sess.user_id)
            self.audit_repo.record_event(
                username_input=user.username if user else f"user:{auth_sess.user_id}",
                user_id=auth_sess.user_id,
                event_type=AuthEventType.SESSION_EXPIRED_IDLE,
                created_at=now,
                client_ip=client_ip,
                user_agent=user_agent,
                detail="Session expired after idle timeout",
            )
            logger.info("Session expired due to idle timeout for user_id=%s.", auth_sess.user_id)
            return SessionValidationResult(user=None, expired=True)

        user = self.user_repo.get_by_id(auth_sess.user_id)
        if user is not None:
            self.db.refresh(user)

        if not user or not user.is_active:
            self.session_repo.revoke_session(auth_sess, now=now, reason="ACCOUNT_LOCKED")
            self.audit_repo.record_event(
                username_input=user.username if user else f"user:{auth_sess.user_id}",
                user_id=auth_sess.user_id,
                event_type=AuthEventType.SESSION_REVOKED_ACCOUNT_LOCKED,
                created_at=now,
                client_ip=client_ip,
                user_agent=user_agent,
                detail="Session revoked immediately on locked/inactive account",
            )
            logger.warning("Session invalidated immediately: account locked/inactive (user_id=%s).", auth_sess.user_id)
            return SessionValidationResult(user=None, expired=False)

        if (user.session_version or 1) != auth_sess.user_session_version:
            self.session_repo.revoke_session(auth_sess, now=now, reason="SESSION_VERSION_REVOKED")
            self.audit_repo.record_event(
                username_input=user.username,
                user_id=user.id,
                event_type=AuthEventType.SESSION_REVOKED_VERSION_MISMATCH,
                created_at=now,
                client_ip=client_ip,
                user_agent=user_agent,
                detail="Session revoked due to credential/session_version update",
            )
            logger.warning("Session invalidated immediately due to session_version mismatch for '%s'.", user.username)
            return SessionValidationResult(user=None, expired=False)

        if cached_role and cached_role != user.role:
            self.audit_repo.record_event(
                username_input=user.username,
                user_id=user.id,
                event_type=AuthEventType.SESSION_ROLE_SYNCED,
                created_at=now,
                client_ip=client_ip,
                user_agent=user_agent,
                detail=f"Live role synchronized ({cached_role} -> {user.role})",
            )
            logger.info("Live role synchronized for '%s': %s -> %s", user.username, cached_role, user.role)

        self.session_repo.touch_activity(
            auth_sess,
            now=now,
            expires_at=now + idle_limit,
        )

        roles = self.user_repo.get_roles_for_user(user)
        return SessionValidationResult(
            user=UserSession(
                id=user.id,
                username=user.username,
                full_name=user.full_name,
                role=roles[0] if roles else user.role,
                roles=roles,
                must_change_password=bool(getattr(user, "must_change_password", False)),
            ),
            expired=False,
        )

    def logout_session(
        self,
        raw_session_token: Optional[str],
        *,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        now_override: Optional[datetime] = None,
    ) -> None:
        """Revoke active server-side session immediately upon user logout."""
        if not raw_session_token:
            return
        now = normalize_utc_naive(now_override or utcnow_naive())
        token_hash = hash_session_token(raw_session_token)
        auth_sess = self.session_repo.get_active_by_token_hash(token_hash)
        if not auth_sess:
            return
        self.session_repo.revoke_session(auth_sess, now=now, reason="LOGOUT")
        user = self.user_repo.get_by_id(auth_sess.user_id)
        self.audit_repo.record_event(
            username_input=user.username if user else f"user:{auth_sess.user_id}",
            user_id=auth_sess.user_id,
            event_type=AuthEventType.LOGOUT,
            created_at=now,
            client_ip=client_ip,
            user_agent=user_agent,
            detail="User logged out; server session revoked",
        )
        logger.info("User '%s' logged out; server session revoked.", user.username if user else auth_sess.user_id)

    def change_own_password(
        self,
        *,
        user_id: int,
        current_password: str,
        new_password: str,
        confirm_password: str,
    ) -> User:
        """Allow an authenticated user to change their own password (clears must_change_password)."""
        from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError

        user = self.user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise EntityNotFoundError("Tài khoản không tồn tại hoặc đang bị khóa.")
        if not verify_password(current_password, user.password_hash):
            raise BusinessRuleViolationError("Mật khẩu hiện tại không chính xác.")
        if not new_password or not new_password.strip() or len(new_password) < 8:
            raise BusinessRuleViolationError("Mật khẩu mới phải có ít nhất 8 ký tự.")
        if new_password != confirm_password:
            raise BusinessRuleViolationError("Xác nhận mật khẩu mới không khớp.")
        if verify_password(new_password, user.password_hash):
            raise BusinessRuleViolationError("Mật khẩu mới không được trùng với mật khẩu hiện tại.")

        was_forced = bool(getattr(user, "must_change_password", False))
        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        self.db.add(user)
        self.account_audit_repo.add_log(
            target_user_id=user.id,
            actor_user_id=user.id,
            action=AccountAuditAction.PASSWORD_CHANGED.value,
            before_value="must_change_password=true" if was_forced else "must_change_password=false",
            after_value="must_change_password=false",
            reason="Người dùng đổi mật khẩu",
        )
        self.db.commit()
        self.db.refresh(user)
        logger.info("User '%s' changed own password.", user.username)
        return user
