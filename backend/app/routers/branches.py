"""Branches and their settings."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Branch, Setting
from ..security import CurrentUser, current_user
from ..settings_service import get_setting

router = APIRouter(prefix="/branches", tags=["branches"])


class BranchIn(BaseModel):
    company_id: int
    code: str
    name: str
    is_head_office: bool = False


class BranchOut(BranchIn):
    id: int
    active: bool


class SettingIn(BaseModel):
    value: str
    value_type: str = "text"
    description: str | None = None


@router.get("", response_model=list[BranchOut])
def list_branches(me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return db.execute(select(Branch).order_by(Branch.code)).scalars().all()


@router.post("", response_model=BranchOut, status_code=201)
def create_branch(body: BranchIn, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("branches.manage")
    branch = Branch(**body.model_dump())
    db.add(branch)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Unknown company, or branch code already used")
    db.refresh(branch)
    return branch


@router.get("/{branch_id}/settings/{key}")
def read_setting(branch_id: int, key: str, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    value = get_setting(db, key, branch_id)
    if value is None:
        raise HTTPException(404, "Setting not found")
    return {"branch_id": branch_id, "key": key, "value": value}


@router.put("/{branch_id}/settings/{key}")
def write_setting(branch_id: int, key: str, body: SettingIn,
                  me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("settings.manage")
    row = db.execute(
        select(Setting).where(Setting.branch_id == branch_id, Setting.setting_key == key)
    ).scalar_one_or_none()
    if row is None:
        row = Setting(branch_id=branch_id, setting_key=key, value=body.value,
                      value_type=body.value_type, description=body.description)
        db.add(row)
    else:
        row.value, row.value_type = body.value, body.value_type
    db.commit()
    return {"branch_id": branch_id, "key": key, "value": body.value}
