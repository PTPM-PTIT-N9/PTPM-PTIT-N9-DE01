from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


PaymentMethod = Literal["COD", "VNPAY_SANDBOX", "MOMO_SANDBOX"]


class PaymentCreateRequest(BaseModel):
    order_id: int = Field(gt=0)
    amount: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    payment_method: PaymentMethod


class PaymentCreateData(BaseModel):
    transaction_code: str
    payment_url: str | None
