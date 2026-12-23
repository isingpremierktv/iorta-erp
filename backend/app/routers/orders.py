"""Orders, payments and shifts."""
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..pos import order_service as svc
from ..pos.room_service import PosError
from ..security import CurrentUser, current_user

router = APIRouter(tags=["orders"])


def _run(fn, db):
    try:
        return fn()
    except PosError as e:
        db.rollback()
        raise HTTPException(e.status, str(e))


class ShiftOpenIn(BaseModel):
    opening_float: Decimal = Decimal("0")


class Declared(BaseModel):
    method_code: str
    amount: Decimal
    count: int | None = None


class OrderIn(BaseModel):
    order_type: str = Field(pattern="^(room|walk_in|take_out|staff_meal|complimentary)$")
    room_session_id: uuid.UUID | None = None
    pax: int | None = None
    staff_employee_id: int | None = None
    settlement: str | None = Field(default=None, pattern="^(free_meal|salary_deduction|sale)$")
    comp_reason: str | None = Field(default=None, pattern="^(owner|promo|service_recovery|vip|marketing|other)$")


class LineIn(BaseModel):
    item_id: int
    qty: Decimal = Decimal("1")
    notes: str | None = None


class PaymentIn(BaseModel):
    method_code: str
    amount: Decimal
    tendered: Decimal | None = None
    reference_no: str | None = None


@router.post("/shifts/open", status_code=201)
def open_shift(body: ShiftOpenIn, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    sid = _run(lambda: svc.open_shift(db, terminal_id=me.session.terminal_id, branch_id=me.session.branch_id,
                                      user_id=me.user.id, opening_float=body.opening_float), db)
    return {"shift_id": str(sid)}


@router.post("/shifts/{shift_id}/remittance")
def declare(shift_id: uuid.UUID, body: list[Declared], me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    return _run(lambda: svc.declare_remittance(db, shift_id=shift_id, user_id=me.user.id,
                                               declared=[d.model_dump() for d in body]), db)


@router.get("/shifts/{shift_id}/remittance")
def remittance(shift_id: uuid.UUID, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return svc.remittance_report(db, shift_id)


@router.post("/shifts/{shift_id}/close", status_code=204)
def close(shift_id: uuid.UUID, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    _run(lambda: svc.close_shift(db, shift_id=shift_id, user_id=me.user.id), db)


@router.post("/orders", status_code=201)
def create_order(body: OrderIn, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    approved_by = None
    if body.order_type == "complimentary":
        me.require("pos.discount")  # a manager-level permission approves comps
        approved_by = me.user.id
    oid = _run(lambda: svc.create_order(db, branch_id=me.session.branch_id, terminal_id=me.session.terminal_id,
                                        user_id=me.user.id, order_type=body.order_type,
                                        room_session_id=body.room_session_id, pax=body.pax,
                                        staff_employee_id=body.staff_employee_id, settlement=body.settlement,
                                        comp_reason=body.comp_reason, approved_by=approved_by), db)
    return {"order_id": str(oid)}


@router.post("/orders/{order_id}/lines", status_code=201)
def add_line(order_id: uuid.UUID, body: LineIn, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    _run(lambda: svc.add_line(db, order_id=order_id, item_id=body.item_id, qty=body.qty, user_id=me.user.id,
                              notes=body.notes), db)
    return svc.order_summary(db, order_id)


@router.get("/orders/{order_id}")
def get_order(order_id: uuid.UUID, me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return _run(lambda: svc.order_summary(db, order_id), db)


@router.post("/orders/{order_id}/payments")
def pay(order_id: uuid.UUID, body: list[PaymentIn], me: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    me.require("pos.sell")
    return _run(lambda: svc.pay(db, order_id=order_id, terminal_id=me.session.terminal_id, user_id=me.user.id,
                                payments=[p.model_dump() for p in body]), db)
