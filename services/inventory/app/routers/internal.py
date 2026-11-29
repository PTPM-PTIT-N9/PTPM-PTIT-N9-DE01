from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, require_manager
from app.models.inventory import Inventory
from app.schemas.inventory import InventoryInitializeRequest, InventoryPublic
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/inventories/internal", tags=["inventory-internal"])


@router.post("/initialize", response_model=ApiResponse[InventoryPublic])
def initialize_inventory(
    payload: InventoryInitializeRequest,
    current_user: CurrentUser = Depends(require_manager),
    db: Session = Depends(get_db),
):
    inventory = db.scalar(select(Inventory).where(Inventory.product_id == payload.product_id))
    if inventory is not None:
        return ApiResponse(
            success=True,
            code="INVENTORY_ALREADY_INITIALIZED",
            message="Bản ghi tồn kho đã tồn tại",
            data=InventoryPublic.model_validate(inventory),
        )

    inventory = Inventory(product_id=payload.product_id, available_qty=0, reserved_qty=0)
    db.add(inventory)
    try:
        db.commit()
        db.refresh(inventory)
    except IntegrityError as exc:
        db.rollback()
        inventory = db.scalar(select(Inventory).where(Inventory.product_id == payload.product_id))
        if inventory is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Không thể khởi tạo tồn kho cho sản phẩm",
            ) from exc
        return ApiResponse(
            success=True,
            code="INVENTORY_ALREADY_INITIALIZED",
            message="Bản ghi tồn kho đã tồn tại",
            data=InventoryPublic.model_validate(inventory),
        )

    return ApiResponse(
        success=True,
        code="INVENTORY_INITIALIZED",
        message="Đã khởi tạo tồn kho bằng 0",
        data=InventoryPublic.model_validate(inventory),
    )
