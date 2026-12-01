from decimal import Decimal
from urllib.parse import urlencode
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, get_current_user
from app.models.payment import Payment
from app.schemas.payment import PaymentCreateData, PaymentCreateRequest
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])

SANDBOX_PAYMENT_URLS = {
    "VNPAY_SANDBOX": "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
    "MOMO_SANDBOX": "https://test-payment.momo.vn/v2/gateway/pay",
}


def _payment_url(method: str, transaction_code: str, amount: Decimal) -> str | None:
    base_url = SANDBOX_PAYMENT_URLS.get(method)
    if base_url is None:
        return None

    return f"{base_url}?{urlencode({'transaction_code': transaction_code, 'amount': str(amount)})}"


@router.post(
    "/create",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[PaymentCreateData],
)
def create_payment(
    payload: PaymentCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing_payment = db.scalar(
        select(Payment.id).where(Payment.order_id == payload.order_id)
    )
    if existing_payment is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Đơn hàng đã có giao dịch thanh toán",
        )

    transaction_code = f"PAY-{uuid4().hex.upper()}"
    payment = Payment(
        order_id=payload.order_id,
        transaction_code=transaction_code,
        amount=payload.amount,
        payment_method=payload.payment_method,
        status="PENDING",
    )
    db.add(payment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể tạo giao dịch cho đơn hàng này",
        ) from exc

    return ApiResponse(
        success=True,
        code="PAYMENT_CREATED",
        message="Tạo giao dịch thanh toán thành công",
        data=PaymentCreateData(
            transaction_code=transaction_code,
            payment_url=_payment_url(
                payload.payment_method,
                transaction_code,
                payload.amount,
            ),
        ),
    )
