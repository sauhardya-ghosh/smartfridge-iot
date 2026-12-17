"""SmartFridge prototype API.

Local student prototype: FastAPI + SQLite. The API accepts manual food records
and sensor readings from either the simulator or a future ESP32 device.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "smartfridge.db"
DB_PATH = Path(os.getenv("SMARTFRIDGE_DB_PATH", str(DEFAULT_DB_PATH))).expanduser()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# Demonstration thresholds only. Adjust them to your refrigerator and project
# requirements after discussing safe ranges with your project mentor.
FRIDGE_TEMP_MIN_C = float(os.getenv("FRIDGE_TEMP_MIN_C", "2.0"))
FRIDGE_TEMP_MAX_C = float(os.getenv("FRIDGE_TEMP_MAX_C", "8.0"))
FREEZER_TEMP_MAX_C = float(os.getenv("FREEZER_TEMP_MAX_C", "-18.0"))
WEIGHT_CHANGE_THRESHOLD_G = float(os.getenv("WEIGHT_CHANGE_THRESHOLD_G", "20"))

app = FastAPI(
    title="SmartFridge API",
    description="Food inventory, expiry alerts and sensor history for the SmartFridge student prototype.",
    version="0.1.0",
)

# Convenient for a local-only prototype. Restrict origins before any deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class InventoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="Other", max_length=50)
    tray_id: str = Field(default="tray-1", min_length=1, max_length=40)
    quantity: float = Field(gt=0)
    unit: str = Field(default="pcs", min_length=1, max_length=20)
    expiry_date: date | None = None
    min_quantity: float = Field(default=1, ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name", "category", "tray_id", "unit")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank")
        return cleaned


class InventoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = Field(default=None, max_length=50)
    tray_id: str | None = Field(default=None, min_length=1, max_length=40)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    expiry_date: date | None = None
    min_quantity: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class SensorReadingCreate(BaseModel):
    tray_id: str = Field(default="tray-1", min_length=1, max_length=40)
    weight_g: float = Field(ge=0)
    fridge_temp_c: float | None = Field(default=None, ge=-50, le=80)
    freezer_temp_c: float | None = Field(default=None, ge=-50, le=80)
    door_open: bool | None = None
    source: str = Field(default="simulator", max_length=30)


class SensorReadingResponse(SensorReadingCreate):
    id: int
    recorded_at: str



def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with closing(get_connection()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Other',
                tray_id TEXT NOT NULL DEFAULT 'tray-1',
                quantity REAL NOT NULL CHECK(quantity >= 0),
                unit TEXT NOT NULL DEFAULT 'pcs',
                expiry_date TEXT,
                min_quantity REAL NOT NULL DEFAULT 1 CHECK(min_quantity >= 0),
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tray_id TEXT NOT NULL,
                weight_g REAL NOT NULL CHECK(weight_g >= 0),
                fridge_temp_c REAL,
                freezer_temp_c REAL,
                door_open INTEGER,
                source TEXT NOT NULL DEFAULT 'simulator',
                recorded_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sensor_recorded_at
                ON sensor_readings(recorded_at);
            CREATE INDEX IF NOT EXISTS idx_sensor_tray_recorded
                ON sensor_readings(tray_id, recorded_at);

            CREATE TABLE IF NOT EXISTS weight_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tray_id TEXT NOT NULL,
                previous_weight_g REAL NOT NULL,
                current_weight_g REAL NOT NULL,
                change_g REAL NOT NULL,
                direction TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );
            """
        )
        conn.commit()


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@app.on_event("startup")
def startup_event() -> None:
    init_db()


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "SmartFridge API is running", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "database": "connected"}


@app.post("/api/inventory", status_code=201)
def create_inventory_item(item: InventoryCreate) -> dict[str, Any]:
    now = utc_now_iso()
    payload = item.model_dump()
    payload["expiry_date"] = item.expiry_date.isoformat() if item.expiry_date else None
    with closing(get_connection()) as conn:
        cursor = conn.execute(
            """INSERT INTO inventory
            (name, category, tray_id, quantity, unit, expiry_date, min_quantity, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                payload["name"], payload["category"], payload["tray_id"], payload["quantity"],
                payload["unit"], payload["expiry_date"], payload["min_quantity"], payload["notes"], now, now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM inventory WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return row_to_dict(row)


@app.get("/api/inventory")
def list_inventory() -> list[dict[str, Any]]:
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT * FROM inventory ORDER BY CASE WHEN expiry_date IS NULL THEN 1 ELSE 0 END, expiry_date, name"
        ).fetchall()
    return [row_to_dict(row) for row in rows]


@app.patch("/api/inventory/{item_id}")
def update_inventory_item(item_id: int, changes: InventoryUpdate) -> dict[str, Any]:
    updates = changes.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No changes were supplied")
    for field in ("name", "category", "tray_id", "unit"):
        if field in updates and isinstance(updates[field], str):
            updates[field] = updates[field].strip()
            if not updates[field]:
                raise HTTPException(status_code=422, detail=f"{field} cannot be blank")
    if "expiry_date" in updates:
        updates["expiry_date"] = updates["expiry_date"].isoformat() if updates["expiry_date"] else None
    updates["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{column} = ?" for column in updates)
    values = list(updates.values()) + [item_id]
    with closing(get_connection()) as conn:
        cursor = conn.execute(f"UPDATE inventory SET {assignments} WHERE id = ?", values)
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Food item not found")
        row = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
    return row_to_dict(row)


@app.delete("/api/inventory/{item_id}")
def delete_inventory_item(item_id: int) -> dict[str, str]:
    with closing(get_connection()) as conn:
        cursor = conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
        conn.commit()
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Food item not found")
    return {"message": "Food item deleted"}


@app.post("/api/sensors/readings", status_code=201, response_model=SensorReadingResponse)
def create_sensor_reading(reading: SensorReadingCreate) -> dict[str, Any]:
    now = utc_now_iso()
    with closing(get_connection()) as conn:
        previous = conn.execute(
            "SELECT weight_g FROM sensor_readings WHERE tray_id = ? ORDER BY id DESC LIMIT 1",
            (reading.tray_id,),
        ).fetchone()
        cursor = conn.execute(
            """INSERT INTO sensor_readings
            (tray_id, weight_g, fridge_temp_c, freezer_temp_c, door_open, source, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                reading.tray_id, reading.weight_g, reading.fridge_temp_c, reading.freezer_temp_c,
                None if reading.door_open is None else int(reading.door_open), reading.source, now,
            ),
        )
        if previous is not None:
            delta = reading.weight_g - float(previous["weight_g"])
            if abs(delta) >= WEIGHT_CHANGE_THRESHOLD_G:
                conn.execute(
                    """INSERT INTO weight_events
                    (tray_id, previous_weight_g, current_weight_g, change_g, direction, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        reading.tray_id, float(previous["weight_g"]), reading.weight_g,
                        round(abs(delta), 2), "possible_addition" if delta > 0 else "possible_removal", now,
                    ),
                )
        conn.commit()
        row = conn.execute("SELECT * FROM sensor_readings WHERE id = ?", (cursor.lastrowid,)).fetchone()
    result = row_to_dict(row)
    if result["door_open"] is not None:
        result["door_open"] = bool(result["door_open"])
    return result


@app.get("/api/sensors/readings", response_model=list[SensorReadingResponse])
def list_sensor_readings(limit: int = Query(default=100, ge=1, le=1000)) -> list[dict[str, Any]]:
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT * FROM sensor_readings ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    results = []
    for row in rows:
        result = row_to_dict(row)
        if result["door_open"] is not None:
            result["door_open"] = bool(result["door_open"])
        results.append(result)
    return results


@app.get("/api/sensors/events")
def list_weight_events(limit: int = Query(default=50, ge=1, le=500)) -> list[dict[str, Any]]:
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT * FROM weight_events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [row_to_dict(row) for row in rows]


def build_alerts(items: list[dict[str, Any]], latest: dict[str, Any] | None) -> list[dict[str, str]]:
    today = date.today()
    alerts: list[dict[str, str]] = []
    for item in items:
        if item["expiry_date"]:
            expiry = date.fromisoformat(item["expiry_date"])
            days_left = (expiry - today).days
            if days_left < 0:
                alerts.append({"level": "danger", "type": "Expired", "message": f"{item['name']} expired {-days_left} day(s) ago."})
            elif days_left <= 3:
                label = "today" if days_left == 0 else f"in {days_left} day(s)"
                alerts.append({"level": "warning", "type": "Expiring soon", "message": f"{item['name']} expires {label}."})
        if float(item["quantity"]) <= float(item["min_quantity"]):
            alerts.append({"level": "warning", "type": "Low stock", "message": f"{item['name']} is at or below its minimum stock level."})
    if latest:
        fridge = latest.get("fridge_temp_c")
        freezer = latest.get("freezer_temp_c")
        if fridge is not None and not (FRIDGE_TEMP_MIN_C <= float(fridge) <= FRIDGE_TEMP_MAX_C):
            alerts.append({"level": "danger", "type": "Fridge temperature", "message": f"Latest fridge reading is {fridge:.1f} °C; demo range is {FRIDGE_TEMP_MIN_C:.1f} to {FRIDGE_TEMP_MAX_C:.1f} °C."})
        if freezer is not None and float(freezer) > FREEZER_TEMP_MAX_C:
            alerts.append({"level": "warning", "type": "Freezer temperature", "message": f"Latest freezer reading is {freezer:.1f} °C; demo target is {FREEZER_TEMP_MAX_C:.1f} °C or colder."})
    return alerts


@app.get("/api/alerts")
def get_alerts() -> list[dict[str, str]]:
    with closing(get_connection()) as conn:
        item_rows = conn.execute("SELECT * FROM inventory").fetchall()
        latest_row = conn.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1").fetchone()
    items = [row_to_dict(row) for row in item_rows]
    latest = row_to_dict(latest_row) if latest_row else None
    return build_alerts(items, latest)


@app.get("/api/dashboard/summary")
def dashboard_summary() -> dict[str, Any]:
    with closing(get_connection()) as conn:
        items = [row_to_dict(row) for row in conn.execute("SELECT * FROM inventory").fetchall()]
        latest_row = conn.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1").fetchone()
        reading_count = conn.execute("SELECT COUNT(*) AS count FROM sensor_readings").fetchone()["count"]
        weight_event_count = conn.execute("SELECT COUNT(*) AS count FROM weight_events").fetchone()["count"]
    latest = row_to_dict(latest_row) if latest_row else None
    alerts = build_alerts(items, latest)
    today = date.today()
    expiring_soon = 0
    low_stock = 0
    for item in items:
        if item["expiry_date"]:
            days = (date.fromisoformat(item["expiry_date"]) - today).days
            if 0 <= days <= 3:
                expiring_soon += 1
        if float(item["quantity"]) <= float(item["min_quantity"]):
            low_stock += 1
    return {
        "inventory_count": len(items),
        "expiring_soon_count": expiring_soon,
        "low_stock_count": low_stock,
        "reading_count": reading_count,
        "weight_event_count": weight_event_count,
        "latest_reading": latest,
        "alerts": alerts,
    }
