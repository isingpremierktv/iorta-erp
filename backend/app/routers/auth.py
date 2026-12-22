"""Login and logout, with the punch-in rule.

Rules (decided by Mel, 2026-12-22):
1. Password (or PIN) must match an active user.
2. If the branch setting login.require_punch_in is on (default) and the
   user has no 'login.skip_punch_check' permission, the employee must
   have a valid punch-in at this branch in the last 16 hours, with no
   punch-out after it.
3. Only one open login per user. A second login is refused until the
   first is logged out, locked by idle time, or ended by a manager.
"""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..ids import uuid7
from ..models import LoginSession, Punch, Terminal, User
from ..security import CurrentUser, current_user, make_token, permissions_of, verify_secret
from ..settings_service import get_bool
from ..timeutil import now_local

router = APIRouter(prefix="/auth", tags=["auth"])

PUNCH_WINDOW = timedelta(hours=16)


class LoginIn(BaseModel):
    username: str
    terminal_id: int
    password: str | None = None
    pin: str | None = None


class LoginOut(BaseModel):
    token: str
    display_name: str
    must_change_password: bool
    permissions: list[str]


def find_open_punch_in(db: Session, employee_id: int, branch_id: int):
    """The latest valid punch at this branch within the window, if it is an 'in'."""
    since = now_local() - PUNCH_WINDOW
    last = db.execute(
        select(Punch)
        .where(Punch.employee_id == employee_id, Punch.branch_id == branch_id)
        .where(Punch.status == "valid", Punch.punch_at >= since)
        .order_by(Punch.punch_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if last is not None and last.punch_type in ("in", "break_in", "unknown"):
        return last
    return None


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    bad = HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if user is None or not user.active:
        raise bad
    if body.password is not None:
        ok, method = verify_secret(user.password_hash, body.password), "password"
    elif body.pin is not None:
        ok, method = verify_secret(user.pin_hash, body.pin), "pin"
    else:
        ok, method = False, ""
    if not ok:
        raise bad

    terminal = db.get(Terminal, body.terminal_id)
    if terminal is None or not terminal.active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown or inactive terminal")
    branch_id = terminal.branch_id
    perms = permissions_of(db, user.id, branch_id)

    punch = None
    if get_bool(db, "login.require_punch_in", branch_id, True) and "login.skip_punch_check" not in perms:
        if user.employee_id is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is not linked to an employee")
        punch = find_open_punch_in(db, user.employee_id, branch_id)
        if punch is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Please punch in on the DTR first")

    now = now_local()
    session = LoginSession(
        id=uuid7(), user_id=user.id, terminal_id=terminal.id, branch_id=branch_id,
        punch_id=punch.id if punch else None, login_method=method,
        started_at=now, last_seen_at=now,
    )
    db.add(session)
    user.last_login_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This account is already logged in on another screen")

    return LoginOut(
        token=make_token(user.id, str(session.id)),
        display_name=user.display_name,
        must_change_password=user.must_change_pw,
        permissions=sorted(perms),
    )


@router.post("/logout", status_code=204)
def logout(me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    session = db.get(LoginSession, me.session.id)
    session.ended_at, session.end_reason = now_local(), "logout"
    db.commit()


@router.get("/me")
def who_am_i(me: CurrentUser = Depends(current_user)):
    return {
        "user_id": me.user.id,
        "display_name": me.user.display_name,
        "branch_id": me.session.branch_id,
        "terminal_id": me.session.terminal_id,
        "permissions": sorted(me.permissions),
    }
