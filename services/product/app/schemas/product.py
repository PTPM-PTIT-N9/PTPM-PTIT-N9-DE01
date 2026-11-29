from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.response import ORMModel


class ProductCreate(BaseModel):
    category_id: int = Field(gt=0)
    sku: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    price: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    image_url: str | None = Field(default=None, max_length=500)
    status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized or not all(char.isascii() and (char.isalnum() or char in "._-") for char in normalized):
            raise ValueError("SKU chỉ được chứa chữ cái không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang")
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Tên sản phẩm không được để trống")
        return normalized

    @field_validator("description", "image_url")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ProductUpdate(ProductCreate):
    pass


class ProductPublic(ORMModel):
    id: int
    category_id: int
    sku: str
    name: str
    description: str | None
    price: Decimal
    image_url: str | None
    status: str
    created_at: datetime


class ProductPage(BaseModel):
    items: list[ProductPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class ProductBatchRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=100)

    @field_validator("product_ids")
    @classmethod
    def validate_and_deduplicate_ids(cls, values: list[int]) -> list[int]:
        if any(product_id <= 0 for product_id in values):
            raise ValueError("product_ids phải chứa các số nguyên dương")
        return list(dict.fromkeys(values))


class ProductBatchItem(ORMModel):
    id: int
    category_id: int
    sku: str
    name: str
    price: Decimal
    status: str


class ProductBatchData(BaseModel):
    products: list[ProductBatchItem]
    missing_ids: list[int]
