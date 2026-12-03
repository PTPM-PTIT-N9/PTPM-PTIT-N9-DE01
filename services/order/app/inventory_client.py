import hashlib
import hmac
import logging
import os

import httpx
from fastapi import HTTPException, status

from app.dependencies.auth import JWT_SECRET_KEY

logger = logging.getLogger(__name__)
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
INVENTORY_TIMEOUT_SECONDS = 8.0
INTERNAL_INVENTORY_TOKEN = hmac.new(
    JWT_SECRET_KEY.encode("utf-8"),
    b"soa-store:inventory:internal:v1",
    hashlib.sha256,
).hexdigest()


def _post_inventory_action(path: str, payload: dict, authorization: str | None = None) -> None:
    headers = {"X-Internal-Service-Token": INTERNAL_INVENTORY_TOKEN}
    if authorization is not None:
        headers["Authorization"] = authorization
    try:
        response = httpx.post(
            f"{INVENTORY_SERVICE_URL}{path}",
            json=payload,
            headers=headers,
            timeout=INVENTORY_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Không thể kết nối Inventory Service",
        ) from exc

    if response.status_code in {status.HTTP_404_NOT_FOUND, status.HTTP_409_CONFLICT}:
        try:
            detail = response.json().get("detail", "Không thể cập nhật tồn kho")
        except (ValueError, AttributeError):
            detail = "Không thể cập nhật tồn kho"
        raise HTTPException(status_code=response.status_code, detail=detail)
    if response.is_error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Inventory Service trả về lỗi")

    try:
        response_body = response.json()
        if response_body.get("success") is not True or not isinstance(response_body.get("data"), dict):
            raise ValueError("Invalid inventory response")
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service trả về dữ liệu không hợp lệ",
        ) from exc


def release_inventory_lines(
    order_lines: list[tuple[int, int]],
    order_id: int,
    authorization: str | None = None,
) -> list[tuple[int, int]]:
    released: list[tuple[int, int]] = []
    for product_id, quantity in reversed(order_lines):
        try:
            _post_inventory_action(
                "/api/v1/inventories/release",
                {"product_id": product_id, "quantity": quantity, "order_id": order_id},
                authorization,
            )
            released.append((product_id, quantity))
        except HTTPException:
            logger.exception("Could not release product %s for order %s", product_id, order_id)
    return released


def deduct_inventory_lines(
    order_lines: list[tuple[int, int]],
    order_id: int,
) -> list[tuple[int, int]]:
    deducted: list[tuple[int, int]] = []
    for product_id, quantity in order_lines:
        try:
            _post_inventory_action(
                "/api/v1/inventories/deduct",
                {"product_id": product_id, "quantity": quantity, "order_id": order_id},
            )
            deducted.append((product_id, quantity))
        except HTTPException:
            logger.exception("Could not deduct product %s for order %s", product_id, order_id)
    return deducted


def reserve_inventory_line(
    product_id: int,
    quantity: int,
    order_id: int,
    authorization: str,
) -> None:
    _post_inventory_action(
        "/api/v1/inventories/reserve",
        {"product_id": product_id, "quantity": quantity, "order_id": order_id},
        authorization,
    )
