"""Check-in, bill and check-out through the API, with a reservation deposit
credited automatically on the day of use."""
from decimal import Decimal as D

import pytest
from sqlalchemy import text


@pytest.fixture()
def room_world(world):
    from app.db import SessionLocal
    from app.ids import uuid7
    db = SessionLocal()
    b, t = world["branch"], world["terminal"]
    db.execute(text("INSERT INTO room_type (name) VALUES ('Medium')"))
    rt = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.execute(text("INSERT INTO room (branch_id, room_type_id, code, name) VALUES (:b, :rt, 'R01', 'Room 1')"), {"b": b, "rt": rt})
    room = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.execute(text("INSERT INTO rate_plan (name, effective_from, status) VALUES ('Test plan', '2020-01-01', 'active')"))
    plan = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.execute(text("INSERT INTO rate_plan_branch (rate_plan_id, branch_id) VALUES (:p, :b)"), {"p": plan, "b": b})
    # One all-day rule so the test passes at any hour: P500 per hour, first hour minimum.
    db.execute(text("""INSERT INTO rate_rule (rate_plan_id, name, band_start, band_end, block_minutes, price_per_block,
                         min_charge_minutes) VALUES (:p, 'All day', '06:00', '06:00', 60, 500, 60)"""), {"p": plan})
    admin_id = db.execute(text("SELECT id FROM sec_user WHERE username='admin'")).scalar()
    db.execute(text("""INSERT INTO pos_shift (id, branch_id, terminal_id, business_date, shift_no, opened_by, opened_at)
                       VALUES (:id, :b, :t, CURDATE(), 1, :u, NOW())"""), {"id": uuid7(), "b": b, "t": t, "u": admin_id})
    db.execute(text("INSERT INTO cat_category (name, kind) VALUES ('Food', 'food')"))
    cat = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    uom = db.execute(text("SELECT id FROM cat_uom WHERE code='pc'")).scalar()
    if uom is None:
        db.execute(text("INSERT INTO cat_uom (code, name) VALUES ('pc', 'Piece')"))
        uom = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.execute(text("""INSERT INTO cat_item (sku, name, category_id, item_type, stock_uom_id)
                       VALUES ('MN-1', 'Sisig', :c, 'menu', :u)"""), {"c": cat, "u": uom})
    item = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.commit()
    db.close()
    return dict(world, room=room, room_type=rt, item=item, admin=admin_id)


def admin_headers(client, w):
    r = client.post("/auth/login", json={"username": "admin", "password": "admin-pass-1", "terminal_id": w["terminal"]})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def make_reservation(w, deposit: str):
    from app.db import SessionLocal
    from app.ids import uuid7
    db = SessionLocal()
    rid, did = uuid7(), uuid7()
    db.execute(text("""INSERT INTO room_reservation (id, branch_id, reservation_no, guest_name, room_type_id, reserved_start,
                         status, deposit_required, created_by, confirmed_at)
                       VALUES (:id, :b, :no, 'Guest', :rt, NOW(), 'confirmed', :dep, :u, NOW())"""),
               {"id": rid, "b": w["branch"], "no": f"R-{str(rid)[-6:]}", "rt": w["room_type"], "dep": deposit, "u": w["admin"]})
    db.execute(text("""INSERT INTO pos_deposit (id, branch_id, deposit_no, reservation_id, depositor_name, purpose, amount,
                         balance, created_by) VALUES (:id, :b, :no, :r, 'Guest', 'reservation', :a, :a, :u)"""),
               {"id": did, "b": w["branch"], "no": f"D-{str(did)[-6:]}", "r": rid, "a": deposit, "u": w["admin"]})
    db.commit()
    db.close()
    return rid, did


def order_food(w, session_id: str, amount: str):
    from app.db import SessionLocal
    from app.ids import uuid7
    db = SessionLocal()
    oid = uuid7()
    db.execute(text("""INSERT INTO pos_order (id, branch_id, order_no, business_date, order_type, room_session_id, opened_by, opened_at)
                       VALUES (:id, :b, :no, CURDATE(), 'room', :s, :u, NOW())"""),
               {"id": oid, "b": w["branch"], "no": f"T-{str(oid)[-6:]}", "s": session_id, "u": w["admin"]})
    db.execute(text("""INSERT INTO pos_order_line (id, order_id, line_no, item_id, qty, unit_price, line_total, vat_type, ordered_at, status)
                       VALUES (:id, :o, 1, :i, 1, :a, :a, 'vatable', NOW(), 'served')"""),
               {"id": uuid7(), "o": oid, "i": w["item"], "a": amount})
    db.commit()
    db.close()


def test_reservation_deposit_is_credited_at_checkout(client, room_world):
    w, h = room_world, admin_headers(client, room_world)
    rid, _ = make_reservation(w, "1000")
    r = client.post(f"/rooms/{w['room']}/check-in", json={"reservation_id": str(rid), "pax": 4}, headers=h)
    assert r.status_code == 201, r.text
    sid = r.json()["session_id"]

    # The room cannot be checked in twice
    assert client.post(f"/rooms/{w['room']}/check-in", json={}, headers=h).status_code == 409

    order_food(w, sid, "600")
    out = client.post(f"/room-sessions/{sid}/check-out", headers=h)
    assert out.status_code == 200, out.text
    body = out.json()
    assert D(body["room_total"]) == D("500")          # first-hour minimum
    assert D(body["grand_total"]) == D("1100")        # 500 room + 600 food
    assert D(body["deposits_applied"][0]["amount"]) == D("1000")
    assert D(body["amount_due"]) == D("100")


def test_deposit_larger_than_bill_keeps_the_rest(client, room_world):
    w, h = room_world, admin_headers(client, room_world)
    rid, did = make_reservation(w, "2000")
    sid = client.post(f"/rooms/{w['room']}/check-in", json={"reservation_id": str(rid)}, headers=h).json()["session_id"]
    body = client.post(f"/room-sessions/{sid}/check-out", headers=h).json()
    assert D(body["amount_due"]) == D("0")
    assert D(body["deposits_applied"][0]["remaining_balance"]) == D("1500")

    from app.db import SessionLocal
    db = SessionLocal()
    status, balance = db.execute(text("SELECT status, balance FROM pos_deposit WHERE id=:d"), {"d": did}).one()
    db.close()
    assert status == "partly_applied" and balance == D("1500")


def test_walk_in_without_shift_cannot_check_out(client, room_world):
    w, h = room_world, admin_headers(client, room_world)
    sid = client.post(f"/rooms/{w['room']}/check-in", json={"pax": 2}, headers=h).json()["session_id"]
    from app.db import SessionLocal
    db = SessionLocal()
    db.execute(text("UPDATE pos_shift SET status='closed'"))
    db.commit()
    db.close()
    r = client.post(f"/room-sessions/{sid}/check-out", headers=h)
    assert r.status_code == 400 and "shift" in r.json()["detail"]
