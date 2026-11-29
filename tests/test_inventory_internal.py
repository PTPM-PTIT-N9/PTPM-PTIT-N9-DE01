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
from app.dependencies.auth import CurrentUser
from app.main import app
from app.models.inventory import Inventory
from app.routers.internal import initialize_inventory
from app.schemas.inventory import InventoryInitializeRequest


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

        # SQLite does not auto-increment the MySQL BIGINT primary key type used by Inventory.
        # Assigning IDs here is test-fixture setup only; production MySQL generates them.
        @event.listens_for(self.session, "before_flush")
        def assign_sqlite_bigint_ids(session, flush_context, instances):
            for item in session.new:
                if isinstance(item, Inventory) and item.id is None:
                    self.next_id += 1
                    item.id = self.next_id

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


if __name__ == "__main__":
    unittest.main()
