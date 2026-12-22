def admin_headers(client, world):
    r = client.post("/auth/login", json={"username": "admin", "password": "admin-pass-1", "terminal_id": world["terminal"]})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_branch_setting_overrides_company_default(client, world):
    h = admin_headers(client, world)
    b = world["branch"]
    assert client.get(f"/branches/{b}/settings/branch.setup", headers=h).json()["value"] == "full"
    client.put(f"/branches/{b}/settings/branch.setup", json={"value": "compact"}, headers=h)
    assert client.get(f"/branches/{b}/settings/branch.setup", headers=h).json()["value"] == "compact"


def test_create_branch_and_user(client, world):
    h = admin_headers(client, world)
    r = client.post("/branches", json={"company_id": world["company"], "code": "B02", "name": "Second"}, headers=h)
    assert r.status_code == 201, r.text
    bad = client.post("/branches", json={"company_id": 999999, "code": "B03", "name": "Bad"}, headers=h)
    assert bad.status_code == 400
    r = client.post("/users", json={"username": "ben", "display_name": "Ben", "password": "waiter-pass-1",
                                    "role_codes": ["waiter"], "branch_id": world["branch"]}, headers=h)
    assert r.status_code == 201, r.text
    assert client.post("/users", json={"username": "ben", "display_name": "B", "password": "another-pass"},
                       headers=h).status_code == 409


def test_cashier_cannot_manage_users(client, world):
    from tests.conftest import add_punch
    add_punch(world, "in", minutes_ago=1)
    r = client.post("/auth/login", json={"username": "ana", "pin": "1234", "terminal_id": world["terminal"]})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/users", headers=h).status_code == 403
