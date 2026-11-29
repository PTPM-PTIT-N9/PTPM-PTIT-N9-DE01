from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.response import ORMModel


class UserRegister(BaseModel):
    email: EmailStr = Field(max_length=150)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=r"^0[0-9]{9}$", min_length=10, max_length=10)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Họ tên phải có ít nhất 2 ký tự")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_bcrypt_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Mật khẩu không được dài quá 72 byte khi mã hóa bcrypt")
        return value


class UserPublic(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    role: str
    is_active: bool
    created_at: datetime


class UserProfileUpdate(BaseModel):
    phone: str | None = Field(default=None, pattern=r"^0[0-9]{9}$", min_length=10, max_length=10)
    address: str | None = Field(default=None, max_length=1000)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("address")
    @classmethod
    def normalize_address(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        return normalized or None

    @model_validator(mode="after")
    def require_a_field(self):
        if not self.model_fields_set:
            raise ValueError("Cần cập nhật ít nhất một trường hồ sơ")
        return self


class UserProfile(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    address: str | None
    role: str
    is_active: bool
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserRoleUpdate(BaseModel):
    role: Literal["CUSTOMER", "MANAGER", "ADMIN"]
