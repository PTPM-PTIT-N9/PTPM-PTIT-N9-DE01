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
from app.dependencies.auth import CurrentUser, get_current_user
from app.main import app
from app.models.product import Category, Product
from app.routers import products as product_router_module
from app.routers.products import create_product, delete_product, get_product, get_products_batch, list_products, update_product
from app.schemas.product import ProductCreate, ProductBatchRequest, ProductUpdate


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

    def search(self, **overrides):
        params = {
            "keyword": None,
            "category_id": None,
            "min_price": None,
            "max_price": None,
            "sort_by": "created_at",
            "sort_order": "desc",
            "page": 1,
            "page_size": 20,
            "include_inactive": False,
            "current_user": None,
            "db": self.session,
        }
        params.update(overrides)
        return list_products(**params)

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
        self.assertEqual(get_product(product_id, None, self.session).data.id, product_id)

        updated = update_product(
            product_id,
            ProductUpdate(**self.payload(name="Nuoc suoi 500ml", price="13000.00")),
            self.manager,
            self.session,
        )
        self.assertEqual(updated.data.name, "Nuoc suoi 500ml")
        self.assertEqual(get_product(product_id, self.manager, self.session).data.price, Decimal("13000.00"))
        listed = self.search()
        self.assertEqual(listed.data.total, 1)

        deleted = delete_product(product_id, self.manager, self.session)
        self.assertEqual(deleted.data.status, "INACTIVE")
        self.assertEqual(get_product(product_id, self.manager, self.session).data.status, "INACTIVE")
        self.assertEqual(self.search().data.total, 0)
        with self.assertRaises(HTTPException) as error:
            get_product(product_id, None, self.session)
        self.assertEqual(error.exception.status_code, 404)

    def test_keyword_price_filters_sort_and_pagination(self):
        self.session.add_all(
            [
                Product(category_id=self.category.id, sku="WATER-01", name="Water Bottle", price=Decimal("10.00"), status="ACTIVE"),
                Product(category_id=self.category.id, sku="COFFEE-02", name="Coffee Cup", price=Decimal("20.00"), status="ACTIVE"),
                Product(category_id=self.category.id, sku="TEA-03", name="Tea Mug", price=Decimal("30.00"), status="ACTIVE"),
                Product(category_id=self.category.id, sku="OLD-04", name="Old Item", price=Decimal("15.00"), status="INACTIVE"),
            ]
        )
        self.session.commit()

        by_name = list_products(
            keyword="water", category_id=self.category.id,
            min_price=Decimal("5.00"), max_price=Decimal("15.00"),
            sort_by="price", sort_order="asc", page=1, page_size=10,
            include_inactive=False, current_user=None, db=self.session,
        )
        self.assertEqual(by_name.data.total, 1)
        self.assertEqual(by_name.data.items[0].sku, "WATER-01")

        by_sku = list_products(
            keyword="coffee-02", category_id=None, min_price=None, max_price=None,
            sort_by="created_at", sort_order="desc", page=1, page_size=10,
            include_inactive=False, current_user=None, db=self.session,
        )
        self.assertEqual(by_sku.data.total, 1)
        self.assertEqual(by_sku.data.items[0].name, "Coffee Cup")

        page = list_products(
            keyword=None, category_id=self.category.id,
            min_price=Decimal("10.00"), max_price=Decimal("30.00"),
            sort_by="price", sort_order="desc", page=1, page_size=2,
            include_inactive=False, current_user=None, db=self.session,
        )
        self.assertEqual(page.data.total, 3)
        self.assertEqual(page.data.total_pages, 2)
        self.assertEqual([item.sku for item in page.data.items], ["TEA-03", "COFFEE-02"])

    def test_only_manager_can_include_inactive_products(self):
        self.session.add(
            Product(category_id=self.category.id, sku="INACTIVE-01", name="Inactive item", price=Decimal("5.00"), status="INACTIVE")
        )
        self.session.commit()

        with self.assertRaises(HTTPException) as error:
            list_products(
                keyword=None, category_id=None, min_price=None, max_price=None,
                sort_by="created_at", sort_order="desc", page=1, page_size=20,
                include_inactive=True, current_user=None, db=self.session,
            )
        self.assertEqual(error.exception.status_code, 403)

        result = list_products(
            keyword=None, category_id=None, min_price=None, max_price=None,
            sort_by="created_at", sort_order="desc", page=1, page_size=20,
            include_inactive=True, current_user=self.manager, db=self.session,
        )
        self.assertEqual(result.data.total, 1)
        self.assertEqual(result.data.items[0].status, "INACTIVE")

    def test_min_price_greater_than_max_price_returns_422(self):
        with self.assertRaises(HTTPException) as error:
            list_products(
                keyword=None, category_id=None,
                min_price=Decimal("20.00"), max_price=Decimal("10.00"),
                sort_by="created_at", sort_order="desc", page=1, page_size=20,
                include_inactive=False, current_user=None, db=self.session,
            )
        self.assertEqual(error.exception.status_code, 422)

    def test_batch_lookup_returns_current_price_status_and_missing_ids(self):
        self.session.add_all(
            [
                Product(category_id=self.category.id, sku="BATCH-1", name="Batch Active", price=Decimal("19.50"), status="ACTIVE"),
                Product(category_id=self.category.id, sku="BATCH-2", name="Batch Inactive", price=Decimal("25.00"), status="INACTIVE"),
            ]
        )
        self.session.commit()

        result = get_products_batch(
            ProductBatchRequest(product_ids=[2, 1, 999]), self.manager, self.session
        )

        self.assertEqual(result.code, "PRODUCT_BATCH_RETRIEVED")
        self.assertEqual([item.id for item in result.data.products], [2, 1])
        self.assertEqual(result.data.products[0].price, Decimal("25.00"))
        self.assertEqual(result.data.products[0].status, "INACTIVE")
        self.assertEqual(result.data.missing_ids, [999])

    def test_batch_request_validates_and_deduplicates_ids(self):
        request = ProductBatchRequest(product_ids=[4, 4, 5])
        self.assertEqual(request.product_ids, [4, 5])
        with self.assertRaises(ValidationError):
            ProductBatchRequest(product_ids=[1, 0])
        with self.assertRaises(ValidationError):
            ProductBatchRequest(product_ids=[])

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
        self.assertIn(("/api/v1/products/batch", "POST"), registered)
        self.assertIn(("/api/v1/products/{product_id}", "GET"), registered)
        self.assertIn(("/api/v1/products/{product_id}", "PUT"), registered)
        self.assertIn(("/api/v1/products/{product_id}", "DELETE"), registered)
        batch_route = next(
            route for route in app.routes
            if route.path == "/api/v1/products/batch" and "POST" in route.methods
        )
        self.assertIn(get_current_user, [dependency.call for dependency in batch_route.dependant.dependencies])


if __name__ == "__main__":
    unittest.main()
