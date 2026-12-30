"""SmartFridge REST API.

Run from the repository root:
    python -m uvicorn backend.main:app --reload
"""
from contextlib import asynccontextmanager
from datetime import date, timedelta

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc
from sqlalchemy.orm import Session

from .config import (
    APP_NAME,
    APP_VERSION,
    DEVICE_API_KEY,
    EXPIRY_WARNING_DAYS,
    TEMP_MAX_C,
    TEMP_MIN_C,
    WEIGHT_CHANGE_THRESHOLD_G,
)
from .database import create_tables, get_db
from .models import FoodItem, InventoryTransaction, SensorReading, WeightEvent
from .notifications import notify_temperature_if_needed, send_telegram_message, telegram_configured
from .schemas import (
    FoodCreate,
    FoodOut,
    FoodUpdate,
    QuantityChange,
    SensorReadingCreate,
    SensorReadingOut,
    WeightEventOut,
    WeightEventResolve,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    yield


app = FastAPI(
    title=f"{APP_NAME} API",
    description="Inventory, expiry monitoring and IoT sensor API for the SmartFridge retrofit prototype.",
    version=APP_VERSION,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-API-Key"],
)


def verify_device_key(x_api_key: str | None = Header(default=None)) -> None:
    """Require a key for device uploads only when one is configured in .env."""
    if DEVICE_API_KEY and x_api_key != DEVICE_API_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing device API key")


def add_transaction(
    db: Session,
    item: FoodItem,
    transaction_type: str,
    quantity_delta: float,
    note: str | None = None,
) -> None:
    db.add(
        InventoryTransaction(
            food_item_id=item.id,
            food_name=item.name,
            transaction_type=transaction_type,
            quantity_delta=quantity_delta,
            unit=item.unit,
            note=note,
        )
    )


@app.get("/", tags=["system"])
def root():
    return {"name": APP_NAME, "version": APP_VERSION, "docs": "/docs", "health": "/health"}


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    # A simple DB query makes this a useful application + database health check.
    db.query(FoodItem.id).limit(1).all()
    return {"status": "ok", "database": "connected", "version": APP_VERSION}


@app.get("/api/settings", tags=["system"])
def get_settings():
    return {
        "expiry_warning_days": EXPIRY_WARNING_DAYS,
        "temperature_min_c": TEMP_MIN_C,
        "temperature_max_c": TEMP_MAX_C,
        "weight_change_threshold_g": WEIGHT_CHANGE_THRESHOLD_G,
    }


@app.get("/api/inventory", response_model=list[FoodOut], tags=["inventory"])
def list_inventory(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(FoodItem)
    if search:
        query = query.filter(FoodItem.name.ilike(f"%{search.strip()}%"))
    if category and category.lower() != "all":
        query = query.filter(FoodItem.category == category)
    return query.order_by(FoodItem.name.asc()).all()


@app.post("/api/inventory", response_model=FoodOut, status_code=status.HTTP_201_CREATED, tags=["inventory"])
def create_food(payload: FoodCreate, db: Session = Depends(get_db)):
    item = FoodItem(**payload.model_dump())
    db.add(item)
    db.flush()
    add_transaction(db, item, "registered", item.quantity, "Initial inventory registration")
    db.commit()
    db.refresh(item)
    return item


@app.patch("/api/inventory/{item_id}", response_model=FoodOut, tags=["inventory"])
def update_food(item_id: int, payload: FoodUpdate, db: Session = Depends(get_db)):
    item = db.get(FoodItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Food item not found")
    changes = payload.model_dump(exclude_unset=True)
    if "quantity" in changes and changes["quantity"] is not None and changes["quantity"] != item.quantity:
        delta = changes["quantity"] - item.quantity
        old_quantity = item.quantity
        item.quantity = changes["quantity"]
        add_transaction(db, item, "manual_adjustment", delta, f"Quantity adjusted from {old_quantity:g} to {item.quantity:g}")
        changes.pop("quantity")
    for key, value in changes.items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item


@app.delete("/api/inventory/{item_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["inventory"])
def delete_food(item_id: int, db: Session = Depends(get_db)):
    item = db.get(FoodItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Food item not found")
    # Keep historical transaction names even after deleting the live inventory row.
    db.query(InventoryTransaction).filter(InventoryTransaction.food_item_id == item.id).update({"food_item_id": None})
    db.query(WeightEvent).filter(WeightEvent.food_item_id == item.id).update({"food_item_id": None})
    db.delete(item)
    db.commit()
    return None


@app.post("/api/inventory/{item_id}/consume", response_model=FoodOut, tags=["inventory"])
def consume_food(item_id: int, payload: QuantityChange, db: Session = Depends(get_db)):
    item = db.get(FoodItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Food item not found")
    if payload.quantity > item.quantity:
        raise HTTPException(status_code=400, detail=f"Only {item.quantity:g} {item.unit} available")
    item.quantity -= payload.quantity
    add_transaction(db, item, "consumed", -payload.quantity, payload.note)
    db.commit()
    db.refresh(item)
    return item


@app.post("/api/inventory/{item_id}/restock", response_model=FoodOut, tags=["inventory"])
def restock_food(item_id: int, payload: QuantityChange, db: Session = Depends(get_db)):
    item = db.get(FoodItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Food item not found")
    item.quantity += payload.quantity
    add_transaction(db, item, "restocked", payload.quantity, payload.note)
    db.commit()
    db.refresh(item)
    return item


@app.post(
    "/api/sensors/readings",
    response_model=SensorReadingOut,
    status_code=status.HTTP_201_CREATED,
    tags=["sensors"],
    dependencies=[Depends(verify_device_key)],
)
def create_sensor_reading(payload: SensorReadingCreate, db: Session = Depends(get_db)):
    previous = (
        db.query(SensorReading)
        .filter(SensorReading.tray_id == payload.tray_id, SensorReading.tray_weight_g.isnot(None))
        .order_by(desc(SensorReading.recorded_at), desc(SensorReading.id))
        .first()
    )
    reading = SensorReading(**payload.model_dump())
    db.add(reading)
    db.flush()

    if previous and payload.tray_weight_g is not None and previous.tray_weight_g is not None:
        delta = payload.tray_weight_g - previous.tray_weight_g
        if abs(delta) >= WEIGHT_CHANGE_THRESHOLD_G:
            pending = (
                db.query(WeightEvent)
                .filter(WeightEvent.tray_id == payload.tray_id, WeightEvent.status == "pending")
                .first()
            )
            # Avoid flooding the review queue while an earlier change is awaiting confirmation.
            if not pending:
                db.add(
                    WeightEvent(
                        tray_id=payload.tray_id,
                        previous_weight_g=previous.tray_weight_g,
                        current_weight_g=payload.tray_weight_g,
                        delta_weight_g=delta,
                    )
                )
    db.commit()
    db.refresh(reading)
    notify_temperature_if_needed(payload.temperature_c)
    return reading


@app.get("/api/sensors/readings", response_model=list[SensorReadingOut], tags=["sensors"])
def list_sensor_readings(
    limit: int = Query(default=100, ge=1, le=2000),
    tray_id: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(SensorReading)
    if tray_id:
        query = query.filter(SensorReading.tray_id == tray_id)
    return query.order_by(desc(SensorReading.recorded_at), desc(SensorReading.id)).limit(limit).all()


@app.get("/api/weight-events", response_model=list[WeightEventOut], tags=["sensors"])
def list_weight_events(
    event_status: str | None = Query(default=None, alias="status", pattern="^(pending|resolved|dismissed)$"),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(WeightEvent)
    if event_status:
        query = query.filter(WeightEvent.status == event_status)
    return query.order_by(desc(WeightEvent.detected_at), desc(WeightEvent.id)).limit(limit).all()


@app.post("/api/weight-events/{event_id}/resolve", response_model=WeightEventOut, tags=["sensors"])
def resolve_weight_event(event_id: int, payload: WeightEventResolve, db: Session = Depends(get_db)):
    event = db.get(WeightEvent, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Weight event not found")
    if event.status != "pending":
        raise HTTPException(status_code=409, detail="This weight event has already been reviewed")

    if payload.action == "dismiss":
        event.status = "dismissed"
        event.resolved_action = "dismiss"
    else:
        if payload.food_item_id is None or payload.quantity is None:
            raise HTTPException(status_code=422, detail="Select a food item and quantity to confirm this change")
        item = db.get(FoodItem, payload.food_item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Selected food item not found")
        if payload.action == "add":
            item.quantity += payload.quantity
            add_transaction(db, item, "sensor_add_confirmed", payload.quantity, payload.note or f"Confirmed tray event #{event.id}")
        else:
            if payload.quantity > item.quantity:
                raise HTTPException(status_code=400, detail=f"Only {item.quantity:g} {item.unit} available")
            item.quantity -= payload.quantity
            add_transaction(db, item, "sensor_remove_confirmed", -payload.quantity, payload.note or f"Confirmed tray event #{event.id}")
        event.status = "resolved"
        event.resolved_action = payload.action
        event.food_item_id = item.id
        event.quantity_changed = payload.quantity
    db.commit()
    db.refresh(event)
    return event


@app.get("/api/transactions", tags=["inventory"])
def list_transactions(limit: int = Query(default=100, ge=1, le=1000), db: Session = Depends(get_db)):
    rows = db.query(InventoryTransaction).order_by(desc(InventoryTransaction.recorded_at), desc(InventoryTransaction.id)).limit(limit).all()
    return [
        {
            "id": row.id,
            "food_item_id": row.food_item_id,
            "food_name": row.food_name,
            "transaction_type": row.transaction_type,
            "quantity_delta": row.quantity_delta,
            "unit": row.unit,
            "note": row.note,
            "recorded_at": row.recorded_at,
        }
        for row in rows
    ]


def build_alerts(db: Session) -> list[dict]:
    alerts: list[dict] = []
    today = date.today()
    items = db.query(FoodItem).all()
    for item in items:
        if item.quantity <= item.min_quantity:
            alerts.append({
                "type": "low_stock",
                "severity": "warning",
                "title": f"Low stock: {item.name}",
                "message": f"Current quantity is {item.quantity:g} {item.unit}; minimum is {item.min_quantity:g} {item.unit}.",
                "food_item_id": item.id,
            })
        if item.expiry_date:
            days_left = (item.expiry_date - today).days
            if days_left < 0:
                alerts.append({
                    "type": "expired",
                    "severity": "critical",
                    "title": f"Expiry date passed: {item.name}",
                    "message": f"The registered expiry date was {item.expiry_date.isoformat()}.",
                    "food_item_id": item.id,
                })
            elif days_left <= EXPIRY_WARNING_DAYS:
                alerts.append({
                    "type": "expiring_soon",
                    "severity": "warning",
                    "title": f"Expiring soon: {item.name}",
                    "message": f"Registered expiry date is {item.expiry_date.isoformat()} ({days_left} day(s) remaining).",
                    "food_item_id": item.id,
                })

    latest = db.query(SensorReading).filter(SensorReading.temperature_c.isnot(None)).order_by(desc(SensorReading.recorded_at)).first()
    if latest and (latest.temperature_c < TEMP_MIN_C or latest.temperature_c > TEMP_MAX_C):
        alerts.append({
            "type": "temperature",
            "severity": "critical",
            "title": "Temperature outside configured band",
            "message": f"Latest reading is {latest.temperature_c:.1f} °C; configured band is {TEMP_MIN_C:g}–{TEMP_MAX_C:g} °C. Review the applicable storage guidance for your food.",
            "food_item_id": None,
        })
    return alerts


@app.get("/api/alerts", tags=["alerts"])
def get_alerts(db: Session = Depends(get_db)):
    return build_alerts(db)


@app.get("/api/notifications/status", tags=["alerts"])
def notification_status():
    return {"telegram_configured": telegram_configured(), "enabled": telegram_configured()}


@app.post("/api/notifications/test", tags=["alerts"])
def test_notification():
    sent, message = send_telegram_message("SmartFridge test notification: your Telegram connection is working.")
    if not sent:
        raise HTTPException(status_code=400, detail=message)
    return {"status": "sent", "message": message}


@app.get("/api/dashboard/summary", tags=["dashboard"])
def dashboard_summary(db: Session = Depends(get_db)):
    items = db.query(FoodItem).all()
    latest_temp = db.query(SensorReading).filter(SensorReading.temperature_c.isnot(None)).order_by(desc(SensorReading.recorded_at)).first()
    latest_weight = db.query(SensorReading).filter(SensorReading.tray_weight_g.isnot(None)).order_by(desc(SensorReading.recorded_at)).first()
    pending_events = db.query(WeightEvent).filter(WeightEvent.status == "pending").count()
    today = date.today()
    expired = sum(1 for item in items if item.expiry_date and item.expiry_date < today)
    expiring = sum(1 for item in items if item.expiry_date and 0 <= (item.expiry_date - today).days <= EXPIRY_WARNING_DAYS)
    low_stock = sum(1 for item in items if item.quantity <= item.min_quantity)
    return {
        "total_items": len(items),
        "low_stock_items": low_stock,
        "expiring_items": expiring,
        "expired_items": expired,
        "pending_weight_events": pending_events,
        "latest_temperature_c": latest_temp.temperature_c if latest_temp else None,
        "latest_temperature_at": latest_temp.recorded_at if latest_temp else None,
        "latest_tray_weight_g": latest_weight.tray_weight_g if latest_weight else None,
        "latest_tray_id": latest_weight.tray_id if latest_weight else None,
        "alert_count": len(build_alerts(db)),
    }
