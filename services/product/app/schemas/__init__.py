"""Pydantic request and response schemas for Product Service."""
from app.schemas.category import CategoryCreate, CategoryPublic, CategoryUpdate
from app.schemas.product import (
    ProductBatchData,
    ProductBatchItem,
    ProductBatchRequest,
    ProductCreate,
    ProductPage,
    ProductPublic,
    ProductUpdate,
)

__all__ = [
    "CategoryCreate",
    "CategoryPublic",
    "CategoryUpdate",
    "ProductCreate",
    "ProductBatchData",
    "ProductBatchItem",
    "ProductBatchRequest",
    "ProductPage",
    "ProductPublic",
    "ProductUpdate",
]
