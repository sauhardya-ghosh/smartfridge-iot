"""Small API smoke tests. Run with: python -m pytest -q"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base, get_db
from backend.main import app


@pytest.fixture()
def client():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_food_registration_and_consumption(client):
    created = client.post("/api/inventory", json={"name": "Milk", "quantity": 2, "unit": "bottle", "min_quantity": 1})
    assert created.status_code == 201
    item_id = created.json()["id"]

    consumed = client.post(f"/api/inventory/{item_id}/consume", json={"quantity": 1})
    assert consumed.status_code == 200
    assert consumed.json()["quantity"] == 1


def test_weight_change_creates_review_event(client):
    first = client.post("/api/sensors/readings", json={"tray_id": "tray-1", "tray_weight_g": 1000, "source": "test"})
    second = client.post("/api/sensors/readings", json={"tray_id": "tray-1", "tray_weight_g": 1100, "source": "test"})
    assert first.status_code == 201
    assert second.status_code == 201
    events = client.get("/api/weight-events", params={"status": "pending"}).json()
    assert len(events) == 1
    assert events[0]["delta_weight_g"] == 100
