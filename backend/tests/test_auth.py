from tests.conftest import add_punch


def login(client, world, user, **secret):
    return client.post("/auth/login", json={"username": user, "terminal_id": world["terminal"], **secret})


def test_wrong_password_is_refused(client, world):
    assert login(client, world, "ana", password="nope").status_code == 401


def test_cashier_cannot_log_in_without_punch(client, world):
    r = login(client, world, "ana", password="cashier-pass-1")
    assert r.status_code == 403
    assert "punch in" in r.json()["detail"]


def test_cashier_logs_in_after_punch_and_only_once(client, world):
    add_punch(world, "in", minutes_ago=8)
    first = login(client, world, "ana", pin="1234")
    assert first.status_code == 200, first.text
    second = login(client, world, "ana", password="cashier-pass-1")
    assert second.status_code == 409

    token = first.json()["token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["display_name"] == "Ana"
    assert client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 204
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert login(client, world, "ana", pin="1234").status_code == 200


def test_punch_out_blocks_login(client, world):
    add_punch(world, "in", minutes_ago=300)
    add_punch(world, "out", minutes_ago=5)
    assert login(client, world, "ana", password="cashier-pass-1").status_code == 403


def test_admin_skips_punch_check(client, world):
    assert login(client, world, "admin", password="admin-pass-1").status_code == 200
