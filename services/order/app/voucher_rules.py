from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.order import Voucher

CENT = Decimal("0.01")


def get_valid_voucher(
    db: Session,
    code: str,
    order_amount: Decimal,
    *,
    lock: bool = False,
) -> tuple[Voucher, Decimal]:
    statement = select(Voucher).where(Voucher.code == code)
    if lock:
        statement = statement.with_for_update()
    voucher = db.scalar(statement)
    if voucher is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voucher không hợp lệ hoặc không tồn tại")

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if voucher.expired_at <= now_utc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voucher đã hết hạn")
    if voucher.used_count >= voucher.usage_limit:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voucher đã hết lượt sử dụng")
    if order_amount < voucher.min_order_value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Giá trị đơn hàng chưa đạt mức tối thiểu")

    if voucher.discount_type == "PERCENT":
        discount_amount = (order_amount * voucher.discount_value / Decimal("100")).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    else:
        discount_amount = voucher.discount_value

    return voucher, min(discount_amount, order_amount)
