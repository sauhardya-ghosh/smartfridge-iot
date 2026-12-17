"""Minimal API smoke tests. Run with: pytest -q"""

import os
import tempfile

# Use a temporary database so tests do not modify the developer's local data.
_temp_dir = tempfile.TemporaryDirectory()
os.environ["SMARTFRIDGE_DB_PATH"] = os.path.join(_temp_dir.name, "test-smartfridge.db")

from fastapi.testclient import TestClient
from backend.main import app, init_db

init_db()
client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_and_list_inventory():
    response = client.post(
        "/api/inventory",
        json={
            "name": "Test milk",
            "category": "Dairy",
            "tray_id": "tray-test",
            "quantity": 2,
            "unit": "bottles",
            "expiry_date": None,
            "min_quantity": 1,
            "notes": "API test",
        },
    )
    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Test milk"
    listed = client.get("/api/inventory")
    assert listed.status_code == 200
    assert any(item["id"] == created["id"] for item in listed.json())


def test_sensor_reading():
    response = client.post(
        "/api/sensors/readings",
        json={
            "tray_id": "tray-test-sensor",
            "weight_g": 1234.5,
            "fridge_temp_c": 4.0,
            "freezer_temp_c": -19.0,
            "door_open": False,
            "source": "test",
        },
    )
    assert response.status_code == 201
    assert response.json()["weight_g"] == 1234.5
