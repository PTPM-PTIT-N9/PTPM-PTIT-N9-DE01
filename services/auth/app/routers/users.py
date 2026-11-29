from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, get_current_user, require_admin
from app.models.user import User
from app.schemas.response import ApiResponse
from app.schemas.user import UserProfile, UserProfileUpdate, UserPublic, UserRoleUpdate, UserStatusUpdate

router = APIRouter(prefix="/api/v1/users", tags=["users"])


def _get_user_or_404(user_id: int, db: Session) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người dùng")
    return user


@router.get("", response_model=ApiResponse[list[UserPublic]])
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.scalars(
        select(User).order_by(User.id).offset(skip).limit(limit)
    ).all()
    return ApiResponse(
        success=True,
        code="USERS_RETRIEVED",
        message="Lấy danh sách người dùng thành công",
        data=[UserPublic.model_validate(user) for user in users],
    )


@router.get("/profile", response_model=ApiResponse[UserProfile])
def get_profile(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(current_user.user_id, db)
    return ApiResponse(
        success=True,
        code="PROFILE_RETRIEVED",
        message="Lấy hồ sơ thành công",
        data=UserProfile.model_validate(user),
    )


@router.put("/profile", response_model=ApiResponse[UserProfile])
def update_profile(
    payload: UserProfileUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(current_user.user_id, db)
    for field in payload.model_fields_set:
        setattr(user, field, getattr(payload, field))
    db.commit()
    db.refresh(user)
    return ApiResponse(
        success=True,
        code="PROFILE_UPDATED",
        message="Cập nhật hồ sơ thành công",
        data=UserProfile.model_validate(user),
    )


@router.patch(
    "/{user_id}/status",
    response_model=ApiResponse[UserPublic],
    responses={400: {"description": "Admin không thể tự khóa tài khoản của mình"}},
)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if user_id == current_user.user_id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin không thể tự khóa tài khoản của mình",
        )

    user = _get_user_or_404(user_id, db)
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return ApiResponse(
        success=True,
        code="USER_STATUS_UPDATED",
        message="Đã cập nhật trạng thái tài khoản",
        data=UserPublic.model_validate(user),
    )




@router.patch("/{user_id}/role", response_model=ApiResponse[UserPublic])
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if user_id == current_user.user_id and payload.role != current_user.role:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin không thể tự thay đổi vai trò của mình",
        )

    user = _get_user_or_404(user_id, db)
    user.role = payload.role
    db.commit()
    db.refresh(user)
    return ApiResponse(
        success=True,
        code="USER_ROLE_UPDATED",
        message="Đã cập nhật vai trò người dùng",
        data=UserPublic.model_validate(user),
    )
