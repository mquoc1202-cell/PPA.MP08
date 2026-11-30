from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session
from src.models.auth_session import UserAuthSession
from src.repositories.base import BaseRepository


class AuthSessionRepository(BaseRepository[UserAuthSession]):
    """Repository managing server-side authenticated sessions (user_auth_sessions)."""

    def __init__(self, db: Session):
        super().__init__(UserAuthSession, db)

    def create_session(
        self,
        *,
        session_token_hash: str,
        user_id: int,
        user_session_version: int,
        now: datetime,
        expires_at: datetime,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> UserAuthSession:
        entity = UserAuthSession(
            session_token_hash=session_token_hash,
            user_id=user_id,
            user_session_version=user_session_version,
            client_ip=(client_ip or "")[:64] or None,
            user_agent=(user_agent or "")[:255] or None,
            created_at=now,
            last_activity_at=now,
            expires_at=expires_at,
        )
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def get_by_token_hash(self, session_token_hash: str) -> Optional[UserAuthSession]:
        return (
            self.db.query(UserAuthSession)
            .filter(UserAuthSession.session_token_hash == session_token_hash)
            .first()
        )

    def get_active_by_token_hash(self, session_token_hash: str) -> Optional[UserAuthSession]:
        return (
            self.db.query(UserAuthSession)
            .filter(
                UserAuthSession.session_token_hash == session_token_hash,
                UserAuthSession.revoked_at.is_(None),
            )
            .first()
        )

    def touch_activity(
        self,
        session_obj: UserAuthSession,
        *,
        now: datetime,
        expires_at: datetime,
    ) -> UserAuthSession:
        session_obj.last_activity_at = now
        session_obj.expires_at = expires_at
        self.db.add(session_obj)
        self.db.commit()
        return session_obj

    def revoke_session(
        self,
        session_obj: UserAuthSession,
        *,
        now: datetime,
        reason: str,
    ) -> UserAuthSession:
        if session_obj.revoked_at is None:
            session_obj.revoked_at = now
            session_obj.revocation_reason = reason[:50]
            self.db.add(session_obj)
            self.db.commit()
        return session_obj

    def revoke_all_for_user(
        self,
        user_id: int,
        *,
        now: datetime,
        reason: str,
    ) -> int:
        updated = (
            self.db.query(UserAuthSession)
            .filter(
                UserAuthSession.user_id == user_id,
                UserAuthSession.revoked_at.is_(None),
            )
            .update(
                {
                    "revoked_at": now,
                    "revocation_reason": reason[:50],
                },
                synchronize_session=False,
            )
        )
        self.db.commit()
        return int(updated or 0)
