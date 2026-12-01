import hashlib
import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies.auth import JWT_SECRET_KEY
from app.inventory_client import deduct_inventory_lines, release_inventory_lines
from app.models.order import Order, Voucher
from app.schemas.orders import OrderPublic
from app.schemas.payment import PaymentWebhookRequest
from app.schemas.response import ApiResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/orders/internal", tags=["payment webhooks"])


def _expected_signature(payload: PaymentWebhookRequest) -> str:
    amount_text = format(payload.amount, ".2f")
    message = (
        f"{payload.order_id}\n{payload.transaction_code}\n{payload.status}\n{amount_text}"
    ).encode("utf-8")
    return hmac.new(JWT_SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


@router.post("/payment-webhook", response_model=ApiResponse[OrderPublic])
def receive_payment_webhook(
    payload: PaymentWebhookRequest,
    payment_signature: str = Header(alias="X-Payment-Signature"),
    db: Session = Depends(get_db),
):
    if not hmac.compare_digest(payment_signature, _expected_signature(payload)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Payment webhook signature is invalid",
        )

    order = db.scalar(
        select(Order)
        .where(Order.id == payload.order_id)
        .options(selectinload(Order.items))
        .with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")
    if payload.amount != order.final_amount:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Số tiền thanh toán không khớp với đơn hàng",
        )

    target_status = "CONFIRMED" if payload.status == "SUCCESS" else "FAILED"
    if order.status == target_status:
        return ApiResponse(
            success=True,
            code="PAYMENT_WEBHOOK_ALREADY_PROCESSED",
            message="Kết quả thanh toán đã được xử lý trước đó",
            data=OrderPublic.model_validate(order),
        )
    if order.status != "PENDING_PAYMENT":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Không thể xử lý kết quả thanh toán cho đơn ở trạng thái {order.status}",
        )

    order_lines = [(item.product_id, item.quantity) for item in order.items]
    if payload.status == "SUCCESS":
        updated_lines = deduct_inventory_lines(order_lines, order.id)
        if len(updated_lines) != len(order_lines):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Chưa trừ được toàn bộ tồn kho; có thể gửi lại webhook để tiếp tục",
            )
    else:
        updated_lines = release_inventory_lines(order_lines, order.id)
        if len(updated_lines) != len(order_lines):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Chưa hoàn được toàn bộ tồn kho; có thể gửi lại webhook để tiếp tục",
            )
        if order.voucher_id is not None:
            voucher = db.scalar(
                select(Voucher).where(Voucher.id == order.voucher_id).with_for_update()
            )
            if voucher is not None and voucher.used_count > 0:
                voucher.used_count -= 1

    order.status = target_status
    try:
        db.commit()
        db.refresh(order)
    except Exception as exc:
        db.rollback()
        logger.exception("Could not persist payment result for order %s", order.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể lưu trạng thái đơn hàng sau khi cập nhật tồn kho",
        ) from exc

    return ApiResponse(
        success=True,
        code="PAYMENT_WEBHOOK_PROCESSED",
        message="Đã cập nhật đơn hàng và tồn kho theo kết quả thanh toán",
        data=OrderPublic.model_validate(order),
    )
