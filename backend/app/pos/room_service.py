"""Room check-in and check-out.

Written as plain parameterized SQL so it reads like the VB6 recordset
code you know, but every value is passed as a parameter (never joined
into the SQL string), which closes the door on SQL injection.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ids import uuid7
from ..rates.engine import Bill, Rule, Visit, compute_bill
from ..settings_service import get_setting
from ..timeutil import now_local


class PosError(Exception):
    """A business-rule refusal, shown to the cashier as is."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _as_time(v) -> time:
    if isinstance(v, time):
        return v
    secs = int(v.total_seconds())  # MariaDB TIME arrives as timedelta
    return time(secs // 3600 % 24, secs // 60 % 60)


def _day_start(db: Session, branch_id: int) -> time:
    row = db.execute(text("SELECT business_day_start FROM org_branch WHERE id=:b"), {"b": branch_id}).scalar()
    return _as_time(row) if row is not None else time(6, 0)


def business_date_now(db: Session, branch_id: int) -> date:
    now = now_local()
    start = datetime.combine(now.date(), _day_start(db, branch_id))
    return now.date() if now >= start else now.date() - timedelta(days=1)


def active_plan_id(db: Session, branch_id: int, on: date) -> int:
    plan = db.execute(text("""
        SELECT p.id FROM rate_plan p JOIN rate_plan_branch pb ON pb.rate_plan_id = p.id
         WHERE pb.branch_id = :b AND p.status = 'active'
           AND p.effective_from <= :d AND (p.effective_to IS NULL OR p.effective_to >= :d)
         ORDER BY p.effective_from DESC, p.version_no DESC LIMIT 1"""), {"b": branch_id, "d": on}).scalar()
    if plan is None:
        raise PosError("No active rate plan for this branch")
    return plan


def load_rules(db: Session, plan_id: int) -> list[Rule]:
    rows = db.execute(text("SELECT * FROM rate_rule WHERE rate_plan_id=:p AND active=TRUE"), {"p": plan_id}).mappings().all()
    ladders: dict[int, dict[int, Decimal]] = {}
    for lr in db.execute(text("""SELECT l.* FROM rate_rule_ladder l JOIN rate_rule r ON r.id = l.rule_id
                                 WHERE r.rate_plan_id = :p"""), {"p": plan_id}).mappings():
        ladders.setdefault(lr["rule_id"], {})[lr["from_hour"]] = lr["price_per_hour"]
    rules = []
    for r in rows:
        weekdays = r["weekdays"]
        weekdays = frozenset(weekdays if isinstance(weekdays, set) else str(weekdays).split(","))
        rules.append(Rule(
            id=r["id"], name=r["name"], priority=r["priority"], room_type_id=r["room_type_id"], room_id=r["room_id"],
            weekdays=weekdays, date_from=r["date_from"], date_to=r["date_to"], holiday_mode=r["holiday_mode"],
            band_start=_as_time(r["band_start"]), band_end=_as_time(r["band_end"]),
            charge_mode=r["charge_mode"], block_minutes=r["block_minutes"], price_per_block=r["price_per_block"],
            price_per_minute=r["price_per_minute"], rounding=r["rounding"], grace_minutes=r["grace_minutes"],
            min_charge_minutes=r["min_charge_minutes"], min_charge_amount=r["min_charge_amount"],
            consumable_per_hour=r["consumable_per_hour"], consumable_basis=r["consumable_basis"],
            min_persons=r["min_persons"], hour_count_mode=r["hour_count_mode"],
            hour_grace_minutes=r["hour_grace_minutes"], fixed_room_fee=r["fixed_room_fee"],
            discount_pct=r["discount_pct"], ladder=ladders.get(r["id"], {}),
        ))
    return rules


def holidays_for(db: Session, branch_id: int, start: date, end: date) -> set[date]:
    rows = db.execute(text("""SELECT holiday_date FROM org_holiday
                               WHERE holiday_date BETWEEN :s AND :e AND (branch_id IS NULL OR branch_id = :b)
                                 AND holiday_type <> 'special_working'"""),
                      {"s": start - timedelta(days=1), "e": end + timedelta(days=1), "b": branch_id}).scalars()
    return set(rows)


def open_shift_id(db: Session, terminal_id: int):
    shift = db.execute(text("SELECT id FROM pos_shift WHERE terminal_id=:t AND status='open' ORDER BY opened_at DESC LIMIT 1"),
                       {"t": terminal_id}).scalar()
    if shift is None:
        raise PosError("Open a shift on this terminal first")
    return shift


def check_in(db: Session, *, room_id: int, user_id: int, terminal_id: int, pax: int | None,
             reservation_id=None, customer_id=None, party_type: str | None = None):
    room = db.execute(text("SELECT r.*, s.status AS room_state FROM room r LEFT JOIN room_status s ON s.room_id = r.id WHERE r.id=:r"),
                      {"r": room_id}).mappings().first()
    if room is None or not room["active"]:
        raise PosError("Unknown room", 404)
    state = room["room_state"] or "available"
    if state not in ("available", "reserved"):
        raise PosError(f"Room is {state.replace('_', ' ')}", 409)

    branch_id = room["branch_id"]
    bdate = business_date_now(db, branch_id)
    if reservation_id is not None:
        resv = db.execute(text("SELECT * FROM room_reservation WHERE id=:id FOR UPDATE"), {"id": reservation_id}).mappings().first()
        if resv is None or resv["branch_id"] != branch_id or resv["status"] not in ("pending", "confirmed"):
            raise PosError("Reservation not found or not open", 409)
        customer_id = customer_id or resv["customer_id"]
        pax = pax or resv["pax"]

    session_id = uuid7()
    now = now_local()
    db.execute(text("""INSERT INTO room_session (id, branch_id, room_id, business_date, shift_id, customer_id, pax,
                         check_in_source, party_type, rate_plan_id, checked_in_at, checked_in_by)
                       VALUES (:id, :b, :r, :d, :shift, :c, :pax, :src, :pt, :plan, :now, :u)"""),
               {"id": session_id, "b": branch_id, "r": room_id, "d": bdate,
                "shift": db.execute(text("SELECT id FROM pos_shift WHERE terminal_id=:t AND status='open' LIMIT 1"), {"t": terminal_id}).scalar(),
                "c": customer_id, "pax": pax, "src": "reservation" if reservation_id else "walk_in", "pt": party_type,
                "plan": active_plan_id(db, branch_id, bdate), "now": now, "u": user_id})
    db.execute(text("""INSERT INTO room_status (room_id, status, current_session_id) VALUES (:r, 'occupied', :s)
                       ON DUPLICATE KEY UPDATE status='occupied', current_session_id=:s, out_of_service_reason=NULL"""),
               {"r": room_id, "s": session_id})
    if reservation_id is not None:
        db.execute(text("UPDATE room_reservation SET status='seated', session_id=:s, room_id=:r WHERE id=:id"),
                   {"s": session_id, "r": room_id, "id": reservation_id})
        db.execute(text("""INSERT INTO room_reservation_event (id, reservation_id, from_status, to_status, changed_by)
                           VALUES (:id, :rid, :f, 'seated', :u)"""),
                   {"id": uuid7(), "rid": reservation_id, "f": resv["status"], "u": user_id})
        # The reservation's deposits follow the guest into the visit (credited on the day of use).
        db.execute(text("""UPDATE pos_deposit SET session_id=:s
                            WHERE reservation_id=:rid AND status IN ('held','partly_applied')"""),
                   {"s": session_id, "rid": reservation_id})
    db.commit()
    return session_id


def _session(db: Session, session_id):
    s = db.execute(text("""SELECT s.*, r.room_type_id FROM room_session s JOIN room r ON r.id = s.room_id
                            WHERE s.id=:id"""), {"id": session_id}).mappings().first()
    if s is None:
        raise PosError("Unknown room visit", 404)
    return s


def eligible_spend(db: Session, session_id) -> Decimal:
    value = db.execute(text("""
        SELECT COALESCE(SUM(l.line_total - l.discount_amount), 0)
          FROM pos_order_line l JOIN pos_order o ON o.id = l.order_id
         WHERE o.room_session_id = :s AND o.status <> 'voided'
           AND l.counts_toward_consumable = TRUE
           AND l.status NOT IN ('voided', 'returned', 'pending_confirm')"""), {"s": session_id}).scalar()
    return Decimal(value)


def preview_bill(db: Session, session_id, until: datetime | None = None) -> Bill:
    s = _session(db, session_id)
    end = until or s["checked_out_at"] or now_local()
    visit = Visit(check_in=s["checked_in_at"], check_out=end, room_id=s["room_id"], room_type_id=s["room_type_id"],
                  pax=s["pax"] or 1, eligible_spend=eligible_spend(db, session_id))
    return compute_bill(load_rules(db, s["rate_plan_id"]), visit,
                        holidays_for(db, s["branch_id"], s["checked_in_at"].date(), end.date()),
                        _day_start(db, s["branch_id"]))


def _room_order(db: Session, s, user_id: int, shift_id):
    order = db.execute(text("SELECT * FROM pos_order WHERE room_session_id=:s AND status <> 'voided' LIMIT 1"),
                       {"s": s["id"]}).mappings().first()
    if order:
        return order["id"]
    code = db.execute(text("SELECT code FROM org_branch WHERE id=:b"), {"b": s["branch_id"]}).scalar()
    seq = db.execute(text("SELECT COUNT(*) + 1 FROM pos_order WHERE branch_id=:b"), {"b": s["branch_id"]}).scalar()
    order_id = uuid7()
    db.execute(text("""INSERT INTO pos_order (id, branch_id, order_no, business_date, shift_id, order_type,
                         room_session_id, customer_id, pax, opened_by, opened_at)
                       VALUES (:id, :b, :no, :d, :shift, 'room', :s, :c, :pax, :u, :now)"""),
               {"id": order_id, "b": s["branch_id"], "no": f"{code}-{seq:06d}", "d": s["business_date"],
                "shift": shift_id, "s": s["id"], "c": s["customer_id"], "pax": s["pax"], "u": user_id, "now": now_local()})
    return order_id


def check_out(db: Session, *, session_id, user_id: int, terminal_id: int) -> dict:
    s = _session(db, session_id)
    if s["status"] != "open":
        raise PosError("This room visit is already closed", 409)
    shift_id = open_shift_id(db, terminal_id)
    now = now_local()
    bill = preview_bill(db, session_id, until=now)

    for i, line in enumerate(bill.lines, start=1):
        db.execute(text("""INSERT INTO room_session_charge (id, session_id, line_no, rule_id, charge_kind,
                             start_at, end_at, minutes, description, amount)
                           VALUES (:id, :s, :n, :rule, :kind, :st, :en, :m, :d, :a)"""),
                   {"id": uuid7(), "s": session_id, "n": i, "rule": line.rule_id, "kind": line.kind,
                    "st": line.start_at, "en": line.end_at, "m": line.minutes, "d": line.description, "a": line.amount})
    room_total = bill.total
    db.execute(text("""UPDATE room_session SET status='closed', checked_out_at=:now, checked_out_by=:u, time_charge=:t
                        WHERE id=:id"""), {"now": now, "u": user_id, "t": room_total, "id": session_id})

    order_id = _room_order(db, s, user_id, shift_id)
    items_total = db.execute(text("""SELECT COALESCE(SUM(line_total - discount_amount), 0) FROM pos_order_line
                                      WHERE order_id=:o AND status NOT IN ('voided','returned','pending_confirm')"""),
                             {"o": order_id}).scalar()
    grand_total = Decimal(items_total) + room_total
    db.execute(text("""UPDATE pos_order SET items_total=:i, room_total=:r, grand_total=:g, status='billed' WHERE id=:o"""),
               {"i": items_total, "r": room_total, "g": grand_total, "o": order_id})

    # Apply held deposits automatically, oldest first.
    paid = Decimal(db.execute(text("SELECT COALESCE(SUM(amount),0) FROM pos_payment WHERE order_id=:o AND status='valid'"),
                              {"o": order_id}).scalar())
    deposit_method = db.execute(text("SELECT id FROM pos_payment_method WHERE method_type='deposit' AND active=TRUE LIMIT 1")).scalar()
    applied = []
    deposits = db.execute(text("""SELECT * FROM pos_deposit WHERE session_id=:s AND status IN ('held','partly_applied')
                                   AND balance > 0 ORDER BY created_at FOR UPDATE"""), {"s": session_id}).mappings().all()
    for dep in deposits:
        due = grand_total - paid
        if due <= 0 or deposit_method is None:
            break
        use = min(Decimal(dep["balance"]), due)
        pay_id = uuid7()
        db.execute(text("""INSERT INTO pos_payment (id, order_id, shift_id, method_id, deposit_id, amount, reference_no,
                             received_by, received_at) VALUES (:id, :o, :sh, :m, :d, :a, :ref, :u, :now)"""),
                   {"id": pay_id, "o": order_id, "sh": shift_id, "m": deposit_method, "d": dep["id"], "a": use,
                    "ref": dep["deposit_no"], "u": user_id, "now": now})
        db.execute(text("""INSERT INTO pos_deposit_move (id, deposit_id, move_type, amount, shift_id, order_id, payment_id,
                             done_by, done_at, reason) VALUES (:id, :d, 'apply', :a, :sh, :o, :p, :u, :now, 'Auto-applied at check-out')"""),
                   {"id": uuid7(), "d": dep["id"], "a": use, "sh": shift_id, "o": order_id, "p": pay_id, "u": user_id, "now": now})
        new_balance = Decimal(dep["balance"]) - use
        db.execute(text("UPDATE pos_deposit SET balance=:b, status=:st WHERE id=:id"),
                   {"b": new_balance, "st": "applied" if new_balance == 0 else "partly_applied", "id": dep["id"]})
        paid += use
        applied.append({"deposit_no": dep["deposit_no"], "amount": use, "remaining_balance": new_balance})

    db.execute(text("UPDATE room_status SET status='cleaning', current_session_id=NULL WHERE room_id=:r"), {"r": s["room_id"]})
    db.execute(text("UPDATE room_reservation SET status='completed' WHERE session_id=:s AND status='seated'"), {"s": session_id})
    db.commit()
    return {
        "order_id": str(order_id), "room_charges": [l.__dict__ for l in bill.lines], "room_total": room_total,
        "items_total": Decimal(items_total), "grand_total": grand_total, "deposits_applied": applied,
        "amount_due": grand_total - paid,
    }
