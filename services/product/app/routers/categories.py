from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, require_manager
from app.models.product import Category, Product
from app.schemas.category import CategoryCreate, CategoryPublic, CategoryUpdate
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/categories", tags=["categories"])


def _get_category_or_404(category_id: int, db: Session) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy danh mục")
    return category


def _slug_conflict(exc: IntegrityError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Slug danh mục đã tồn tại",
    )


@router.get("", response_model=ApiResponse[list[CategoryPublic]])
def list_categories(db: Session = Depends(get_db)):
    categories = db.scalars(select(Category).order_by(Category.id)).all()
    return ApiResponse(
        success=True,
        code="CATEGORIES_RETRIEVED",
        message="Lấy danh sách danh mục thành công",
        data=[CategoryPublic.model_validate(category) for category in categories],
    )


@router.get("/{category_id}", response_model=ApiResponse[CategoryPublic])
def get_category(category_id: int, db: Session = Depends(get_db)):
    category = _get_category_or_404(category_id, db)
    return ApiResponse(
        success=True,
        code="CATEGORY_RETRIEVED",
        message="Lấy danh mục thành công",
        data=CategoryPublic.model_validate(category),
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[CategoryPublic],
    responses={409: {"description": "Slug danh mục đã tồn tại"}},
)
def create_category(
    payload: CategoryCreate,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    category = Category(**payload.model_dump(), is_active=True)
    db.add(category)
    try:
        db.commit()
        db.refresh(category)
    except IntegrityError as exc:
        db.rollback()
        raise _slug_conflict(exc) from exc
    return ApiResponse(
        success=True,
        code="CATEGORY_CREATED",
        message="Tạo danh mục thành công",
        data=CategoryPublic.model_validate(category),
    )


@router.put(
    "/{category_id}",
    response_model=ApiResponse[CategoryPublic],
    responses={404: {"description": "Không tìm thấy danh mục"}, 409: {"description": "Slug đã tồn tại"}},
)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    category = _get_category_or_404(category_id, db)
    for field, value in payload.model_dump().items():
        setattr(category, field, value)
    try:
        db.commit()
        db.refresh(category)
    except IntegrityError as exc:
        db.rollback()
        raise _slug_conflict(exc) from exc
    return ApiResponse(
        success=True,
        code="CATEGORY_UPDATED",
        message="Cập nhật danh mục thành công",
        data=CategoryPublic.model_validate(category),
    )


@router.delete(
    "/{category_id}",
    response_model=ApiResponse[dict[str, int]],
    responses={400: {"description": "Danh mục đang có sản phẩm hoạt động hoặc còn được sản phẩm tham chiếu"}},
)
def delete_category(
    category_id: int,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    category = _get_category_or_404(category_id, db)
    has_active_products = db.scalar(
        select(Product.id).where(
            Product.category_id == category_id,
            Product.status == "ACTIVE",
        ).limit(1)
    )
    if has_active_products is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không thể xóa danh mục đang có sản phẩm hoạt động",
        )

    db.delete(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không thể xóa danh mục còn được sản phẩm tham chiếu; hãy chuyển hoặc xóa sản phẩm trước",
        ) from exc
    return ApiResponse(
        success=True,
        code="CATEGORY_DELETED",
        message="Xóa danh mục thành công",
        data={"id": category_id},
    )
