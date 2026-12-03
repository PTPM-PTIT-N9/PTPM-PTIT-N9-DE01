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

    def create_payment(self, amount="1250.00"):
        order_response = Mock(
            status_code=200,
            is_error=False,
            json=Mock(return_value={
                "success": True,
                "data": {
                    "id": 41,
                    "user_id": self.user.user_id,
                    "final_amount": "1250.00",
                    "status": "PENDING_PAYMENT",
                },
            }),
        )
        with patch.object(payment_router_module.httpx, "get", return_value=order_response):
            return self.client.post(
                "/api/v1/payments/create",
                headers={"Authorization": "Bearer customer-token"},
                json={
                    "order_id": 41,
                    "amount": amount,
                    "payment_method": "VNPAY_SANDBOX",
                },
            )

    def test_create_payment_requires_order_ownership_and_exact_total(self):
        amount_mismatch = self.create_payment(amount="1.00")
        self.assertEqual(amount_mismatch.status_code, 409)
        self.assertEqual(self.session.scalars(select(Payment)).all(), [])

        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            user_id=1,
            email="manager@example.com",
            role="MANAGER",
        )
        forbidden = self.client.post(
            "/api/v1/payments/create",
            headers={"Authorization": "Bearer manager-token"},
            json={"order_id": 41, "amount": "1250.00", "payment_method": "VNPAY_SANDBOX"},
        )
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(self.session.scalars(select(Payment)).all(), [])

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

    @patch.object(payment_router_module.httpx, "get")
    def test_customer_can_lookup_by_order_or_transaction_code(self, get):
        get.return_value = Mock(
            status_code=200,
            is_error=False,
            json=Mock(return_value={"success": True, "data": {"id": 41}}),
        )
        created = self.create_payment()
        transaction_code = created.json()["data"]["transaction_code"]
        headers = {"Authorization": "Bearer customer-token"}

        by_order = self.client.get(
            "/api/v1/payments/lookup?order_id=41",
            headers=headers,
        )
        by_transaction = self.client.get(
            f"/api/v1/payments/lookup?transaction_code={transaction_code}",
            headers=headers,
        )

        self.assertEqual(by_order.status_code, 200)
        self.assertEqual(by_order.json()["data"]["order_id"], 41)
        self.assertEqual(by_order.json()["data"]["status"], "PENDING")
        self.assertEqual(by_transaction.status_code, 200)
        self.assertEqual(by_transaction.json()["data"]["transaction_code"], transaction_code)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer customer-token"})

    def test_lookup_requires_one_key_and_customer_or_admin_role(self):
        headers = {"Authorization": "Bearer customer-token"}
        neither_key = self.client.get("/api/v1/payments/lookup", headers=headers)
        both_keys = self.client.get(
            "/api/v1/payments/lookup?order_id=41&transaction_code=PAY-TEST",
            headers=headers,
        )
        self.assertEqual(neither_key.status_code, 422)
        self.assertEqual(both_keys.status_code, 422)

        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            user_id=4,
            email="manager@example.com",
            role="MANAGER",
        )
        forbidden = self.client.get("/api/v1/payments/lookup?order_id=41", headers=headers)
        self.assertEqual(forbidden.status_code, 403)

    @patch.object(payment_router_module.httpx, "get")
    def test_customer_cannot_lookup_an_order_they_do_not_own(self, get):
        self.assertEqual(self.create_payment().status_code, 201)
        get.return_value = Mock(
            status_code=404,
            is_error=True,
            json=Mock(return_value={"detail": "Not found"}),
        )

        response = self.client.get(
            "/api/v1/payments/lookup?order_id=41",
            headers={"Authorization": "Bearer customer-token"},
        )

        self.assertEqual(response.status_code, 404)

    @patch.object(payment_router_module.httpx, "get")
    def test_admin_can_lookup_payment_by_transaction_code(self, get):
        created = self.create_payment()
        transaction_code = created.json()["data"]["transaction_code"]
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            user_id=1,
            email="admin@example.com",
            role="ADMIN",
        )
        get.return_value = Mock(
            status_code=200,
            is_error=False,
            json=Mock(return_value={"success": True, "data": {"id": 41}}),
        )

        response = self.client.get(
            f"/api/v1/payments/lookup?transaction_code={transaction_code}",
            headers={"Authorization": "Bearer admin-token"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["order_id"], 41)


if __name__ == "__main__":
    unittest.main()
