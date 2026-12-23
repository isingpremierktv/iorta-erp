"""Room board actions: check-in, bill preview, check-out."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..pos import room_service as svc
from ..rates.engine import NoRuleError
from ..security import CurrentUser, current_user

router = APIRouter(tags=["rooms"])


class CheckInIn(BaseModel):
    pax: int | None = None
    reservation_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    party_type: str | None = None


def _run(fn, db):
    try:
        return fn()
    except svc.PosError as e:
        db.rollback()
        raise HTTPException(e.status, str(e))
    except NoRuleError as e:
        db.rollback()
        raise HTTPException(409, f"Rate plan has a gap: {e}")


@router.post("/rooms/{room_id}/check-in", status_code=201)
def check_in(room_id: int, body: CheckInIn, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    sid = _run(lambda: svc.check_in(db, room_id=room_id, user_id=me.user.id, terminal_id=me.session.terminal_id,
                                    pax=body.pax, reservation_id=body.reservation_id, customer_id=body.customer_id,
                                    party_type=body.party_type), db)
    return {"session_id": str(sid)}


@router.get("/room-sessions/{session_id}/bill")
def bill_preview(session_id: uuid.UUID, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    bill = _run(lambda: svc.preview_bill(db, session_id), db)
    return {"lines": [l.__dict__ for l in bill.lines], "total": bill.total,
            "consumable_required": bill.consumable_required, "consumable_spent": bill.consumable_spent}


@router.post("/room-sessions/{session_id}/check-out")
def check_out(session_id: uuid.UUID, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    return _run(lambda: svc.check_out(db, session_id=session_id, user_id=me.user.id,
                                      terminal_id=me.session.terminal_id), db)
