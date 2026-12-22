"""Settings as data (org_setting): a branch value overrides the company-wide value.

VB6 comparison: replaces constants compiled into each branch's own build.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Setting


def get_setting(db: Session, key: str, branch_id: int | None) -> str | None:
    rows = db.execute(
        select(Setting).where(Setting.setting_key == key)
        .where((Setting.branch_id.is_(None)) | (Setting.branch_id == branch_id))
    ).scalars().all()
    branch_row = next((r for r in rows if r.branch_id is not None), None)
    company_row = next((r for r in rows if r.branch_id is None), None)
    row = branch_row or company_row
    return row.value if row else None


def get_bool(db: Session, key: str, branch_id: int | None, default: bool) -> bool:
    value = get_setting(db, key, branch_id)
    return default if value is None else value.strip().lower() in ("1", "true", "yes", "on")
