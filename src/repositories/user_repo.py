from datetime import datetime
from typing import Optional, List, Dict
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from src.models.user import User
from src.models.user_role_assignment import UserRoleAssignment
from src.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository handling User queries, lockout state, and session version persistence."""

    def __init__(self, db: Session):
        super().__init__(User, db)

    @staticmethod
    def normalize_username(username: str) -> str:
        return (username or "").strip().lower()

    def get_by_username(self, username: str) -> Optional[User]:
        """Lookup active or inactive user by case-insensitive stripped username."""
        return self.get_by_normalized_username(username)

    def get_by_normalized_username(self, username: str) -> Optional[User]:
        """Lookup user by normalized lowercase/trimmed username."""
        norm = self.normalize_username(username)
        if not norm:
            return None
        return (
            self.db.query(User)
            .filter(func.lower(User.username) == norm)
            .first()
        )

    def get_active_by_username(self, username: str) -> Optional[User]:
        """Lookup user by normalized username only if account is active."""
        norm = self.normalize_username(username)
        if not norm:
            return None
        return (
            self.db.query(User)
            .filter(func.lower(User.username) == norm, User.is_active.is_(True))
            .first()
        )

    def list_active_by_role(self, role: str) -> List[User]:
        """List all ACTIVE users holding the given role (primary or secondary assignment)."""
        assigned_user_ids = (
            self.db.query(UserRoleAssignment.user_id)
            .filter(UserRoleAssignment.role == role)
        )
        return (
            self.db.query(User)
            .filter(
                User.is_active.is_(True),
                or_(User.role == role, User.id.in_(assigned_user_ids)),
            )
            .order_by(User.full_name.asc(), User.username.asc())
            .all()
        )

    def get_active_by_id_and_role(self, user_id: int, role: str) -> Optional[User]:
        """Fetch an ACTIVE user with the required role for assignment validation."""
        assigned_user_ids = (
            self.db.query(UserRoleAssignment.user_id)
            .filter(UserRoleAssignment.user_id == user_id, UserRoleAssignment.role == role)
        )
        return (
            self.db.query(User)
            .filter(
                User.id == user_id,
                User.is_active.is_(True),
                or_(User.role == role, User.id.in_(assigned_user_ids)),
            )
            .first()
        )

    def get_roles_for_user(self, user: User) -> List[str]:
        """Return effective ordered list of role codes for a user (falls back to user.role)."""
        rows = (
            self.db.query(UserRoleAssignment.role)
            .filter(UserRoleAssignment.user_id == user.id)
            .order_by(UserRoleAssignment.id.asc())
            .all()
        )
        assigned = [r[0] for r in rows]
        if assigned:
            return assigned
        return [user.role] if user.role else []

    def get_roles_map_for_users(self, users: List[User]) -> Dict[int, List[str]]:
        """Batch fetch role lists for a list of User records."""
        if not users:
            return {}
        user_ids = [u.id for u in users]
        rows = (
            self.db.query(UserRoleAssignment.user_id, UserRoleAssignment.role)
            .filter(UserRoleAssignment.user_id.in_(user_ids))
            .order_by(UserRoleAssignment.id.asc())
            .all()
        )
        mapping: Dict[int, List[str]] = {u.id: [] for u in users}
        for uid, role in rows:
            mapping.setdefault(uid, []).append(role)
        for u in users:
            if not mapping.get(u.id) and u.role:
                mapping[u.id] = [u.role]
        return mapping

    def set_roles_for_user(
        self,
        user: User,
        roles: List[str],
        *,
        assigned_by_user_id: Optional[int] = None,
    ) -> List[str]:
        """Replace user_role_assignments and sync primary User.role without committing."""
        self.db.query(UserRoleAssignment).filter(
            UserRoleAssignment.user_id == user.id
        ).delete(synchronize_session=False)
        for role_code in roles:
            self.db.add(
                UserRoleAssignment(
                    user_id=user.id,
                    role=role_code,
                    assigned_by_user_id=assigned_by_user_id,
                )
            )
        user.role = roles[0]
        self.db.add(user)
        return roles

    def count_active_users_with_role(self, role: str, *, exclude_user_id: Optional[int] = None) -> int:
        """Count ACTIVE users holding a given role (either via assignment table or legacy User.role)."""
        assigned_ids = {
            r[0]
            for r in self.db.query(UserRoleAssignment.user_id)
            .filter(UserRoleAssignment.role == role)
            .all()
        }
        q = self.db.query(User).filter(User.is_active.is_(True))
        if exclude_user_id is not None:
            q = q.filter(User.id != exclude_user_id)
        if assigned_ids:
            q = q.filter(
                or_(
                    User.id.in_(assigned_ids),
                    (User.role == role) & (~User.id.in_(
                        self.db.query(UserRoleAssignment.user_id).distinct()
                    )),
                )
            )
        else:
            q = q.filter(User.role == role)
        return q.count()

    def list_filtered(
        self,
        *,
        search: Optional[str] = None,
        role: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[User]:
        """List users filtered by search keyword, role, and status (ACTIVE/LOCKED)."""
        q = self.db.query(User)
        if search:
            kw = f"%{search.strip().lower()}%"
            q = q.filter(
                or_(
                    func.lower(User.username).like(kw),
                    func.lower(User.full_name).like(kw),
                )
            )
        if status:
            st = status.strip().upper()
            if st == "ACTIVE":
                q = q.filter(User.is_active.is_(True))
            elif st == "LOCKED":
                q = q.filter(User.is_active.is_(False))
        if role:
            role_code = role.strip().upper()
            assigned_ids = self.db.query(UserRoleAssignment.user_id).filter(
                UserRoleAssignment.role == role_code
            )
            has_any_assignment = self.db.query(UserRoleAssignment.user_id).distinct()
            q = q.filter(
                or_(
                    User.id.in_(assigned_ids),
                    (User.role == role_code) & (~User.id.in_(has_any_assignment)),
                )
            )
        return q.order_by(User.id.asc()).all()

    def save_lockout_state(
        self,
        user: User,
        *,
        failed_login_count: int,
        failed_window_started_at: Optional[datetime],
        locked_until: Optional[datetime],
    ) -> User:
        """Persist updated brute-force counter & lockout timestamps atomically."""
        user.failed_login_count = failed_login_count
        user.failed_window_started_at = failed_window_started_at
        user.locked_until = locked_until
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def reset_lockout_state(self, user: User) -> User:
        """Clear failed login counters and temporary lockout deadline."""
        if (
            user.failed_login_count == 0
            and user.failed_window_started_at is None
            and user.locked_until is None
        ):
            return user
        return self.save_lockout_state(
            user,
            failed_login_count=0,
            failed_window_started_at=None,
            locked_until=None,
        )

    def bump_session_version(self, user: User) -> User:
        """Increment user.session_version to revoke all active server sessions."""
        user.session_version = (user.session_version or 1) + 1
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
