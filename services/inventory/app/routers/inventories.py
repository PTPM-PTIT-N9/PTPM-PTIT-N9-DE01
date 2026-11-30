from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, require_admin
from app.models.inventory import Inventory, InventoryLog
from app.schemas.inventory import (
    InventoryDeductRequest,
    InventoryImportRequest,
    InventoryLogPublic,
    InventoryPublic,
    InventoryReleaseRequest,
    InventoryReserveRequest,
)
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/inventories", tags=["inventories"])


@router.get("/{inventory_id}/logs", response_model=ApiResponse[list[InventoryLogPublic]])
def get_inventory_logs(
    inventory_id: int,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    inventory = db.get(Inventory, inventory_id)
    if inventory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thông tin tồn kho")

    logs = db.scalars(
        select(InventoryLog)
        .where(InventoryLog.inventory_id == inventory_id)
        .order_by(InventoryLog.created_at.desc(), InventoryLog.id.desc())
    ).all()
    return ApiResponse(
        success=True,
        code="INVENTORY_LOGS_FOUND",
        message="Inventory movement history retrieved successfully",
        data=[InventoryLogPublic.model_validate(log) for log in logs],
    )


@router.get("", response_model=ApiResponse[InventoryPublic])
def get_inventory(product_id: int = Query(gt=0), db: Session = Depends(get_db)):
    inventory = db.scalar(select(Inventory).where(Inventory.product_id == product_id))
    if inventory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thông tin tồn kho")

    return ApiResponse(
        success=True,
        code="INVENTORY_FOUND",
        message="Inventory retrieved successfully",
        data=InventoryPublic.model_validate(inventory),
    )


@router.post("", response_model=ApiResponse[InventoryPublic])
def import_inventory(
    payload: InventoryImportRequest,
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    inventory = db.scalar(
        select(Inventory).where(Inventory.product_id == payload.product_id).with_for_update()
    )
    if inventory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thông tin tồn kho")

    inventory.available_qty += payload.quantity
    db.add(
        InventoryLog(
            inventory_id=inventory.id,
            change_type="IMPORT",
            quantity=payload.quantity,
            note=payload.note,
        )
    )
    try:
        db.commit()
        db.refresh(inventory)
    except Exception:
        db.rollback()
        raise

    return ApiResponse(
        success=True,
        code="INVENTORY_IMPORTED",
        message="Stock imported successfully",
        data=InventoryPublic.model_validate(inventory),
    )


@router.post("/reserve", response_model=ApiResponse[InventoryPublic])
def reserve_inventory(payload: InventoryReserveRequest, db: Session = Depends(get_db)):
    inventory = db.scalar(
        select(Inventory).where(Inventory.product_id == payload.product_id).with_for_update()
    )
    if inventory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thông tin tồn kho")

    if inventory.available_qty < payload.quantity:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Số lượng tồn kho khả dụng không đủ")

    inventory.available_qty -= payload.quantity
    inventory.reserved_qty += payload.quantity
    db.add(
        InventoryLog(
            inventory_id=inventory.id,
            order_id=payload.order_id,
            change_type="RESERVE",
            quantity=payload.quantity,
        )
    )
    try:
        db.commit()
        db.refresh(inventory)
    except Exception:
        db.rollback()
        raise

    return ApiResponse(
        success=True,
        code="INVENTORY_RESERVED",
        message="Stock reserved successfully",
        data=InventoryPublic.model_validate(inventory),
    )


@router.post("/deduct", response_model=ApiResponse[InventoryPublic])
def deduct_inventory(payload: InventoryDeductRequest, db: Session = Depends(get_db)):
    inventory = db.scalar(
        select(Inventory).where(Inventory.product_id == payload.product_id).with_for_update()
    )
    if inventory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thông tin tồn kho")

    if inventory.reserved_qty < payload.quantity:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Số lượng tồn kho đang giữ chỗ không đủ")

    inventory.reserved_qty -= payload.quantity
    db.add(
        InventoryLog(
            inventory_id=inventory.id,
            order_id=payload.order_id,
            change_type="DEDUCT",
            quantity=payload.quantity,
        )
    )
    try:
        db.commit()
        db.refresh(inventory)
    except Exception:
        db.rollback()
        raise

    return ApiResponse(
        success=True,
        code="INVENTORY_DEDUCTED",
        message="Reserved stock deducted successfully",
        data=InventoryPublic.model_validate(inventory),
    )


@router.post("/release", response_model=ApiResponse[InventoryPublic])
def release_inventory(payload: InventoryReleaseRequest, db: Session = Depends(get_db)):
    inventory = db.scalar(
        select(Inventory).where(Inventory.product_id == payload.product_id).with_for_update()
    )
    if inventory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thông tin tồn kho")

    if inventory.reserved_qty < payload.quantity:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Số lượng tồn kho đang giữ chỗ không đủ")

    inventory.reserved_qty -= payload.quantity
    inventory.available_qty += payload.quantity
    db.add(
        InventoryLog(
            inventory_id=inventory.id,
            order_id=payload.order_id,
            change_type="RELEASE",
            quantity=payload.quantity,
        )
    )
    try:
        db.commit()
        db.refresh(inventory)
    except Exception:
        db.rollback()
        raise

    return ApiResponse(
        success=True,
        code="INVENTORY_RELEASED",
        message="Reserved stock released successfully",
        data=InventoryPublic.model_validate(inventory),
    )
