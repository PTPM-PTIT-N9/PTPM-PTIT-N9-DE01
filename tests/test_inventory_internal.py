import sys
import unittest
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "inventory"))
for module_name in list(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]

from app.database import Base
from app.dependencies.auth import CurrentUser, INTERNAL_INVENTORY_TOKEN, require_internal_service
from app.main import app
from app.models.inventory import Inventory, InventoryLog
from app.routers.internal import initialize_inventory
from app.routers.inventories import deduct_inventory, release_inventory
from app.schemas.inventory import (
    InventoryDeductRequest,
    InventoryInitializeRequest,
    InventoryReleaseRequest,
)


class InventoryInitializationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.manager = CurrentUser(user_id=3, email="manager@example.com", role="MANAGER")
        self.next_id = 0
        self.next_log_id = 0

        # SQLite does not auto-increment the MySQL BIGINT primary key type used by Inventory.
        # Assigning IDs here is test-fixture setup only; production MySQL generates them.
        @event.listens_for(self.session, "before_flush")
        def assign_sqlite_bigint_ids(session, flush_context, instances):
            for item in session.new:
                if isinstance(item, Inventory) and item.id is None:
                    self.next_id += 1
                    item.id = self.next_id
                elif isinstance(item, InventoryLog) and item.id is None:
                    self.next_log_id += 1
                    item.id = self.next_log_id

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_initialization_creates_zero_inventory_and_is_idempotent(self):
        result = initialize_inventory(InventoryInitializeRequest(product_id=23), self.manager, self.session)
        self.assertEqual(result.code, "INVENTORY_INITIALIZED")
        self.assertEqual(result.data.available_qty, 0)
        self.assertEqual(result.data.reserved_qty, 0)

        inventory = self.session.scalar(select(Inventory).where(Inventory.product_id == 23))
        inventory.available_qty = 7
        self.session.commit()
        repeated = initialize_inventory(InventoryInitializeRequest(product_id=23), self.manager, self.session)
        self.assertEqual(repeated.code, "INVENTORY_ALREADY_INITIALIZED")
        self.assertEqual(repeated.data.available_qty, 7)
        self.assertEqual(self.session.query(Inventory).count(), 1)

    def test_inventory_initialize_route_is_registered(self):
        registered = {
            (route.path, method)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("/api/v1/inventories/internal/initialize", "POST"), registered)

    def test_stock_mutation_routes_require_internal_service_token(self):
        protected_paths = {
            "/api/v1/inventories/reserve",
            "/api/v1/inventories/deduct",
            "/api/v1/inventories/release",
        }
        for route in app.routes:
            if route.path in protected_paths and "POST" in route.methods:
                self.assertIn(
                    require_internal_service,
                    [dependency.call for dependency in route.dependant.dependencies],
                )

    def test_internal_service_token_is_required_and_verified(self):
        with self.assertRaises(HTTPException) as missing:
            require_internal_service(None)
        self.assertEqual(missing.exception.status_code, 401)

        with self.assertRaises(HTTPException) as invalid:
            require_internal_service("customer-jwt-is-not-an-internal-token")
        self.assertEqual(invalid.exception.status_code, 401)
        self.assertIsNone(require_internal_service(INTERNAL_INVENTORY_TOKEN))

    def test_repeated_deduct_for_same_order_is_idempotent(self):
        self.session.add(Inventory(product_id=31, available_qty=0, reserved_qty=2))
        self.session.commit()

        payload = InventoryDeductRequest(product_id=31, quantity=2, order_id=501)
        first = deduct_inventory(payload, self.session)
        repeated = deduct_inventory(payload, self.session)

        current = self.session.scalar(select(Inventory).where(Inventory.product_id == 31))
        logs = self.session.scalars(
            select(InventoryLog).where(
                InventoryLog.change_type == "DEDUCT",
                InventoryLog.order_id == 501,
            )
        ).all()
        self.assertEqual(first.code, "INVENTORY_DEDUCTED")
        self.assertEqual(repeated.code, "INVENTORY_DEDUCTED")
        self.assertEqual(current.reserved_qty, 0)
        self.assertEqual(len(logs), 1)

    def test_repeated_release_for_same_order_is_idempotent(self):
        self.session.add(Inventory(product_id=32, available_qty=0, reserved_qty=3))
        self.session.commit()

        payload = InventoryReleaseRequest(product_id=32, quantity=3, order_id=502)
        first = release_inventory(payload, self.session)
        repeated = release_inventory(payload, self.session)

        current = self.session.scalar(select(Inventory).where(Inventory.product_id == 32))
        logs = self.session.scalars(
            select(InventoryLog).where(
                InventoryLog.change_type == "RELEASE",
                InventoryLog.order_id == 502,
            )
        ).all()
        self.assertEqual(first.code, "INVENTORY_RELEASED")
        self.assertEqual(repeated.code, "INVENTORY_RELEASED")
        self.assertEqual(current.available_qty, 3)
        self.assertEqual(current.reserved_qty, 0)
        self.assertEqual(len(logs), 1)


if __name__ == "__main__":
    unittest.main()
