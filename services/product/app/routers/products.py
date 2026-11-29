import os
import math
from decimal import Decimal
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import (
    CurrentUser,
    bearer_scheme,
    get_current_user,
    get_optional_current_user,
    require_manager,
)
from app.models.product import Category, Product
from app.schemas.product import (
    ProductBatchData,
    ProductBatchItem,
    ProductBatchRequest,
    ProductCreate,
    ProductPage,
    ProductPublic,
    ProductUpdate,
)
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/products", tags=["products"])
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
INVENTORY_INIT_PATH = "/api/v1/inventories/internal/initialize"
INVENTORY_TIMEOUT_SECONDS = 5.0


def _get_product_or_404(product_id: int, db: Session) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm")
    return product


def _validate_category(category_id: int, db: Session) -> None:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy danh mục")
    if not category.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Danh mục đang bị vô hiệu hóa")


def _create_inventory_record(product_id: int, credentials: HTTPAuthorizationCredentials | None) -> None:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token is required")
    try:
        response = httpx.post(
            f"{INVENTORY_SERVICE_URL}{INVENTORY_INIT_PATH}",
            json={"product_id": product_id},
            headers={"Authorization": f"Bearer {credentials.credentials}"},
            timeout=INVENTORY_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service không thể khởi tạo tồn kho cho sản phẩm",
        ) from exc


@router.get("", response_model=ApiResponse[ProductPage])
def list_products(
    keyword: str | None = Query(default=None, max_length=200),
    category_id: int | None = Query(default=None, gt=0),
    min_price: Decimal | None = Query(default=None, ge=0, max_digits=15, decimal_places=2),
    max_price: Decimal | None = Query(default=None, ge=0, max_digits=15, decimal_places=2),
    sort_by: Literal["created_at", "name", "price", "sku"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    include_inactive: bool = Query(default=False),
    current_user: CurrentUser | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="min_price không được lớn hơn max_price")
    if include_inactive and (current_user is None or current_user.role != "MANAGER"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Manager role is required")

    conditions = []
    if not include_inactive:
        conditions.append(Product.status == "ACTIVE")
    normalized_keyword = keyword.strip() if keyword else ""
    if normalized_keyword:
        pattern = f"%{normalized_keyword}%"
        conditions.append(or_(Product.name.ilike(pattern), Product.sku.ilike(pattern)))
    if category_id is not None:
        conditions.append(Product.category_id == category_id)
    if min_price is not None:
        conditions.append(Product.price >= min_price)
    if max_price is not None:
        conditions.append(Product.price <= max_price)

    total = db.scalar(select(func.count()).select_from(Product).where(*conditions)) or 0
    sort_column = getattr(Product, sort_by)
    order_expression = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    products = db.scalars(
        select(Product)
        .where(*conditions)
        .order_by(order_expression, Product.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ApiResponse(
        success=True,
        code="PRODUCTS_RETRIEVED",
        message="Lấy danh sách sản phẩm thành công",
        data=ProductPage(
            items=[ProductPublic.model_validate(product) for product in products],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=math.ceil(total / page_size) if total else 0,
        ),
    )


@router.post(
    "/batch",
    response_model=ApiResponse[ProductBatchData],
    responses={401: {"description": "Bearer token is required or invalid"}},
)
def get_products_batch(
    payload: ProductBatchRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    products_by_id = {
        product.id: product
        for product in db.scalars(select(Product).where(Product.id.in_(payload.product_ids))).all()
    }
    products = [
        ProductBatchItem.model_validate(products_by_id[product_id])
        for product_id in payload.product_ids
        if product_id in products_by_id
    ]
    missing_ids = [product_id for product_id in payload.product_ids if product_id not in products_by_id]
    return ApiResponse(
        success=True,
        code="PRODUCT_BATCH_RETRIEVED",
        message="Lấy thông tin sản phẩm hàng loạt thành công",
        data=ProductBatchData(products=products, missing_ids=missing_ids),
    )


@router.get("/{product_id}", response_model=ApiResponse[ProductPublic])
def get_product(
    product_id: int,
    current_user: CurrentUser | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    product = _get_product_or_404(product_id, db)
    if product.status != "ACTIVE" and (current_user is None or current_user.role != "MANAGER"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm")
    return ApiResponse(
        success=True,
        code="PRODUCT_RETRIEVED",
        message="Lấy sản phẩm thành công",
        data=ProductPublic.model_validate(product),
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[ProductPublic],
    responses={
        400: {"description": "Danh mục không hoạt động"},
        404: {"description": "Không tìm thấy danh mục"},
        409: {"description": "SKU đã tồn tại"},
        502: {"description": "Không khởi tạo được tồn kho"},
    },
)
def create_product(
    payload: ProductCreate,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    _validate_category(payload.category_id, db)
    product = Product(**payload.model_dump())
    db.add(product)
    try:
        db.commit()
        db.refresh(product)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU đã tồn tại") from exc

    try:
        _create_inventory_record(product.id, credentials)
    except HTTPException:
        try:
            db.delete(product)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise

    return ApiResponse(
        success=True,
        code="PRODUCT_CREATED",
        message="Tạo sản phẩm và khởi tạo tồn kho thành công",
        data=ProductPublic.model_validate(product),
    )


@router.put(
    "/{product_id}",
    response_model=ApiResponse[ProductPublic],
    responses={400: {"description": "Danh mục không hoạt động"}, 404: {"description": "Không tìm thấy sản phẩm"}, 409: {"description": "SKU đã tồn tại"}},
)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    product = _get_product_or_404(product_id, db)
    _validate_category(payload.category_id, db)
    for field, value in payload.model_dump().items():
        setattr(product, field, value)
    try:
        db.commit()
        db.refresh(product)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU đã tồn tại") from exc
    return ApiResponse(
        success=True,
        code="PRODUCT_UPDATED",
        message="Cập nhật sản phẩm thành công",
        data=ProductPublic.model_validate(product),
    )


@router.delete("/{product_id}", response_model=ApiResponse[ProductPublic])
def delete_product(
    product_id: int,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    product = _get_product_or_404(product_id, db)
    product.status = "INACTIVE"
    db.commit()
    db.refresh(product)
    return ApiResponse(
        success=True,
        code="PRODUCT_DEACTIVATED",
        message="Đã ngừng kinh doanh sản phẩm",
        data=ProductPublic.model_validate(product),
    )
