from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.response import ORMModel


class OrderCreate(BaseModel):
    shipping_address: str = Field(min_length=1, max_length=2000)
    receiver_phone: str = Field(pattern=r"^0[0-9]{9}$")
    payment_method: Literal["COD", "VNPAY_SANDBOX", "MOMO_SANDBOX"]
    voucher_code: str | None = Field(default=None, max_length=30)

    @field_validator("shipping_address")
    @classmethod
    def normalize_shipping_address(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Địa chỉ giao hàng không được để trống")
        return normalized

    @field_validator("voucher_code")
    @classmethod
    def normalize_voucher_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        return normalized or None


class OrderItemPublic(ORMModel):
    id: int
    order_id: int
    product_id: int
    product_name: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal


class OrderPublic(ORMModel):
    id: int
    order_code: str
    user_id: int
    voucher_id: int | None
    shipping_address: str
    receiver_phone: str
    total_amount: Decimal
    discount_amount: Decimal
    final_amount: Decimal
    status: str
    created_at: datetime
    items: list[OrderItemPublic]


class OrderCreateResult(BaseModel):
    order: OrderPublic
    payment_url: str | None = None
    transaction_code: str | None = None


class OrderStatusUpdate(BaseModel):
    status: Literal["CONFIRMED", "SHIPPING", "COMPLETED", "CANCELLED"]


class OrderListData(BaseModel):
    items: list[OrderPublic]
    total: int
    skip: int
    limit: int
