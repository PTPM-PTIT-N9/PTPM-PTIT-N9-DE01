from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from passlib.context import CryptContext

from app.database import get_db
from app.dependencies.auth import CurrentUser, get_current_user, require_admin, require_manager
from app.models.user import User
from app.schemas.response import ApiResponse
from app.schemas.token import AccessTokenData, LoginRequest
from app.schemas.user import UserPublic, UserRegister
from app.security import create_access_token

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


@router.post(
    "/login",
    response_model=ApiResponse[AccessTokenData],
    responses={401: {"description": "Thông tin đăng nhập không chính xác"}, 403: {"description": "Tài khoản đã bị khóa"}},
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not password_context.verify(payload.password, user.password_hash):
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "success": False,
                "code": "INVALID_CREDENTIALS",
                "message": "Email hoặc mật khẩu không chính xác",
                "data": None,
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "success": False,
                "code": "ACCOUNT_DISABLED",
                "message": "Tài khoản đã bị khóa",
                "data": None,
            },
        )

    token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
    )
    return ApiResponse(
        success=True,
        code="LOGIN_SUCCESS",
        message="Đăng nhập thành công",
        data=AccessTokenData(access_token=token, expires_in=expires_in),
    )


@router.get("/me", response_model=ApiResponse[CurrentUser])
def get_my_token_identity(current_user: CurrentUser = Depends(get_current_user)):
    return ApiResponse(
        success=True,
        code="AUTHENTICATED",
        message="Token hợp lệ",
        data=current_user,
    )


@router.get("/admin-check", response_model=ApiResponse[dict[str, str]])
def admin_check(current_user: CurrentUser = Depends(require_admin)):
    return ApiResponse(
        success=True,
        code="ADMIN_AUTHORIZED",
        message="Tài khoản có quyền Admin",
        data={"role": current_user.role},
    )


@router.get("/manager-check", response_model=ApiResponse[dict[str, str]])
def manager_check(current_user: CurrentUser = Depends(require_manager)):
    return ApiResponse(
        success=True,
        code="MANAGER_AUTHORIZED",
        message="Tài khoản có quyền Manager",
        data={"role": current_user.role},
    )
