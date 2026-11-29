import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, bearer_scheme, require_manager
from app.models.product import Category, Product
from app.schemas.product import ProductCreate, ProductPublic, ProductUpdate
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


@router.get("", response_model=ApiResponse[list[ProductPublic]])
def list_products(
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    products = db.scalars(select(Product).order_by(Product.id)).all()
    return ApiResponse(
        success=True,
        code="PRODUCTS_RETRIEVED",
        message="Lấy danh sách sản phẩm thành công",
        data=[ProductPublic.model_validate(product) for product in products],
    )


@router.get("/{product_id}", response_model=ApiResponse[ProductPublic])
def get_product(
    product_id: int,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    product = _get_product_or_404(product_id, db)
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
