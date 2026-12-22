"""Passwords, tokens and permission checks."""
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import LoginSession, RolePermission, User, UserRole
from .settings_service import get_setting
from .timeutil import now_local

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)


def hash_secret(plain: str) -> str:
    """One-way hash (Argon2id). Unlike the old system, it cannot be decrypted."""
    return _hasher.hash(plain)


def verify_secret(stored_hash: str | None, plain: str) -> bool:
    if not stored_hash:
        return False
    try:
        return _hasher.verify(stored_hash, plain)
    except (VerifyMismatchError, InvalidHashError):
        return False


def make_token(user_id: int, session_id: str) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_hours)
    return jwt.encode({"sub": str(user_id), "sid": session_id, "exp": expires}, settings.jwt_secret, algorithm="HS256")


def permissions_of(db: Session, user_id: int, branch_id: int | None) -> set[str]:
    """Permissions from roles given for all branches (branch_id NULL) or for this branch."""
    rows = db.execute(
        select(RolePermission.permission_code)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user_id)
        .where((UserRole.branch_id.is_(None)) | (UserRole.branch_id == branch_id))
    ).scalars()
    return set(rows)


class CurrentUser:
    def __init__(self, user: User, session: LoginSession, permissions: set[str]):
        self.user = user
        self.session = session
        self.permissions = permissions

    def require(self, code: str) -> None:
        if code not in self.permissions:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {code}")


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> CurrentUser:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")
    try:
        claims = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login expired or invalid")

    session = db.get(LoginSession, _as_uuid(claims["sid"]))
    if session is None or session.ended_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended")

    now = now_local()
    idle = int(get_setting(db, "login.idle_minutes", session.branch_id) or settings.default_idle_minutes)
    if now - session.last_seen_at > timedelta(minutes=idle):
        session.ended_at, session.end_reason = now, "idle_lock"
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Screen locked after idle time; log in again")

    session.last_seen_at = now
    db.commit()
    user = db.get(User, session.user_id)
    return CurrentUser(user, session, permissions_of(db, user.id, session.branch_id))


def _as_uuid(value: str):
    import uuid
    return uuid.UUID(value)
