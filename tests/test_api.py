from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.schemas import UserCreate

ASSET = {"asset_name": "Dell Latitude", "category": "Computer", "serial_number": "DL-001",
         "purchase_date": "2025-01-10", "condition": "Good", "location": "Lab 1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INVENTORY_DB", str(tmp_path / "test.db"))
    auth._failures.clear()
    with TestClient(app) as c:
        auth.create_user(UserCreate(username="admin", full_name="Admin",
                                    password="test-pass-123", role="admin"))
        sign_in(c, "admin")
        yield c


def sign_in(client, username, password="test-pass-123"):
    res = client.post("/login", json={"username": username, "password": password})
    if res.status_code == 200:
        client.headers["Authorization"] = f"Bearer {res.json()['token']}"
    return res


def add(client, **changes):
    return client.post("/assets", json={**ASSET, **changes})


def give(client, asset_id, when="2025-02-01", who="Asha"):
    return client.post("/allocations", json={
        "asset_id": asset_id, "assigned_to": who, "assigned_date": when})


def test_add_and_get_asset(client):
    res = add(client)
    assert res.status_code == 201
    assert res.json()["status"] == "Available"
    assert client.get("/assets/1").json()["serial_number"] == "DL-001"


def test_duplicate_serial_is_rejected_ignoring_case(client):
    add(client)
    assert add(client, serial_number="dl-001").status_code == 409


@pytest.mark.parametrize("changes", [
    {"asset_name": "   "},
    {"category": "Furniture"},
    {"condition": "Broken"},
    {"purchase_date": str(date.today() + timedelta(days=1))},
])
def test_invalid_input_is_rejected(client, changes):
    assert add(client, **changes).status_code == 422


def test_search_by_name_and_category(client):
    add(client)
    add(client, asset_name="Epson Projector", category="Projector", serial_number="EP-1")
    by_name = client.get("/assets", params={"name": "latit"}).json()
    by_cat = client.get("/assets", params={"category": "Projector"}).json()
    assert [a["serial_number"] for a in by_name] == ["DL-001"]
    assert [a["serial_number"] for a in by_cat] == ["EP-1"]
    assert client.get("/assets", params={"name": "%"}).json() == []


def test_update_condition_and_details(client):
    add(client)
    res = client.patch("/assets/1/condition", json={"condition": "Damaged"})
    assert res.json()["status"] == "Unavailable"
    res = client.put("/assets/1", json={**ASSET, "location": "Lab 2"})
    assert res.json()["location"] == "Lab 2"


def test_allocate_and_return(client):
    add(client)
    assert give(client, 1).status_code == 201
    assert client.get("/assets/1").json()["status"] == "Allocated"
    assert give(client, 1, who="Ravi").status_code == 409
    res = client.patch("/allocations/1/return", json={"return_date": "2025-03-01"})
    assert res.status_code == 200
    assert client.get("/assets/1").json()["status"] == "Available"
    again = client.patch("/allocations/1/return", json={"return_date": "2025-03-02"})
    assert again.status_code == 409


def test_date_rules(client):
    add(client)
    assert give(client, 1, when="2024-12-01").status_code == 409  # before purchase
    give(client, 1)
    early = client.patch("/allocations/1/return", json={"return_date": "2025-01-15"})
    assert early.status_code == 409
    client.patch("/allocations/1/return", json={"return_date": "2025-03-01"})
    assert give(client, 1, when="2025-02-15").status_code == 409  # overlaps


def test_damaged_asset_cannot_be_allocated(client):
    add(client, condition="Damaged")
    assert give(client, 1).status_code == 409


def test_delete_rules(client):
    add(client)
    add(client, serial_number="DL-002")
    give(client, 1)
    assert client.delete("/assets/1").status_code == 409
    assert client.delete("/assets/2").status_code == 204
    assert client.get("/assets/2").status_code == 404


def test_missing_records_return_404(client):
    assert give(client, 99).status_code == 404
    res = client.patch("/allocations/99/return", json={"return_date": "2025-03-01"})
    assert res.status_code == 404


def test_very_old_purchase_date_is_rejected(client):
    assert add(client, purchase_date="1995-01-01").status_code == 422


def test_oversized_id_is_rejected_not_crashing(client):
    huge = 10**20
    assert client.get(f"/assets/{huge}").status_code == 422
    assert give(client, huge).status_code == 422


def add_staff(client):
    client.post("/users", json={"username": "ravi", "full_name": "Ravi",
                                "password": "test-pass-123", "role": "staff"})
    sign_in(client, "ravi")


def test_requests_without_login_are_rejected(client):
    del client.headers["Authorization"]
    assert client.get("/assets").status_code == 401
    assert add(client).status_code == 401


def test_wrong_password_and_lockout(client):
    codes = [sign_in(client, "admin", "wrong-pass").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_logout_ends_the_session(client):
    assert client.post("/logout").status_code == 204
    assert client.get("/assets").status_code == 401


def test_staff_can_view_and_report_but_not_change(client):
    add(client)
    add_staff(client)
    assert client.get("/assets").status_code == 200
    assert add(client, serial_number="X-2").status_code == 403
    assert client.delete("/assets/1").status_code == 403
    assert give(client, 1).status_code == 403
    assert client.get("/activity").status_code == 403
    res = client.post("/tickets", json={"asset_id": 1, "issue": "No display"})
    assert res.status_code == 201
    assert client.patch("/tickets/1/repair").status_code == 403


def test_ticket_life_cycle(client):
    add(client)
    client.post("/tickets", json={"asset_id": 1, "issue": "Fan noise"})
    assert client.get("/assets/1").json()["status"] == "Unavailable"
    assert give(client, 1).status_code == 409
    assert client.post("/tickets", json={"asset_id": 1, "issue": "Again"}).status_code == 409
    assert client.patch("/tickets/1/repair").json()["status"] == "In Repair"
    done = {"resolution": "Fan replaced", "condition": "Good"}
    assert client.patch("/tickets/1/close", json=done).json()["status"] == "Closed"
    assert client.patch("/tickets/1/close", json=done).status_code == 409
    assert client.get("/assets/1").json()["status"] == "Available"
    assert client.delete("/assets/1").status_code == 409


def test_changes_are_logged_with_the_user(client):
    add(client)
    give(client, 1)
    log = client.get("/activity").json()
    assert [(r["action"], r["username"]) for r in log[:2]] == [
        ("Asset allocated", "admin"), ("Asset added", "admin")]


def test_password_is_not_returned(client):
    assert set(client.get("/users").json()[0]) == {"user_id", "username", "full_name", "role"}
