import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies.auth import CurrentUser, bearer_scheme, get_current_user, require_admin
from app.inventory_client import release_inventory_lines, reserve_inventory_line
from app.models.order import Order
from app.schemas.orders import OrderListData, OrderPublic, OrderStatusUpdate
from app.schemas.response import ApiResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/orders", tags=["orders"])

ALLOWED_CANCELLATION_STATUSES = {"PENDING_PAYMENT", "CONFIRMED"}
NEXT_STATUS = {
    "PENDING_PAYMENT": "CONFIRMED",
    "CONFIRMED": "SHIPPING",
    "SHIPPING": "COMPLETED",
}


def _get_order(db: Session, order_id: int, *, lock: bool = False) -> Order:
    statement = select(Order).where(Order.id == order_id).options(selectinload(Order.items))
    if lock:
        statement = statement.with_for_update()
    order = db.scalar(statement)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")
    return order


def _require_customer(current_user: CurrentUser) -> None:
    if current_user.role != "CUSTOMER":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chức năng này chỉ dành cho khách hàng")


def _check_customer_owns_order(order: Order, current_user: CurrentUser) -> None:
    if current_user.user_id != order.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")


def _order_list(db: Session, *, skip: int, limit: int, user_id: int | None) -> OrderListData:
    conditions = [Order.user_id == user_id] if user_id is not None else []
    total = db.scalar(select(func.count()).select_from(Order).where(*conditions)) or 0
    orders = db.scalars(
        select(Order)
        .where(*conditions)
        .options(selectinload(Order.items))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return OrderListData(
        items=[OrderPublic.model_validate(order) for order in orders],
        total=total,
        skip=skip,
        limit=limit,
    )


def _restore_released_inventory(
    released_items: list[tuple[int, int]],
    order_id: int,
    authorization: str,
) -> bool:
    restored = True
    for product_id, quantity in released_items:
        try:
            reserve_inventory_line(product_id, quantity, order_id, authorization)
        except HTTPException:
            restored = False
            logger.exception("Could not restore released stock for product %s, order %s", product_id, order_id)
    return restored


def _cancel_order(order: Order, db: Session, authorization: str) -> Order:
    if order.status == "CANCELLED":
        return order
    if order.status not in ALLOWED_CANCELLATION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Chỉ có thể hủy đơn đang chờ thanh toán hoặc đã xác nhận, chưa giao hàng",
        )

    order_lines = [(item.product_id, item.quantity) for item in order.items]
    released_items = release_inventory_lines(order_lines, order.id, authorization)
    if len(released_items) != len(order_lines):
        inventory_restored = _restore_released_inventory(released_items, order.id, authorization)
        db.rollback()
        if not inventory_restored:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Hoàn tồn kho không hoàn tất; đơn chưa được hủy và cần đối soát kho",
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service không hoàn được toàn bộ tồn kho; đơn chưa được hủy",
        )

    order.status = "CANCELLED"
    try:
        db.commit()
        db.refresh(order)
    except Exception as exc:
        db.rollback()
        inventory_restored = _restore_released_inventory(order_lines, order.id, authorization)
        if not inventory_restored:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Không lưu được trạng thái hủy và không khôi phục được toàn bộ tồn kho; cần đối soát",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không lưu được trạng thái hủy; tồn kho đã được khôi phục",
        ) from exc
    return order


@router.get("/my-orders", response_model=ApiResponse[OrderListData])
def list_my_orders(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_customer(current_user)
    return ApiResponse(
        success=True,
        code="ORDERS_RETRIEVED",
        message="Lấy lịch sử đơn hàng thành công",
        data=_order_list(db, skip=skip, limit=limit, user_id=current_user.user_id),
    )


@router.get("", response_model=ApiResponse[OrderListData])
def list_all_orders(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(
        success=True,
        code="ORDERS_RETRIEVED",
        message="Lấy danh sách đơn hàng thành công",
        data=_order_list(db, skip=skip, limit=limit, user_id=None),
    )


@router.get("/{order_id}", response_model=ApiResponse[OrderPublic])
def get_order_detail(
    order_id: int,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = _get_order(db, order_id)
    if current_user.role == "CUSTOMER":
        _check_customer_owns_order(order, current_user)
    elif current_user.role != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền xem đơn hàng")
    return ApiResponse(
        success=True,
        code="ORDER_RETRIEVED",
        message="Lấy chi tiết đơn hàng thành công",
        data=OrderPublic.model_validate(order),
    )


@router.patch("/{order_id}/cancel", response_model=ApiResponse[OrderPublic])
def cancel_my_order(
    order_id: int,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_customer(current_user)
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token is required")
    order = _get_order(db, order_id, lock=True)
    _check_customer_owns_order(order, current_user)
    order = _cancel_order(order, db, f"{credentials.scheme} {credentials.credentials}")
    return ApiResponse(
        success=True,
        code="ORDER_CANCELLED",
        message="Đã hủy đơn hàng và hoàn tồn kho",
        data=OrderPublic.model_validate(order),
    )


@router.patch("/{order_id}/status", response_model=ApiResponse[OrderPublic])
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token is required")
    order = _get_order(db, order_id, lock=True)
    if payload.status == "CANCELLED":
        order = _cancel_order(order, db, f"{credentials.scheme} {credentials.credentials}")
    elif NEXT_STATUS.get(order.status) != payload.status:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Không thể chuyển đơn từ {order.status} sang {payload.status}",
        )
    else:
        order.status = payload.status
        try:
            db.commit()
            db.refresh(order)
        except Exception as exc:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không thể cập nhật trạng thái đơn hàng") from exc

    return ApiResponse(
        success=True,
        code="ORDER_STATUS_UPDATED",
        message="Cập nhật trạng thái đơn hàng thành công",
        data=OrderPublic.model_validate(order),
    )
