from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, get_current_user, require_admin
from app.models.order import Order, Voucher
from app.schemas.response import ApiResponse
from app.schemas.voucher import (
    VoucherCalculation,
    VoucherCheckRequest,
    VoucherCreate,
    VoucherPublic,
    VoucherUpdate,
)

router = APIRouter(prefix="/api/v1/vouchers", tags=["vouchers"])
CENT = Decimal("0.01")


def _get_voucher_or_404(voucher_id: int, db: Session) -> Voucher:
    voucher = db.get(Voucher, voucher_id)
    if voucher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy voucher")
    return voucher


def _validate_expiration(expired_at: datetime) -> None:
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if expired_at <= now_utc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Thời hạn voucher phải ở tương lai")


def _commit_unique_code(db: Session, voucher: Voucher, duplicate_message: str) -> None:
    db.add(voucher)
    try:
        db.commit()
        db.refresh(voucher)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=duplicate_message) from exc


@router.post("/validate", response_model=ApiResponse[VoucherCalculation])
def validate_voucher(
    payload: VoucherCheckRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voucher = db.scalar(select(Voucher).where(Voucher.code == payload.code))
    if voucher is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voucher không hợp lệ hoặc không tồn tại")

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if voucher.expired_at <= now_utc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voucher đã hết hạn")
    if voucher.used_count >= voucher.usage_limit:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voucher đã hết lượt sử dụng")
    if payload.order_amount < voucher.min_order_value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Giá trị đơn hàng chưa đạt mức tối thiểu")

    if voucher.discount_type == "PERCENT":
        discount_amount = (payload.order_amount * voucher.discount_value / Decimal("100")).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    else:
        discount_amount = voucher.discount_value
    discount_amount = min(discount_amount, payload.order_amount)

    return ApiResponse(
        success=True,
        code="VOUCHER_VALID",
        message="Voucher hợp lệ",
        data=VoucherCalculation(
            voucher_id=voucher.id,
            code=voucher.code,
            discount_type=voucher.discount_type,
            discount_value=voucher.discount_value,
            order_amount=payload.order_amount,
            discount_amount=discount_amount,
            final_amount=payload.order_amount - discount_amount,
        ),
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[VoucherPublic])
def create_voucher(
    payload: VoucherCreate,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _validate_expiration(payload.expired_at)
    voucher = Voucher(**payload.model_dump(), used_count=0)
    _commit_unique_code(db, voucher, "Mã voucher đã tồn tại")
    return ApiResponse(success=True, code="VOUCHER_CREATED", message="Tạo voucher thành công", data=VoucherPublic.model_validate(voucher))


@router.get("", response_model=ApiResponse[list[VoucherPublic]])
def list_vouchers(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    vouchers = db.scalars(select(Voucher).order_by(Voucher.id.desc()).offset(skip).limit(limit)).all()
    return ApiResponse(
        success=True,
        code="VOUCHERS_RETRIEVED",
        message="Lấy danh sách voucher thành công",
        data=[VoucherPublic.model_validate(voucher) for voucher in vouchers],
    )


@router.get("/{voucher_id}", response_model=ApiResponse[VoucherPublic])
def get_voucher(
    voucher_id: int,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    voucher = _get_voucher_or_404(voucher_id, db)
    return ApiResponse(success=True, code="VOUCHER_RETRIEVED", message="Lấy voucher thành công", data=VoucherPublic.model_validate(voucher))


@router.put("/{voucher_id}", response_model=ApiResponse[VoucherPublic])
def update_voucher(
    voucher_id: int,
    payload: VoucherUpdate,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    voucher = _get_voucher_or_404(voucher_id, db)
    _validate_expiration(payload.expired_at)
    if payload.usage_limit < voucher.used_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Giới hạn sử dụng không được nhỏ hơn số lượt đã dùng",
        )

    for field, value in payload.model_dump().items():
        setattr(voucher, field, value)
    _commit_unique_code(db, voucher, "Mã voucher đã tồn tại")
    return ApiResponse(success=True, code="VOUCHER_UPDATED", message="Cập nhật voucher thành công", data=VoucherPublic.model_validate(voucher))


@router.delete("/{voucher_id}", response_model=ApiResponse[dict[str, int]])
def delete_voucher(
    voucher_id: int,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    voucher = _get_voucher_or_404(voucher_id, db)
    referenced_order = db.scalar(select(Order.id).where(Order.voucher_id == voucher_id).limit(1))
    if referenced_order is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể xóa voucher đã được dùng trong đơn hàng",
        )

    db.delete(voucher)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể xóa voucher đã được dùng trong đơn hàng",
        ) from exc
    return ApiResponse(
        success=True,
        code="VOUCHER_DELETED",
        message="Xóa voucher thành công",
        data={"id": voucher_id},
    )
