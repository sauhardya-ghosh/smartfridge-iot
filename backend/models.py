"""SQLAlchemy models for inventory, sensor history and audit records."""
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class FoodItem(Base):
    __tablename__ = "food_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False, default="Other")
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=1)
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="pcs")
    min_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=1)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    tray_id: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    unit_weight_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    tray_id: Mapped[str] = mapped_column(String(50), nullable=False, default="main-tray", index=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    tray_weight_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    door_open: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="esp32")


class WeightEvent(Base):
    __tablename__ = "weight_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tray_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    previous_weight_g: Mapped[float] = mapped_column(Float, nullable=False)
    current_weight_g: Mapped[float] = mapped_column(Float, nullable=False)
    delta_weight_g: Mapped[float] = mapped_column(Float, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    resolved_action: Mapped[str | None] = mapped_column(String(20), nullable=True)
    food_item_id: Mapped[int | None] = mapped_column(ForeignKey("food_items.id", ondelete="SET NULL"), nullable=True)
    quantity_changed: Mapped[float | None] = mapped_column(Float, nullable=True)


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    food_item_id: Mapped[int | None] = mapped_column(ForeignKey("food_items.id", ondelete="SET NULL"), nullable=True, index=True)
    food_name: Mapped[str] = mapped_column(String(120), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity_delta: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(300), nullable=False)
