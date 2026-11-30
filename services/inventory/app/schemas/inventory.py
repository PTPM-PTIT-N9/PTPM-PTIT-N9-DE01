from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.response import ORMModel


class InventoryInitializeRequest(BaseModel):
    product_id: int = Field(gt=0)


class InventoryImportRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    note: str | None = Field(default=None, max_length=255)


class InventoryReserveRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    order_id: int | None = Field(default=None, gt=0)


class InventoryDeductRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    order_id: int = Field(gt=0)


class InventoryReleaseRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    order_id: int = Field(gt=0)


class InventoryPublic(ORMModel):
    id: int
    product_id: int
    available_qty: int
    reserved_qty: int
    updated_at: datetime


class InventoryLogPublic(ORMModel):
    id: int
    inventory_id: int
    order_id: int | None
    change_type: str
    quantity: int
    note: str | None
    created_at: datetime
