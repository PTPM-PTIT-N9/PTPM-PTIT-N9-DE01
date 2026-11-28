from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from passlib.context import CryptContext

from app.database import get_db
from app.models.user import User
from app.schemas.response import ApiResponse
from app.schemas.user import UserPublic, UserRegister

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[UserPublic],
    responses={409: {"description": "Email đã được đăng ký"}},
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    existing_user = db.scalar(select(User.id).where(User.email == email))
    if existing_user is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "code": "EMAIL_ALREADY_EXISTS",
                "message": "Email đã được đăng ký",
                "data": None,
            },
        )

    user = User(
        email=email,
        password_hash=password_context.hash(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role="CUSTOMER",
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        # The unique index is the final guard if two registrations race.
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "code": "EMAIL_ALREADY_EXISTS",
                "message": "Email đã được đăng ký",
                "data": None,
            },
        )

    return ApiResponse(
        success=True,
        code="USER_REGISTERED",
        message="Đăng ký tài khoản thành công",
        data=UserPublic.model_validate(user),
    )
