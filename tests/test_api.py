from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.main import app

ASSET = {"asset_name": "Dell Latitude", "category": "Computer", "serial_number": "DL-001",
         "purchase_date": "2025-01-10", "condition": "Good", "location": "Lab 1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INVENTORY_DB", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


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
