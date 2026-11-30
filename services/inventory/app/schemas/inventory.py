from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.response import ORMModel


class InventoryInitializeRequest(BaseModel):
    product_id: int = Field(gt=0)


class InventoryImportRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    note: str | None = Field(default=None, max_length=255)


class InventoryPublic(ORMModel):
    id: int
    product_id: int
    available_qty: int
    reserved_qty: int
    updated_at: datetime
