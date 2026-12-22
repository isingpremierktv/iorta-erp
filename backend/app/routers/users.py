"""User accounts."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Role, User, UserRole
from ..security import CurrentUser, current_user, hash_secret

router = APIRouter(prefix="/users", tags=["users"])


class UserIn(BaseModel):
    username: str
    display_name: str
    password: str = Field(min_length=8)
    pin: str | None = Field(default=None, min_length=4, max_length=8)
    employee_id: int | None = None
    role_codes: list[str] = []
    branch_id: int | None = None  # roles apply to this branch only; empty = all branches


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    employee_id: int | None
    active: bool


@router.get("", response_model=list[UserOut])
def list_users(me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("users.manage")
    return db.execute(select(User).order_by(User.username)).scalars().all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserIn, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("users.manage")
    user = User(
        username=body.username, display_name=body.display_name,
        password_hash=hash_secret(body.password),
        pin_hash=hash_secret(body.pin) if body.pin else None,
        employee_id=body.employee_id, must_change_pw=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username already taken")
    for code in body.role_codes:
        role = db.execute(select(Role).where(Role.code == code)).scalar_one_or_none()
        if role is None:
            db.rollback()
            raise HTTPException(400, f"Unknown role: {code}")
        db.add(UserRole(user_id=user.id, role_id=role.id, branch_id=body.branch_id))
    db.commit()
    return user
