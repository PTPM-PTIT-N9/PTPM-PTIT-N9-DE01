from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )
    items: Mapped[list["CartItem"]] = relationship(back_populates="cart", cascade="all, delete-orphan")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_cart_items_quantity_positive"),
        UniqueConstraint("cart_id", "product_id", name="uq_cart_items_cart_product"),
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    cart_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("carts.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), nullable=False)
    quantity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    cart: Mapped[Cart] = relationship(back_populates="items")


class Voucher(Base):
    __tablename__ = "vouchers"
    __table_args__ = (
        CheckConstraint("discount_value > 0", name="ck_vouchers_discount_positive"),
        CheckConstraint("min_order_value >= 0", name="ck_vouchers_min_order_nonnegative"),
        CheckConstraint("used_count <= usage_limit", name="ck_vouchers_usage_count"),
    )

    id: Mapped[int] = mapped_column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    discount_type: Mapped[str] = mapped_column(Enum("PERCENT", "FIXED", name="discount_type"), nullable=False)
    discount_value: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    min_order_value: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, default=0)
    usage_limit: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    used_count: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False, default=0)
    expired_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "total_amount >= 0 AND discount_amount >= 0 AND final_amount >= 0",
            name="ck_orders_amounts_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    order_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), nullable=False)
    voucher_id: Mapped[int | None] = mapped_column(INTEGER(unsigned=True), ForeignKey("vouchers.id"))
    shipping_address: Mapped[str] = mapped_column(Text, nullable=False)
    receiver_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, default=0)
    final_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum(
            "PENDING_PAYMENT", "CONFIRMED", "SHIPPING", "COMPLETED", "CANCELLED", "FAILED",
            name="order_status",
        ),
        nullable=False,
        default="PENDING_PAYMENT",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())
    voucher: Mapped[Voucher | None] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("unit_price >= 0 AND quantity > 0 AND subtotal >= 0", name="ck_order_items_values"),
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    order: Mapped[Order] = relationship(back_populates="items")
