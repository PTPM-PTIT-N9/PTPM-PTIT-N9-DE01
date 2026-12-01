from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class PaymentWebhookRequest(BaseModel):
    order_id: int = Field(gt=0)
    transaction_code: str = Field(min_length=1, max_length=64)
    status: Literal["SUCCESS", "FAILED"]
    amount: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
