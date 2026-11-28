from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Inventory(Base):
    __tablename__ = "inventories"
    __table_args__ = (
        CheckConstraint("available_qty >= 0", name="ck_inventories_available_nonnegative"),
        CheckConstraint("reserved_qty >= 0", name="ck_inventories_reserved_nonnegative"),
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), unique=True, nullable=False)
    available_qty: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False, default=0)
    reserved_qty: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )
    logs: Mapped[list["InventoryLog"]] = relationship(back_populates="inventory")


class InventoryLog(Base):
    __tablename__ = "inventory_logs"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_inventory_logs_quantity_positive"),)

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    inventory_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("inventories.id"), nullable=False)
    order_id: Mapped[int | None] = mapped_column(BIGINT(unsigned=True))
    change_type: Mapped[str] = mapped_column(
        Enum("IMPORT", "RESERVE", "DEDUCT", "RELEASE", name="inventory_change_type"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    inventory: Mapped[Inventory] = relationship(back_populates="logs")
