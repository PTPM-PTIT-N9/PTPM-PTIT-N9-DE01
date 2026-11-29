from pydantic import BaseModel, Field, field_validator

from app.schemas.response import ORMModel


def _normalize_name(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("Tên danh mục không được để trống")
    return normalized


def _normalize_slug(value: str) -> str:
    normalized = value.strip().lower()
    if not normalized:
        raise ValueError("Slug không được để trống")
    if not all(char.isascii() and (char.islower() or char.isdigit() or char == "-") for char in normalized):
        raise ValueError("Slug chỉ được chứa chữ thường không dấu, số và dấu gạch ngang")
    if normalized.startswith("-") or normalized.endswith("-") or "--" in normalized:
        raise ValueError("Slug không được bắt đầu/kết thúc bằng dấu gạch ngang hoặc có dấu gạch ngang liên tiếp")
    return normalized


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=120)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _normalize_name(value)

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str) -> str:
        return _normalize_slug(value)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class CategoryUpdate(CategoryCreate):
    is_active: bool = True


class CategoryPublic(ORMModel):
    id: int
    name: str
    slug: str
    description: str | None
    is_active: bool
