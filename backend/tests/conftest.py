"""Test setup: builds a fresh 'iorta_test' database from the schema files.

Needs a local MariaDB. Set IORTA_TEST_ADMIN_URL if root needs a password,
e.g. mysql+pymysql://root:secret@127.0.0.1:3306/
"""
import os
import pathlib
import re
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text

ROOT = pathlib.Path(__file__).resolve().parents[2]
ADMIN_URL = os.environ.get("IORTA_TEST_ADMIN_URL", "mysql+pymysql://root@127.0.0.1:3306/")
TEST_DB = "iorta_test"
os.environ["IORTA_DATABASE_URL"] = ADMIN_URL.rstrip("/") + "/" + TEST_DB
os.environ.setdefault("IORTA_JWT_SECRET", "test-only-secret-at-least-32-bytes-long")


def _run_sql_file(conn, path: pathlib.Path) -> None:
    sql = path.read_text(encoding="utf-8")
    sql = re.sub(r"\biorta\b(?=[\s;])", TEST_DB, sql, count=0) if "USE iorta" in sql else sql
    statements, buf = [], []
    for line in sql.splitlines():
        if line.strip().startswith("--") and not buf:
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            statements.append("\n".join(buf))
            buf = []
    cursor = conn.connection.dbapi_connection.cursor()
    for stmt in statements:
        if stmt.strip():
            cursor.execute(stmt)  # no parameters, so '%' in comments is safe
    cursor.close()


@pytest.fixture(scope="session")
def database():
    engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.exec_driver_sql(f"DROP DATABASE IF EXISTS {TEST_DB}")
        _run_sql_file(conn, ROOT / "database" / "iorta_schema.sql")
        _run_sql_file(conn, ROOT / "database" / "seed_phase0.sql")
    yield
    engine.dispose()


@pytest.fixture()
def client(database):
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


@pytest.fixture()
def world(database):
    """A company, a branch, a cashier terminal, an admin and a cashier."""
    from app.db import SessionLocal
    from app.models import Branch, Company, Employee, Role, Terminal, User, UserRole
    from app.security import hash_secret

    db = SessionLocal()
    db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    for t in ("pos_shift_remittance", "cat_item_price", "room_session_charge", "pos_deposit_move", "pos_payment", "pos_deposit", "room_reservation_event",
              "room_reservation", "pos_order_line", "pos_order", "room_status", "room_session", "pos_shift",
              "rate_rule", "rate_plan_branch", "rate_plan", "room", "room_type", "cat_item", "cat_category",
              "sec_login_session", "att_punch", "att_device", "sec_user_role", "sec_user",
              "hr_employee", "pos_terminal", "org_branch", "org_company"):
        db.execute(text(f"DELETE FROM {t}"))
    db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    db.commit()

    company = Company(name="i-Sing KTV"); db.add(company); db.flush()
    branch = Branch(company_id=company.id, code="B01", name="Test Branch"); db.add(branch); db.flush()
    terminal = Terminal(branch_id=branch.id, name="Cashier", terminal_type="cashier"); db.add(terminal); db.flush()
    emp = Employee(employee_no="E-1", last_name="Santos", first_name="Ana"); db.add(emp); db.flush()
    admin = User(username="admin", display_name="Admin", password_hash=hash_secret("admin-pass-1"))
    cashier = User(username="ana", display_name="Ana", password_hash=hash_secret("cashier-pass-1"),
                   pin_hash=hash_secret("1234"), employee_id=emp.id)
    db.add_all([admin, cashier]); db.flush()
    roles = {r.code: r.id for r in db.query(Role).all()}
    db.add_all([UserRole(user_id=admin.id, role_id=roles["admin"]),
                UserRole(user_id=cashier.id, role_id=roles["cashier"], branch_id=branch.id)])
    db.execute(text("INSERT INTO att_device (branch_id, device_type, serial_no) VALUES (:b, 'adms_terminal', 'SN-T1')"),
               {"b": branch.id})
    db.commit()
    device_id = db.execute(text("SELECT id FROM att_device WHERE serial_no='SN-T1'")).scalar()
    ids = dict(company=company.id, branch=branch.id, terminal=terminal.id, employee=emp.id, device=device_id)
    db.close()
    return ids


def add_punch(world, punch_type: str, minutes_ago: int):
    from app.db import SessionLocal
    from app.ids import uuid7
    from app.models import Punch
    from app.timeutil import now_local
    db = SessionLocal()
    db.add(Punch(id=uuid7(), employee_id=world["employee"], branch_id=world["branch"], device_id=world["device"],
                 punch_at=now_local() - timedelta(minutes=minutes_ago), punch_type=punch_type,
                 method="face", status="valid"))
    db.commit()
    db.close()
