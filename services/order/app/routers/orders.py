import logging
import os
import secrets
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies.auth import CurrentUser, bearer_scheme, get_current_user
from app.models.order import Cart, CartItem, Order, OrderItem, Voucher
from app.schemas.orders import OrderCreate, OrderCreateResult, OrderPublic
from app.schemas.response import ApiResponse
from app.voucher_rules import get_valid_voucher

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/orders", tags=["orders"])

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://127.0.0.1:8002").rstrip("/")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://127.0.0.1:8005").rstrip("/")
PRODUCT_BATCH_PATH = "/api/v1/products/batch"
INVENTORY_RESERVE_PATH = "/api/v1/inventories/reserve"
INVENTORY_RELEASE_PATH = "/api/v1/inventories/release"
PAYMENT_CREATE_PATH = "/api/v1/payments/create"
SERVICE_TIMEOUT_SECONDS = 8.0
MAX_ORDER_ITEMS = 100


def _request_service_data(
    url: str,
    payload: dict,
    authorization: str,
    service_name: str,
    *,
    preserve_inventory_conflicts: bool = False,
) -> dict:
    try:
        response = httpx.post(
            url,
            json=payload,
            headers={"Authorization": authorization},
            timeout=SERVICE_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Không thể kết nối {service_name}",
        ) from exc

    if preserve_inventory_conflicts and response.status_code in {
        status.HTTP_404_NOT_FOUND,
        status.HTTP_409_CONFLICT,
    }:
        try:
            detail = response.json().get("detail", "Không thể giữ tồn kho")
        except (ValueError, AttributeError):
            detail = "Không thể giữ tồn kho"
        raise HTTPException(status_code=response.status_code, detail=detail)

    if response.is_error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"{service_name} trả về lỗi khi xử lý yêu cầu",
        )

    try:
        response_body = response.json()
        data = response_body["data"]
        if response_body.get("success") is not True or not isinstance(data, dict):
            raise ValueError("Invalid service response")
        return data
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"{service_name} trả về dữ liệu không hợp lệ",
        ) from exc


def _fetch_order_products(product_ids: list[int], authorization: str) -> dict[int, dict]:
    data = _request_service_data(
        f"{PRODUCT_SERVICE_URL}{PRODUCT_BATCH_PATH}",
        {"product_ids": product_ids},
        authorization,
        "Product Service",
    )
    products = data.get("products")
    missing_ids = data.get("missing_ids")
    if not isinstance(products, list) or not isinstance(missing_ids, list):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Product Service trả về dữ liệu không hợp lệ")
    if missing_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Có sản phẩm trong giỏ không còn tồn tại")

    product_map: dict[int, dict] = {}
    try:
        for product in products:
            product_id = product["id"]
            name = product["name"]
            price = Decimal(str(product["price"]))
            product_status = product["status"]
            if (
                isinstance(product_id, bool)
                or not isinstance(product_id, int)
                or not isinstance(name, str)
                or not name.strip()
                or not price.is_finite()
                or price < 0
                or not isinstance(product_status, str)
            ):
                raise ValueError("Invalid product data")
            product_map[product_id] = {
                "name": name,
                "price": price,
                "status": product_status,
            }
    except (InvalidOperation, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Product Service trả về dữ liệu không hợp lệ") from exc

    if set(product_map) != set(product_ids):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Product Service thiếu sản phẩm trong kết quả")
    if any(product_map[product_id]["status"] != "ACTIVE" for product_id in product_ids):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Giỏ hàng có sản phẩm đã ngừng kinh doanh")
    return product_map


def _new_order_code() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"ORD-{timestamp}-{secrets.token_hex(5).upper()}"


def _mark_order_failed(db: Session, order_id: int, voucher_id: int | None) -> None:
    db.rollback()
    try:
        order = db.get(Order, order_id)
        if order is not None:
            order.status = "FAILED"
        if voucher_id is not None:
            voucher = db.scalar(select(Voucher).where(Voucher.id == voucher_id).with_for_update())
            if voucher is not None and voucher.used_count > 0:
                voucher.used_count -= 1
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to mark order %s as failed and release voucher usage", order_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể cập nhật trạng thái đơn hàng sau lỗi tích hợp",
        )


def _release_reserved_items(
    reserved_items: list[tuple[int, int]],
    order_id: int,
    authorization: str,
) -> bool:
    all_released = True
    for product_id, quantity in reversed(reserved_items):
        try:
            _request_service_data(
                f"{INVENTORY_SERVICE_URL}{INVENTORY_RELEASE_PATH}",
                {"product_id": product_id, "quantity": quantity, "order_id": order_id},
                authorization,
                "Inventory Service",
                preserve_inventory_conflicts=True,
            )
        except HTTPException:
            all_released = False
            logger.exception("Could not release product %s for failed order %s", product_id, order_id)
    return all_released


def _clear_checked_out_cart_items(
    db: Session,
    user_id: int,
    cart_snapshot: list[tuple[int, int, int]],
) -> None:
    try:
        cart_id = db.scalar(select(Cart.id).where(Cart.user_id == user_id))
        if cart_id is None:
            return
        for item_id, product_id, quantity in cart_snapshot:
            item = db.scalar(
                select(CartItem).where(
                    CartItem.id == item_id,
                    CartItem.cart_id == cart_id,
                    CartItem.product_id == product_id,
                    CartItem.quantity == quantity,
                )
            )
            if item is not None:
                db.delete(item)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Order succeeded but cart cleanup failed for user %s", user_id)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[OrderCreateResult])
def create_order(
    payload: OrderCreate,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "CUSTOMER":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chỉ khách hàng mới được đặt đơn")
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token is required")
    authorization = f"{credentials.scheme} {credentials.credentials}"

    cart = db.scalar(
        select(Cart)
        .where(Cart.user_id == current_user.user_id)
        .options(selectinload(Cart.items))
        .with_for_update()
    )
    if cart is None or not cart.items:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Giỏ hàng đang trống")
    if len(cart.items) > MAX_ORDER_ITEMS:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Đơn hàng vượt quá 100 loại sản phẩm")

    cart_snapshot = [(item.id, item.product_id, item.quantity) for item in cart.items]
    db.rollback()

    product_ids = [product_id for _, product_id, _ in cart_snapshot]
    product_map = _fetch_order_products(product_ids, authorization)
    total_amount = sum(
        (product_map[product_id]["price"] * quantity for _, product_id, quantity in cart_snapshot),
        start=Decimal("0.00"),
    ).quantize(Decimal("0.01"))

    voucher: Voucher | None = None
    discount_amount = Decimal("0.00")
    if payload.voucher_code is not None:
        voucher, discount_amount = get_valid_voucher(
            db,
            payload.voucher_code,
            total_amount,
            lock=True,
        )
    final_amount = total_amount - discount_amount

    order = Order(
        order_code=_new_order_code(),
        user_id=current_user.user_id,
        voucher_id=voucher.id if voucher is not None else None,
        shipping_address=payload.shipping_address,
        receiver_phone=payload.receiver_phone,
        total_amount=total_amount,
        discount_amount=discount_amount,
        final_amount=final_amount,
        status="PENDING_PAYMENT",
        items=[
            OrderItem(
                product_id=product_id,
                product_name=product_map[product_id]["name"],
                unit_price=product_map[product_id]["price"],
                quantity=quantity,
                subtotal=product_map[product_id]["price"] * quantity,
            )
            for _, product_id, quantity in cart_snapshot
        ],
    )
    if voucher is not None:
        voucher.used_count += 1
    db.add(order)
    try:
        db.commit()
        db.refresh(order)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể tạo đơn hàng do dữ liệu bị trùng hoặc không hợp lệ",
        ) from exc

    reserved_items: list[tuple[int, int]] = []
    try:
        for _, product_id, quantity in cart_snapshot:
            _request_service_data(
                f"{INVENTORY_SERVICE_URL}{INVENTORY_RESERVE_PATH}",
                {"product_id": product_id, "quantity": quantity, "order_id": order.id},
                authorization,
                "Inventory Service",
                preserve_inventory_conflicts=True,
            )
            reserved_items.append((product_id, quantity))
    except HTTPException as exc:
        inventory_released = _release_reserved_items(reserved_items, order.id, authorization)
        _mark_order_failed(db, order.id, order.voucher_id)
        if not inventory_released:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Giữ hàng thất bại và có tồn kho chưa được hoàn trả; cần đối soát đơn hàng",
            ) from exc
        raise

    try:
        payment_data = _request_service_data(
            f"{PAYMENT_SERVICE_URL}{PAYMENT_CREATE_PATH}",
            {
                "order_id": order.id,
                "amount": str(order.final_amount),
                "payment_method": payload.payment_method,
            },
            authorization,
            "Payment Service",
        )
        payment_url = payment_data.get("payment_url")
        transaction_code = payment_data.get("transaction_code")
        if payload.payment_method != "COD" and (not isinstance(payment_url, str) or not payment_url.strip()):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Payment Service không trả về đường dẫn thanh toán",
            )
        if payment_url is not None and not isinstance(payment_url, str):
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Payment Service trả về link không hợp lệ")
        if transaction_code is not None and not isinstance(transaction_code, str):
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Payment Service trả về mã giao dịch không hợp lệ")
    except HTTPException as exc:
        inventory_released = _release_reserved_items(reserved_items, order.id, authorization)
        _mark_order_failed(db, order.id, order.voucher_id)
        if not inventory_released:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Tạo giao dịch thất bại và có tồn kho chưa được hoàn trả; cần đối soát đơn hàng",
            ) from exc
        raise

    order_result = OrderPublic.model_validate(order)
    _clear_checked_out_cart_items(db, current_user.user_id, cart_snapshot)
    return ApiResponse(
        success=True,
        code="ORDER_CREATED",
        message="Tạo đơn hàng thành công",
        data=OrderCreateResult(
            order=order_result,
            payment_url=payment_url,
            transaction_code=transaction_code,
        ),
    )
