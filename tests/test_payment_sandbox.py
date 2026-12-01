import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "payment"))
for module_name in list(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]

from app.database import Base, get_db
from app.dependencies.auth import CurrentUser, get_current_user
from app.main import app
from app.models.payment import Payment
from app.routers import payments as payment_router_module


class PaymentSandboxTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.next_payment_id = 0

        @event.listens_for(self.session, "before_flush")
        def assign_sqlite_bigint_ids(session, flush_context, instances):
            for item in session.new:
                if isinstance(item, Payment) and item.id is None:
                    self.next_payment_id += 1
                    item.id = self.next_payment_id

        self.user = CurrentUser(user_id=12, email="customer@example.com", role="CUSTOMER")
        app.dependency_overrides[get_db] = lambda: self.session
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        self.session.close()
        self.engine.dispose()

    def create_payment(self):
        return self.client.post(
            "/api/v1/payments/create",
            json={
                "order_id": 41,
                "amount": "1250.00",
                "payment_method": "VNPAY_SANDBOX",
            },
        )

    @patch.object(payment_router_module.httpx, "post")
    def test_sandbox_url_and_success_webhook_retry(self, post):
        created = self.create_payment()
        self.assertEqual(created.status_code, 201)
        data = created.json()["data"]
        transaction_code = data["transaction_code"]
        self.assertTrue(data["payment_url"].startswith("http://localhost:8080/payment-sandbox.html?"))

        details = self.client.get(f"/api/v1/payments/sandbox/{transaction_code}")
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json()["data"]["status"], "PENDING")

        post.side_effect = [httpx.ConnectError("Order Service is temporarily unavailable"), Mock(
            is_error=False,
            json=Mock(return_value={"success": True}),
        )]
        result_url = f"/api/v1/payments/sandbox/{transaction_code}/result"
        failed_delivery = self.client.post(result_url, json={"status": "SUCCESS"})
        self.assertEqual(failed_delivery.status_code, 502)
        self.assertEqual(
            self.session.scalar(select(Payment).where(Payment.transaction_code == transaction_code)).status,
            "SUCCESS",
        )

        retried_delivery = self.client.post(result_url, json={"status": "SUCCESS"})
        self.assertEqual(retried_delivery.status_code, 200)
        self.assertEqual(post.call_count, 2)

        conflicting_result = self.client.post(result_url, json={"status": "FAILED"})
        self.assertEqual(conflicting_result.status_code, 409)

    @patch.object(payment_router_module.httpx, "post")
    def test_failed_result_updates_payment_and_notifies_order_service(self, post):
        post.return_value = Mock(is_error=False, json=Mock(return_value={"success": True}))
        created = self.create_payment()
        transaction_code = created.json()["data"]["transaction_code"]

        result = self.client.post(
            f"/api/v1/payments/sandbox/{transaction_code}/result",
            json={"status": "FAILED"},
        )

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["data"]["status"], "FAILED")
        self.assertEqual(post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
