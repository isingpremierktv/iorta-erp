"""Orders, payments and shift close."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ids import uuid7
from ..timeutil import now_local
from .room_service import PosError, business_date_now, open_shift_id

NON_SALE = {"staff_meal", "complimentary"}


# ---------------- shifts ----------------
def open_shift(db: Session, *, terminal_id: int, branch_id: int, user_id: int, opening_float: Decimal):
    if db.execute(text("SELECT 1 FROM pos_shift WHERE terminal_id=:t AND status='open'"), {"t": terminal_id}).first():
        raise PosError("A shift is already open on this terminal", 409)
    bdate = business_date_now(db, branch_id)
    shift_no = db.execute(text("SELECT COALESCE(MAX(shift_no),0)+1 FROM pos_shift WHERE terminal_id=:t AND business_date=:d"),
                          {"t": terminal_id, "d": bdate}).scalar()
    sid = uuid7()
    db.execute(text("""INSERT INTO pos_shift (id, branch_id, terminal_id, business_date, shift_no, opened_by, opened_at, opening_float)
                       VALUES (:id, :b, :t, :d, :n, :u, :now, :f)"""),
               {"id": sid, "b": branch_id, "t": terminal_id, "d": bdate, "n": shift_no, "u": user_id,
                "now": now_local(), "f": opening_float})
    db.commit()
    return sid


def declare_remittance(db: Session, *, shift_id, user_id: int, declared: list[dict]) -> list[dict]:
    """Blind declaration first; expected amounts are filled in only after it is saved."""
    shift = db.execute(text("SELECT * FROM pos_shift WHERE id=:s"), {"s": shift_id}).mappings().first()
    if shift is None or shift["status"] != "open":
        raise PosError("Shift not found or already closed", 409)
    if db.execute(text("SELECT 1 FROM pos_shift_remittance WHERE shift_id=:s"), {"s": shift_id}).first():
        raise PosError("Remittance already declared for this shift", 409)
    now = now_local()
    for d in declared:
        method = db.execute(text("SELECT id FROM pos_payment_method WHERE code=:c"), {"c": d["method_code"]}).scalar()
        if method is None:
            raise PosError(f"Unknown payment method {d['method_code']}")
        db.execute(text("""INSERT INTO pos_shift_remittance (shift_id, method_id, declared_amount, declared_count, declared_by, declared_at)
                           VALUES (:s, :m, :a, :c, :u, :now)"""),
                   {"s": shift_id, "m": method, "a": d["amount"], "c": d.get("count"), "u": user_id, "now": now})
    db.execute(text("""UPDATE pos_shift_remittance r JOIN v_shift_remittance v ON v.shift_id = r.shift_id AND v.method_id = r.method_id
                          SET r.expected_amount = v.expected_on_hand, r.expected_count = v.txn_count
                        WHERE r.shift_id = :s"""), {"s": shift_id})
    db.commit()
    return remittance_report(db, shift_id)


def remittance_report(db: Session, shift_id) -> list[dict]:
    rows = db.execute(text("""SELECT method_code, method_name, txn_count, sales_collected, deposits_received,
                                     deposits_refunded, refunds, deposits_applied, expected_on_hand, declared_amount, variance
                                FROM v_shift_remittance WHERE shift_id = :s ORDER BY sort_order"""), {"s": shift_id}).mappings()
    return [dict(r) for r in rows]


def close_shift(db: Session, *, shift_id, user_id: int):
    shift = db.execute(text("SELECT * FROM pos_shift WHERE id=:s"), {"s": shift_id}).mappings().first()
    if shift is None or shift["status"] != "open":
        raise PosError("Shift not found or already closed", 409)
    if not db.execute(text("SELECT 1 FROM pos_shift_remittance WHERE shift_id=:s"), {"s": shift_id}).first():
        raise PosError("Declare the remittance before closing the shift")
    db.execute(text("UPDATE pos_shift SET status='closed', closed_by=:u, closed_at=:now WHERE id=:s"),
               {"u": user_id, "now": now_local(), "s": shift_id})
    db.commit()


# ---------------- orders ----------------
def create_order(db: Session, *, branch_id: int, terminal_id: int, user_id: int, order_type: str,
                 room_session_id=None, pax=None, staff_employee_id=None, settlement=None,
                 comp_reason=None, approved_by=None):
    if order_type == "room" and room_session_id is None:
        raise PosError("A room order needs the room visit")
    if order_type == "staff_meal":
        if staff_employee_id is None:
            raise PosError("A staff meal needs the employee")
        settlement = settlement or "free_meal"
        punched = db.execute(text("""SELECT 1 FROM att_punch WHERE employee_id=:e AND branch_id=:b AND status='valid'
                                      AND punch_at >= NOW() - INTERVAL 16 HOUR ORDER BY punch_at DESC LIMIT 1"""),
                             {"e": staff_employee_id, "b": branch_id}).first()
        if not punched:
            raise PosError("Staff meals are only for employees punched in at this branch", 403)
    elif order_type == "complimentary":
        if not comp_reason or approved_by is None:
            raise PosError("A complimentary order needs a reason and a manager's approval")
        settlement = "complimentary"
    else:
        settlement = "sale"
    code = db.execute(text("SELECT code FROM org_branch WHERE id=:b"), {"b": branch_id}).scalar()
    seq = db.execute(text("SELECT COUNT(*)+1 FROM pos_order WHERE branch_id=:b"), {"b": branch_id}).scalar()
    oid = uuid7()
    shift = db.execute(text("SELECT id FROM pos_shift WHERE terminal_id=:t AND status='open' LIMIT 1"), {"t": terminal_id}).scalar()
    db.execute(text("""INSERT INTO pos_order (id, branch_id, order_no, business_date, shift_id, order_type, room_session_id, pax,
                         staff_employee_id, settlement, comp_reason, approved_by, opened_by, opened_at)
                       VALUES (:id, :b, :no, :d, :sh, :t, :rs, :pax, :se, :st, :cr, :ap, :u, :now)"""),
               {"id": oid, "b": branch_id, "no": f"{code}-{seq:06d}", "d": business_date_now(db, branch_id), "sh": shift,
                "t": order_type, "rs": room_session_id, "pax": pax, "se": staff_employee_id, "st": settlement,
                "cr": comp_reason, "ap": approved_by, "u": user_id, "now": now_local()})
    db.commit()
    return oid


def _order(db: Session, order_id):
    o = db.execute(text("SELECT * FROM pos_order WHERE id=:o"), {"o": order_id}).mappings().first()
    if o is None:
        raise PosError("Order not found", 404)
    return o


def add_line(db: Session, *, order_id, item_id: int, qty: Decimal, user_id: int, via: str = "cashier", notes=None):
    o = _order(db, order_id)
    if o["status"] not in ("open", "billed"):
        raise PosError("This order is closed", 409)
    item = db.execute(text("""SELECT i.*, c.counts_toward_consumable, c.prep_station FROM cat_item i
                               JOIN cat_category c ON c.id = i.category_id WHERE i.id=:i"""), {"i": item_id}).mappings().first()
    if item is None or not item["active"] or not item["is_sold"]:
        raise PosError("Item not available for sale")
    price = db.execute(text("""SELECT price FROM cat_item_price
                                WHERE item_id=:i AND (branch_id=:b OR branch_id IS NULL)
                                  AND effective_from <= :d AND (effective_to IS NULL OR effective_to >= :d)
                                ORDER BY branch_id IS NULL, effective_from DESC LIMIT 1"""),
                       {"i": item_id, "b": o["branch_id"], "d": o["business_date"]}).scalar()
    if price is None:
        raise PosError("No price set for this item")
    if o["order_type"] in NON_SALE:
        price = Decimal("0")  # valued at recipe cost by the inventory module, not sold
    line_no = db.execute(text("SELECT COALESCE(MAX(line_no),0)+1 FROM pos_order_line WHERE order_id=:o"), {"o": order_id}).scalar()
    total = Decimal(price) * qty
    db.execute(text("""INSERT INTO pos_order_line (id, order_id, line_no, item_id, qty, unit_price, line_total, vat_type,
                         counts_toward_consumable, prep_station, ordered_via, ordered_by, ordered_at, notes)
                       VALUES (:id, :o, :n, :i, :q, :p, :t, :v, :c, :ps, :via, :u, :now, :notes)"""),
               {"id": uuid7(), "o": order_id, "n": line_no, "i": item_id, "q": qty, "p": price, "t": total,
                "v": item["vat_type"], "c": item["counts_toward_consumable"] and o["order_type"] not in NON_SALE,
                "ps": item["prep_station"], "via": via, "u": user_id, "now": now_local(), "notes": notes})
    _retotal(db, order_id)
    db.commit()
    return line_no


def _retotal(db: Session, order_id):
    db.execute(text("""UPDATE pos_order o SET
                         items_total = (SELECT COALESCE(SUM(line_total - discount_amount),0) FROM pos_order_line
                                         WHERE order_id = o.id AND status NOT IN ('voided','returned','pending_confirm')),
                         grand_total = items_total + room_total - discount_total + service_charge
                       WHERE id = :o"""), {"o": order_id})


def order_summary(db: Session, order_id) -> dict:
    o = _order(db, order_id)
    paid = Decimal(db.execute(text("SELECT COALESCE(SUM(amount),0) FROM pos_payment WHERE order_id=:o AND status='valid'"),
                              {"o": order_id}).scalar())
    lines = db.execute(text("""SELECT l.line_no, i.name, l.qty, l.unit_price, l.line_total, l.status
                                FROM pos_order_line l JOIN cat_item i ON i.id = l.item_id
                               WHERE l.order_id=:o ORDER BY l.line_no"""), {"o": order_id}).mappings().all()
    return {"order_no": o["order_no"], "order_type": o["order_type"], "settlement": o["settlement"], "status": o["status"],
            "items_total": o["items_total"], "room_total": o["room_total"], "grand_total": o["grand_total"],
            "paid": paid, "balance": Decimal(o["grand_total"]) - paid, "lines": [dict(l) for l in lines]}


def pay(db: Session, *, order_id, terminal_id: int, user_id: int, payments: list[dict]) -> dict:
    """Split payment: any mix of methods in one go."""
    o = _order(db, order_id)
    if o["order_type"] in NON_SALE:
        raise PosError("Staff meals and complimentary orders are not paid at the cashier")
    if o["status"] in ("paid", "voided"):
        raise PosError("This order is already settled", 409)
    shift_id = open_shift_id(db, terminal_id)
    summary = order_summary(db, order_id)
    balance = summary["balance"]
    now = now_local()
    for p in payments:
        m = db.execute(text("SELECT * FROM pos_payment_method WHERE code=:c AND active=TRUE"), {"c": p["method_code"]}).mappings().first()
        if m is None or m["method_type"] == "deposit":
            raise PosError(f"Payment method {p['method_code']} cannot be used here")
        amount = Decimal(str(p["amount"]))
        if amount <= 0:
            raise PosError("Payment amounts must be positive")
        if m["needs_reference"] and not p.get("reference_no"):
            raise PosError(f"{m['name']} needs a reference number")
        tendered, change = None, None
        if m["method_type"] == "cash":
            tendered = Decimal(str(p.get("tendered") or amount))
            if tendered < amount:
                raise PosError("Cash tendered is less than the amount")
            change = tendered - amount
        if amount > balance:
            raise PosError("Payment is more than the balance; enter the exact amount (cash change is computed)")
        db.execute(text("""INSERT INTO pos_payment (id, order_id, shift_id, method_id, amount, tendered, change_given, reference_no,
                             received_by, received_at) VALUES (:id, :o, :sh, :m, :a, :t, :c, :r, :u, :now)"""),
                   {"id": uuid7(), "o": order_id, "sh": shift_id, "m": m["id"], "a": amount, "t": tendered, "c": change,
                    "r": p.get("reference_no"), "u": user_id, "now": now})
        balance -= amount
    if balance == 0:
        db.execute(text("UPDATE pos_order SET status='paid', closed_at=:now WHERE id=:o"), {"now": now, "o": order_id})
    db.commit()
    return order_summary(db, order_id)
