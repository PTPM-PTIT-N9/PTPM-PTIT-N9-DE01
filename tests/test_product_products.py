import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "product"))
for module_name in list(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]

from app.database import Base
from app.dependencies.auth import CurrentUser
from app.main import app
from app.models.product import Category, Product
from app.routers import products as product_router_module
from app.routers.products import create_product, delete_product, get_product, list_products, update_product
from app.schemas.product import ProductCreate, ProductUpdate


class ProductApiTask09Tests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.manager = CurrentUser(user_id=3, email="manager@example.com", role="MANAGER")
        self.credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="manager-test-token")
        self.category = Category(id=1, name="Do uong", slug="do-uong", is_active=True)
        self.session.add(self.category)
        self.session.commit()
        self.next_product_id = 0

        # SQLite does not auto-increment the MySQL BIGINT primary key type used by Product.
        # Assigning IDs here is test-fixture setup only; production MySQL generates them.
        from sqlalchemy import event

        @event.listens_for(self.session, "before_flush")
        def assign_sqlite_bigint_ids(session, flush_context, instances):
            for item in session.new:
                if isinstance(item, Product) and item.id is None:
                    self.next_product_id += 1
                    item.id = self.next_product_id

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def payload(self, **overrides):
        data = {
            "category_id": self.category.id,
            "sku": "SKU-001",
            "name": "Nuoc suoi",
            "description": "Nuoc tinh khiet",
            "price": "12000.50",
            "image_url": "https://example.com/water.png",
            "status": "ACTIVE",
        }
        data.update(overrides)
        return data

    @patch.object(product_router_module.httpx, "post")
    def test_create_initializes_inventory_over_httpx(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        post.return_value = response

        result = create_product(
            ProductCreate(**self.payload()), self.credentials, self.manager, self.session
        )

        self.assertEqual(result.code, "PRODUCT_CREATED")
        self.assertEqual(result.data.sku, "SKU-001")
        self.assertEqual(result.data.price, Decimal("12000.50"))
        post.assert_called_once_with(
            f"{product_router_module.INVENTORY_SERVICE_URL}/api/v1/inventories/internal/initialize",
            json={"product_id": result.data.id},
            headers={"Authorization": "Bearer manager-test-token"},
            timeout=5.0,
        )
        self.assertIsNotNone(self.session.get(Product, result.data.id))

    @patch.object(product_router_module.httpx, "post")
    def test_inventory_failure_compensates_product_creation(self, post):
        post.side_effect = httpx.ConnectError("inventory unavailable")

        with self.assertRaises(HTTPException) as error:
            create_product(ProductCreate(**self.payload()), self.credentials, self.manager, self.session)

        self.assertEqual(error.exception.status_code, 502)
        self.assertIsNone(self.session.scalar(select(Product)))

    @patch.object(product_router_module.httpx, "post")
    def test_duplicate_sku_returns_409_without_second_inventory_call(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        post.return_value = response
        create_product(ProductCreate(**self.payload()), self.credentials, self.manager, self.session)

        with self.assertRaises(HTTPException) as error:
            create_product(ProductCreate(**self.payload()), self.credentials, self.manager, self.session)

        self.assertEqual(error.exception.status_code, 409)
        post.assert_called_once()

    @patch.object(product_router_module.httpx, "post")
    def test_update_list_read_and_soft_delete_product(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        post.return_value = response
        created = create_product(ProductCreate(**self.payload()), self.credentials, self.manager, self.session)
        product_id = created.data.id

        updated = update_product(
            product_id,
            ProductUpdate(**self.payload(name="Nuoc suoi 500ml", price="13000.00")),
            self.manager,
            self.session,
        )
        self.assertEqual(updated.data.name, "Nuoc suoi 500ml")
        self.assertEqual(get_product(product_id, self.manager, self.session).data.price, Decimal("13000.00"))
        self.assertEqual(len(list_products(self.manager, self.session).data), 1)

        deleted = delete_product(product_id, self.manager, self.session)
        self.assertEqual(deleted.data.status, "INACTIVE")
        self.assertEqual(get_product(product_id, self.manager, self.session).data.status, "INACTIVE")

    def test_product_validation_rejects_invalid_price_and_sku(self):
        with self.assertRaises(ValidationError):
            ProductCreate(**self.payload(price="-1"))
        with self.assertRaises(ValidationError):
            ProductCreate(**self.payload(sku="SKU có dấu"))

    def test_product_routes_are_registered(self):
        registered = {
            (route.path, method)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("/api/v1/products", "GET"), registered)
        self.assertIn(("/api/v1/products", "POST"), registered)
        self.assertIn(("/api/v1/products/{product_id}", "GET"), registered)
        self.assertIn(("/api/v1/products/{product_id}", "PUT"), registered)
        self.assertIn(("/api/v1/products/{product_id}", "DELETE"), registered)


if __name__ == "__main__":
    unittest.main()
