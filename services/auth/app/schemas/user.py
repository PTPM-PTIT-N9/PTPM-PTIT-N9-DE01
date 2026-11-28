from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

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
