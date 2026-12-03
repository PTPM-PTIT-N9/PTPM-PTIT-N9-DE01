import hashlib
import hmac
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import (
    CurrentUser,
    JWT_SECRET_KEY,
    bearer_scheme,
    get_current_user,
)
from app.models.payment import Payment
from app.schemas.payment import (
    PaymentCreateData,
    PaymentCreateRequest,
    PaymentLookupData,
    PaymentSandboxData,
    PaymentSandboxResultRequest,
)
from app.schemas.response import ApiResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/payments", tags=["payments"])

ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://127.0.0.1:8004").rstrip("/")
ORDER_PAYMENT_WEBHOOK_PATH = "/api/v1/orders/internal/payment-webhook"
PAYMENT_SANDBOX_PAGE_URL = os.getenv(
    "PAYMENT_SANDBOX_PAGE_URL",
    "http://localhost:8080/payment-sandbox.html",
)
SERVICE_TIMEOUT_SECONDS = 8.0


def _payment_url(method: str, transaction_code: str) -> str | None:
    if method == "COD":
        return None

    return f"{PAYMENT_SANDBOX_PAGE_URL}?{urlencode({'transaction_code': transaction_code})}"


def _webhook_signature(order_id: int, transaction_code: str, payment_status: str, amount: Decimal) -> str:
    amount_text = format(amount, ".2f")
    message = f"{order_id}\n{transaction_code}\n{payment_status}\n{amount_text}".encode("utf-8")
    return hmac.new(JWT_SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _notify_order_service(payment: Payment, payment_status: str) -> None:
    payload = {
        "order_id": payment.order_id,
        "transaction_code": payment.transaction_code,
        "status": payment_status,
        "amount": format(payment.amount, ".2f"),
    }
    try:
        response = httpx.post(
            f"{ORDER_SERVICE_URL}{ORDER_PAYMENT_WEBHOOK_PATH}",
            json=payload,
            headers={
                "X-Payment-Signature": _webhook_signature(
                    payment.order_id,
                    payment.transaction_code,
                    payment_status,
                    payment.amount,
                )
            },
            timeout=SERVICE_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        logger.exception("Could not notify Order Service for payment %s", payment.transaction_code)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Không thể kết nối Order Service; có thể thử gửi lại kết quả Sandbox",
        ) from exc

    if response.is_error:
        logger.error(
            "Order Service rejected payment webhook %s with status %s",
            payment.transaction_code,
            response.status_code,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service chưa xử lý được kết quả thanh toán; có thể thử gửi lại",
        )

    try:
        response_body = response.json()
        if response_body.get("success") is not True:
            raise ValueError("Order Service did not accept the webhook")
    except (ValueError, TypeError, AttributeError) as exc:
        logger.exception("Order Service returned an invalid webhook response")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service trả về phản hồi không hợp lệ",
        ) from exc


def _verify_order_access(
    order_id: int,
    authorization: str,
) -> dict:
    try:
        response = httpx.get(
            f"{ORDER_SERVICE_URL}/api/v1/orders/{order_id}",
            headers={"Authorization": authorization},
            timeout=SERVICE_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        logger.exception("Could not verify access to order %s", order_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Không thể xác minh quyền truy cập đơn hàng",
        ) from exc

    if response.status_code in {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN}:
        raise HTTPException(
            status_code=response.status_code,
            detail="Không có quyền tra cứu giao dịch của đơn hàng này",
        )
    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy đơn hàng",
        )
    if response.is_error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service trả về lỗi khi xác minh đơn hàng",
        )

    try:
        response_body = response.json()
        order_data = response_body["data"]
        if (
            response_body.get("success") is not True
            or not isinstance(order_data, dict)
            or order_data.get("id") != order_id
        ):
            raise ValueError("Invalid Order Service response")
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service trả về dữ liệu không hợp lệ",
        ) from exc
    return order_data


@router.post(
    "/create",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[PaymentCreateData],
)
def create_payment(
    payload: PaymentCreateRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "CUSTOMER":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chỉ khách hàng mới được tạo giao dịch")
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token is required")

    order_data = _verify_order_access(
        payload.order_id,
        f"{credentials.scheme} {credentials.credentials}",
    )
    try:
        order_amount = Decimal(str(order_data["final_amount"]))
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service trả về dữ liệu đơn hàng không hợp lệ",
        )
    if not order_amount.is_finite() or order_amount < 0:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service trả về dữ liệu đơn hàng không hợp lệ",
        )
    if order_data.get("user_id") != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")
    if order_data.get("status") != "PENDING_PAYMENT" or payload.amount != order_amount:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Đơn hàng không chờ thanh toán hoặc số tiền không khớp",
        )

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
            payment_url=_payment_url(payload.payment_method, transaction_code),
        ),
    )


@router.get(
    "/lookup",
    response_model=ApiResponse[PaymentLookupData],
)
def lookup_payment(
    order_id: int | None = Query(default=None, gt=0),
    transaction_code: str | None = Query(default=None, min_length=1, max_length=64),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"CUSTOMER", "ADMIN"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ khách hàng hoặc Admin được tra cứu giao dịch",
        )
    if (order_id is None) == (transaction_code is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cần truyền chính xác một trong order_id hoặc transaction_code",
        )
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token is required",
        )

    statement = select(Payment)
    if order_id is not None:
        statement = statement.where(Payment.order_id == order_id)
    else:
        statement = statement.where(Payment.transaction_code == transaction_code)
    payment = db.scalar(statement)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giao dịch thanh toán")

    authorization = f"{credentials.scheme} {credentials.credentials}"
    _verify_order_access(payment.order_id, authorization)
    return ApiResponse(
        success=True,
        code="PAYMENT_LOOKUP_FOUND",
        message="Tra cứu giao dịch thanh toán thành công",
        data=PaymentLookupData.model_validate(payment),
    )


@router.get(
    "/sandbox/{transaction_code}",
    response_model=ApiResponse[PaymentSandboxData],
)
def get_sandbox_payment(
    transaction_code: str,
    db: Session = Depends(get_db),
):
    payment = db.scalar(
        select(Payment).where(Payment.transaction_code == transaction_code)
    )
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giao dịch thanh toán")

    return ApiResponse(
        success=True,
        code="PAYMENT_SANDBOX_SESSION_FOUND",
        message="Lấy thông tin giao dịch Sandbox thành công",
        data=PaymentSandboxData.model_validate(payment),
    )


@router.post(
    "/sandbox/{transaction_code}/result",
    response_model=ApiResponse[PaymentSandboxData],
)
def submit_sandbox_result(
    transaction_code: str,
    payload: PaymentSandboxResultRequest,
    db: Session = Depends(get_db),
):
    payment = db.scalar(
        select(Payment)
        .where(Payment.transaction_code == transaction_code)
        .with_for_update()
    )
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giao dịch thanh toán")
    if payment.payment_method == "COD":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Đơn COD không sử dụng trang Sandbox",
        )
    if payment.status not in {"PENDING", payload.status}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Giao dịch đã được xử lý với kết quả khác",
        )

    if payment.status == "PENDING":
        payment.status = payload.status
        if payload.status == "SUCCESS":
            payment.paid_at = datetime.now(timezone.utc).replace(tzinfo=None)
        try:
            db.commit()
            db.refresh(payment)
        except Exception:
            db.rollback()
            raise

    _notify_order_service(payment, payload.status)
    return ApiResponse(
        success=True,
        code="PAYMENT_RESULT_PROCESSED",
        message="Kết quả thanh toán đã được chuyển đến Order Service",
        data=PaymentSandboxData.model_validate(payment),
    )
