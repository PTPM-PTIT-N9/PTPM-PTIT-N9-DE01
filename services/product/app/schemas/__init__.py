"""Pydantic request and response schemas for Product Service."""
from app.schemas.category import CategoryCreate, CategoryPublic, CategoryUpdate
from app.schemas.product import ProductCreate, ProductPublic, ProductUpdate

__all__ = [
    "CategoryCreate",
    "CategoryPublic",
    "CategoryUpdate",
    "ProductCreate",
    "ProductPublic",
    "ProductUpdate",
]
