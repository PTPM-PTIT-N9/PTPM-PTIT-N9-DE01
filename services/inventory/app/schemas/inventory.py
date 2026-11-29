from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.response import ORMModel


class InventoryInitializeRequest(BaseModel):
    product_id: int = Field(gt=0)


class InventoryPublic(ORMModel):
    id: int
    product_id: int
    available_qty: int
    reserved_qty: int
    updated_at: datetime
