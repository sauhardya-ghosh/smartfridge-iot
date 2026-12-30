"""Request and response models."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FoodCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="Other", max_length=60)
    quantity: float = Field(default=1, ge=0)
    unit: str = Field(default="pcs", max_length=24)
    min_quantity: float = Field(default=1, ge=0)
    expiry_date: date | None = None
    tray_id: str | None = Field(default=None, max_length=50)
    unit_weight_g: float | None = Field(default=None, gt=0)


class FoodUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, max_length=60)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=24)
    min_quantity: float | None = Field(default=None, ge=0)
    expiry_date: date | None = None
    tray_id: str | None = Field(default=None, max_length=50)
    unit_weight_g: float | None = Field(default=None, gt=0)


class FoodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: str
    quantity: float
    unit: str
    min_quantity: float
    expiry_date: date | None
    tray_id: str | None
    unit_weight_g: float | None
    created_at: datetime
    updated_at: datetime


class SensorReadingCreate(BaseModel):
    tray_id: str = Field(default="main-tray", min_length=1, max_length=50)
    temperature_c: float | None = Field(default=None, ge=-40, le=85)
    tray_weight_g: float | None = Field(default=None, ge=0, le=100000)
    door_open: bool | None = None
    source: str = Field(default="esp32", max_length=30)


class SensorReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    recorded_at: datetime
    tray_id: str
    temperature_c: float | None
    tray_weight_g: float | None
    door_open: bool | None
    source: str


class QuantityChange(BaseModel):
    quantity: float = Field(gt=0)
    note: str | None = Field(default=None, max_length=300)


class WeightEventResolve(BaseModel):
    action: Literal["add", "remove", "dismiss"]
    food_item_id: int | None = None
    quantity: float | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=300)


class WeightEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tray_id: str
    previous_weight_g: float
    current_weight_g: float
    delta_weight_g: float
    detected_at: datetime
    status: str
    resolved_action: str | None
    food_item_id: int | None
    quantity_changed: float | None
