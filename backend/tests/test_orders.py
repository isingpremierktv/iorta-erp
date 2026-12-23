"""Shift open, order entry, split payment, remittance by method, shift close;
plus staff meals and complimentary orders that are not sales."""
from decimal import Decimal as D

import pytest
from sqlalchemy import text

from tests.conftest import add_punch


@pytest.fixture()
def shop(world):
    from app.db import SessionLocal
    db = SessionLocal()
    db.execute(text("INSERT INTO cat_category (name, kind, prep_station) VALUES ('Food', 'food', 'kitchen')"))
    cat = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    uom = db.execute(text("SELECT id FROM cat_uom WHERE code='pc'")).scalar()
    if uom is None:
        db.execute(text("INSERT INTO cat_uom (code, name) VALUES ('pc', 'Piece')"))
        uom = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.execute(text("""INSERT INTO cat_item (sku, name, category_id, item_type, stock_uom_id, is_sold)
                       VALUES ('MN-1', 'Sisig', :c, 'menu', :u, TRUE)"""), {"c": cat, "u": uom})
    item = db.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    db.execute(text("INSERT INTO cat_item_price (item_id, price, effective_from) VALUES (:i, 350, '2020-01-01')"), {"i": item})
    db.commit()
    db.close()
    return dict(world, item=item)


def login(client, w):
    r = client.post("/auth/login", json={"username": "admin", "password": "admin-pass-1", "terminal_id": w["terminal"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_split_payment_and_remittance(client, shop):
    h = login(client, shop)
    shift = client.post("/shifts/open", json={"opening_float": "2000"}, headers=h).json()["shift_id"]
    assert client.post("/shifts/open", json={}, headers=h).status_code == 409  # one open shift per terminal

    oid = client.post("/orders", json={"order_type": "walk_in", "pax": 4}, headers=h).json()["order_id"]
    s = client.post(f"/orders/{oid}/lines", json={"item_id": shop["item"], "qty": "3"}, headers=h).json()
    assert D(s["grand_total"]) == D("1050")

    # GCash without a reference is refused
    r = client.post(f"/orders/{oid}/payments", json=[{"method_code": "GCASH", "amount": "500"}], headers=h)
    assert r.status_code == 400
    s = client.post(f"/orders/{oid}/payments", headers=h, json=[
        {"method_code": "CASH", "amount": "550", "tendered": "1000"},
        {"method_code": "GCASH", "amount": "500", "reference_no": "GC123"}]).json()
    assert s["status"] == "paid" and D(s["balance"]) == 0

    assert client.post(f"/shifts/{shift}/close", headers=h).status_code == 400  # must declare first
    rep = client.post(f"/shifts/{shift}/remittance", headers=h, json=[
        {"method_code": "CASH", "amount": "2530"},     # float 2000 + 550 sales, P20 short
        {"method_code": "GCASH", "amount": "500", "count": 1}]).json()
    by = {r["method_code"]: r for r in rep}
    assert D(by["CASH"]["expected_on_hand"]) == D("2550") and D(by["CASH"]["variance"]) == D("-20")
    assert D(by["GCASH"]["variance"]) == 0
    assert client.post(f"/shifts/{shift}/close", headers=h).status_code == 204


def test_staff_meal_is_not_a_sale(client, shop):
    h = login(client, shop)
    client.post("/shifts/open", json={}, headers=h)
    body = {"order_type": "staff_meal", "staff_employee_id": shop["employee"], "settlement": "free_meal"}
    assert client.post("/orders", json=body, headers=h).status_code == 403  # not punched in
    add_punch(shop, "in", 30)
    oid = client.post("/orders", json=body, headers=h).json()["order_id"]
    s = client.post(f"/orders/{oid}/lines", json={"item_id": shop["item"]}, headers=h).json()
    assert D(s["grand_total"]) == 0 and s["settlement"] == "free_meal"
    assert client.post(f"/orders/{oid}/payments", json=[{"method_code": "CASH", "amount": "1"}], headers=h).status_code == 400


def test_comp_needs_a_reason(client, shop):
    h = login(client, shop)
    assert client.post("/orders", json={"order_type": "complimentary"}, headers=h).status_code == 400
    r = client.post("/orders", json={"order_type": "complimentary", "comp_reason": "vip"}, headers=h)
    assert r.status_code == 201
