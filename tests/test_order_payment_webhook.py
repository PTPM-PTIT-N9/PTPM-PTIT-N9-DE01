import sys
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "order"))
for module_name in list(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]

from app.database import Base
from app.models import Cart, CartItem, Voucher  # Keep all string-referenced models alive for mapper configuration.
from app.models.order import Order, OrderItem
from app.routers import payment_webhooks as webhook_module
from app.schemas.payment import PaymentWebhookRequest


class OrderPaymentWebhookTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.next_id = 100

        @event.listens_for(self.session, "before_flush")
        def assign_sqlite_bigint_ids(session, flush_context, instances):
            for item in session.new:
                if isinstance(item, (Order, OrderItem)) and item.id is None:
                    self.next_id += 1
                    item.id = self.next_id

        for order_id in (41, 42):
            self.session.add(
                Order(
                    id=order_id,
                    order_code=f"ORD-{order_id}",
                    user_id=12,
                    shipping_address="Test address",
                    receiver_phone="0912345678",
                    total_amount=Decimal("1250.00"),
                    discount_amount=Decimal("0.00"),
                    final_amount=Decimal("1250.00"),
                    status="PENDING_PAYMENT",
                    created_at=datetime.now(),
                    items=[
                        OrderItem(
                            product_id=8,
                            product_name="Test product",
                            unit_price=Decimal("1250.00"),
                            quantity=1,
                            subtotal=Decimal("1250.00"),
                        )
                    ],
                )
            )
        self.session.commit()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def payload(self, order_id, result):
        return PaymentWebhookRequest(
            order_id=order_id,
            transaction_code=f"PAY-{order_id}",
            status=result,
            amount=Decimal("1250.00"),
        )

    def submit(self, order_id, result, signature=None):
        payload = self.payload(order_id, result)
        signature = signature or webhook_module._expected_signature(payload)
        return webhook_module.receive_payment_webhook(payload, signature, self.session)

    @patch.object(webhook_module, "deduct_inventory_lines")
    def test_success_confirms_order_and_deducts_stock_once(self, deduct):
        deduct.return_value = [(8, 1)]
        result = self.submit(41, "SUCCESS")

        self.assertEqual(result.data.status, "CONFIRMED")
        deduct.assert_called_once_with([(8, 1)], 41)

        repeated = self.submit(41, "SUCCESS")
        self.assertEqual(repeated.data.status, "CONFIRMED")
        deduct.assert_called_once()

    @patch.object(webhook_module, "release_inventory_lines")
    def test_failed_payment_fails_order_and_releases_stock(self, release):
        release.return_value = [(8, 1)]
        result = self.submit(42, "FAILED")

        self.assertEqual(result.data.status, "FAILED")
        release.assert_called_once_with([(8, 1)], 42)

    def test_invalid_signature_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            self.submit(41, "SUCCESS", signature="not-a-valid-signature")
        self.assertEqual(error.exception.status_code, 401)

    @patch.object(webhook_module, "deduct_inventory_lines", return_value=[])
    def test_order_stays_pending_if_stock_deduction_is_incomplete(self, deduct):
        with self.assertRaises(HTTPException) as error:
            self.submit(41, "SUCCESS")

        self.assertEqual(error.exception.status_code, 502)
        order = self.session.scalar(select(Order).where(Order.id == 41))
        self.assertEqual(order.status, "PENDING_PAYMENT")
        deduct.assert_called_once()


if __name__ == "__main__":
    unittest.main()
