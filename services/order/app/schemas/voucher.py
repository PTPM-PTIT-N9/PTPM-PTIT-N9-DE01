from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.response import ORMModel


class VoucherFields(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    discount_type: Literal["PERCENT", "FIXED"]
    discount_value: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    min_order_value: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=15, decimal_places=2)
    usage_limit: int = Field(gt=0, le=4_294_967_295)
    expired_at: datetime

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Mã voucher không được để trống")
        return normalized

    @field_validator("discount_type", mode="before")
    @classmethod
    def normalize_discount_type(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("expired_at")
    @classmethod
    def normalize_expired_at(cls, value: datetime) -> datetime:
        # MySQL DATETIME is timezone-naive; treat naive inputs as UTC and normalize aware inputs to UTC.
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    @model_validator(mode="after")
    def validate_percentage(self):
        if self.discount_type == "PERCENT" and self.discount_value > Decimal("100"):
            raise ValueError("Mức giảm theo phần trăm không được vượt quá 100")
        return self


class VoucherCreate(VoucherFields):
    pass


class VoucherUpdate(VoucherFields):
    pass


class VoucherPublic(ORMModel):
    id: int
    code: str
    discount_type: str
    discount_value: Decimal
    min_order_value: Decimal
    usage_limit: int
    used_count: int
    expired_at: datetime


class VoucherCheckRequest(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    order_amount: Decimal = Field(ge=0, max_digits=15, decimal_places=2)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Mã voucher không được để trống")
        return normalized


class VoucherCalculation(BaseModel):
    voucher_id: int
    code: str
    discount_type: str
    discount_value: Decimal
    order_amount: Decimal
    discount_amount: Decimal
    final_amount: Decimal
