from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class RevenueBucket(BaseModel):
    period: str
    revenue: Decimal


class TopSellingProduct(BaseModel):
    product_id: int
    product_name: str
    sold_quantity: int
    revenue: Decimal


class OrderAnalyticsData(BaseModel):
    period: Literal["day", "month"]
    start_date: date | None
    end_date: date | None
    total_orders: int
    total_revenue: Decimal
    revenue_by_period: list[RevenueBucket]
    top_products: list[TopSellingProduct]
