from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, Numeric, String, func
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount >= 0", name="ck_payments_amount_nonnegative"),)

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), unique=True, nullable=False)
    transaction_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(
        Enum("COD", "VNPAY_SANDBOX", "MOMO_SANDBOX", name="payment_method"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Enum("PENDING", "SUCCESS", "FAILED", "REFUNDED", name="payment_status"),
        nullable=False,
        default="PENDING",
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())
