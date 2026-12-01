from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.response import ORMModel


class CartItemAdd(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class CartItemUpdate(BaseModel):
    quantity: int = Field(gt=0)


class CartItemPublic(ORMModel):
    id: int
    cart_id: int
    product_id: int
    quantity: int


class CartPublic(ORMModel):
    id: int
    user_id: int
    created_at: datetime
    updated_at: datetime
    items: list[CartItemPublic]
