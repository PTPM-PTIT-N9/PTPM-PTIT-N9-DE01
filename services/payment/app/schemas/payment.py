from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.response import ORMModel


PaymentMethod = Literal["COD", "VNPAY_SANDBOX", "MOMO_SANDBOX"]


class PaymentCreateRequest(BaseModel):
    order_id: int = Field(gt=0)
    amount: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    payment_method: PaymentMethod


class PaymentCreateData(BaseModel):
    transaction_code: str
    payment_url: str | None


class PaymentSandboxData(ORMModel):
    transaction_code: str
    order_id: int
    amount: Decimal
    payment_method: PaymentMethod
    status: Literal["PENDING", "SUCCESS", "FAILED", "REFUNDED"]


class PaymentLookupData(ORMModel):
    id: int
    order_id: int
    transaction_code: str
    amount: Decimal
    payment_method: PaymentMethod
    status: Literal["PENDING", "SUCCESS", "FAILED", "REFUNDED"]
    paid_at: datetime | None
    created_at: datetime


class PaymentSandboxResultRequest(BaseModel):
    status: Literal["SUCCESS", "FAILED"]
