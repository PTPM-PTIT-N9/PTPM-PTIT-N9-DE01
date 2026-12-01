import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies.auth import CurrentUser, get_current_user
from app.models.order import Cart, CartItem
from app.schemas.cart import CartItemAdd, CartItemUpdate, CartPublic
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/carts", tags=["carts"])
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
INVENTORY_TIMEOUT_SECONDS = 5.0


def _load_cart(db: Session, user_id: int, *, lock: bool = False) -> Cart | None:
    statement = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(selectinload(Cart.items))
    )
    if lock:
        statement = statement.with_for_update()
    return db.scalar(statement)


def _get_or_create_cart(db: Session, user_id: int, *, lock: bool = False) -> Cart:
    cart = _load_cart(db, user_id, lock=lock)
    if cart is not None:
        return cart

    cart = Cart(user_id=user_id)
    db.add(cart)
    try:
        db.commit()
    except IntegrityError:
        # Another request may have created this user's unique cart at the same time.
        db.rollback()
        cart = _load_cart(db, user_id, lock=lock)
        if cart is None:
            raise
        return cart
    cart = _load_cart(db, user_id, lock=lock)
    if cart is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không thể tạo giỏ hàng")
    return cart


def _inventory_available_quantity(product_id: int) -> int:
    try:
        response = httpx.get(
            f"{INVENTORY_SERVICE_URL}/api/v1/inventories",
            params={"product_id": product_id},
            timeout=INVENTORY_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service không thể kiểm tra tồn kho",
        ) from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm trong kho")
    if response.is_error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service trả về lỗi khi kiểm tra tồn kho",
        )

    try:
        payload = response.json()
        available_qty = payload["data"]["available_qty"]
        if (
            payload.get("success") is not True
            or isinstance(available_qty, bool)
            or not isinstance(available_qty, int)
            or available_qty < 0
        ):
            raise ValueError("Invalid inventory response")
        return available_qty
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service trả về dữ liệu tồn kho không hợp lệ",
        ) from exc


def _ensure_stock(product_id: int, requested_quantity: int) -> None:
    available_qty = _inventory_available_quantity(product_id)
    if requested_quantity > available_qty:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Số lượng tồn kho khả dụng không đủ",
        )


def _cart_response(cart: Cart, code: str, message: str) -> ApiResponse[CartPublic]:
    return ApiResponse(
        success=True,
        code=code,
        message=message,
        data=CartPublic.model_validate(cart),
    )


@router.get("", response_model=ApiResponse[CartPublic])
def get_cart(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, current_user.user_id)
    return _cart_response(cart, "CART_RETRIEVED", "Lấy giỏ hàng thành công")


@router.post("/items", response_model=ApiResponse[CartPublic])
def add_cart_item(
    payload: CartItemAdd,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, current_user.user_id, lock=True)
    item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.product_id == payload.product_id,
        )
    )
    new_quantity = payload.quantity + (item.quantity if item is not None else 0)
    _ensure_stock(payload.product_id, new_quantity)

    if item is None:
        item = CartItem(cart_id=cart.id, product_id=payload.product_id, quantity=payload.quantity)
        db.add(item)
    else:
        item.quantity = new_quantity
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    cart = _load_cart(db, current_user.user_id)
    if cart is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không thể tải giỏ hàng")
    return _cart_response(cart, "CART_ITEM_ADDED", "Thêm sản phẩm vào giỏ hàng thành công")


@router.patch("/items/{item_id}", response_model=ApiResponse[CartPublic])
def update_cart_item(
    item_id: int,
    payload: CartItemUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, current_user.user_id, lock=True)
    item = db.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm trong giỏ hàng")
    if payload.quantity > item.quantity:
        _ensure_stock(item.product_id, payload.quantity)

    item.quantity = payload.quantity
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    cart = _load_cart(db, current_user.user_id)
    if cart is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không thể tải giỏ hàng")
    return _cart_response(cart, "CART_ITEM_UPDATED", "Cập nhật giỏ hàng thành công")


@router.delete("/items/{item_id}", response_model=ApiResponse[CartPublic])
def remove_cart_item(
    item_id: int,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, current_user.user_id, lock=True)
    item = db.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm trong giỏ hàng")

    db.delete(item)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    cart = _load_cart(db, current_user.user_id)
    if cart is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không thể tải giỏ hàng")
    return _cart_response(cart, "CART_ITEM_REMOVED", "Đã xóa sản phẩm khỏi giỏ hàng")
