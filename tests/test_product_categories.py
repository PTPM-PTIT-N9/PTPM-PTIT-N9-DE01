import sys
import unittest
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "product"))
for module_name in list(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]

from app.database import Base
from app.dependencies.auth import CurrentUser, require_manager
from app.main import app
from app.models.product import Category, Product
from app.routers.categories import (
    create_category,
    delete_category,
    get_category,
    list_categories,
    update_category,
)
from app.schemas.category import CategoryCreate, CategoryUpdate


class ProductCategoryTask08Tests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.admin = CurrentUser(user_id=1, email="admin@example.com", role="ADMIN")
        self.manager = CurrentUser(user_id=3, email="manager@example.com", role="MANAGER")
        self.customer = CurrentUser(user_id=2, email="customer@example.com", role="CUSTOMER")
        self.category = Category(id=1, name="Do uong", slug="do-uong", is_active=True)
        self.session.add(self.category)
        self.session.commit()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_manager_can_create_list_read_and_update_category(self):
        created = create_category(
            CategoryCreate(name="  Chăm sóc   da ", slug=" CHAM-SOC-DA ", description=" mô tả "),
            self.manager,
            self.session,
        )
        category_id = created.data.id
        self.assertEqual(created.data.name, "Chăm sóc da")
        self.assertEqual(created.data.slug, "cham-soc-da")
        self.assertEqual(created.data.description, "mô tả")
        self.assertEqual(len(list_categories(self.session).data), 2)
        self.assertEqual(get_category(category_id, self.session).data.slug, "cham-soc-da")

        updated = update_category(
            category_id,
            CategoryUpdate(name="Chăm sóc", slug="cham-soc", is_active=False),
            self.manager,
            self.session,
        )
        self.assertFalse(updated.data.is_active)
        self.assertEqual(updated.data.slug, "cham-soc")

    def test_duplicate_slug_returns_409_and_invalid_slug_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            create_category(CategoryCreate(name="Duplicate", slug="do-uong"), self.manager, self.session)
        self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(ValidationError):
            CategoryCreate(name="Bad slug", slug="Chu viet co dau")

    def test_cannot_delete_category_with_active_product(self):
        self.session.add(
            Product(
                id=1,
                category_id=self.category.id,
                sku="SKU-1",
                name="Nuoc loc",
                price=10000,
                status="ACTIVE",
            )
        )
        self.session.commit()
        with self.assertRaises(HTTPException) as error:
            delete_category(self.category.id, self.manager, self.session)
        self.assertEqual(error.exception.status_code, 400)
        self.assertIsNotNone(self.session.get(Category, self.category.id))

    def test_unused_category_can_be_deleted_and_missing_category_is_404(self):
        result = delete_category(self.category.id, self.manager, self.session)
        self.assertEqual(result.data["id"], self.category.id)
        with self.assertRaises(HTTPException) as error:
            get_category(self.category.id, self.session)
        self.assertEqual(error.exception.status_code, 404)

    def test_manager_is_required_for_category_writes(self):
        self.assertEqual(require_manager(self.manager).role, "MANAGER")
        for user in (self.customer, self.admin):
            with self.subTest(role=user.role):
                with self.assertRaises(HTTPException) as error:
                    require_manager(user)
                self.assertEqual(error.exception.status_code, 403)

    def test_category_routes_are_registered(self):
        registered = {
            (route.path, method)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("/api/v1/categories", "GET"), registered)
        self.assertIn(("/api/v1/categories", "POST"), registered)
        self.assertIn(("/api/v1/categories/{category_id}", "GET"), registered)
        self.assertIn(("/api/v1/categories/{category_id}", "PUT"), registered)
        self.assertIn(("/api/v1/categories/{category_id}", "DELETE"), registered)
        post_route = next(
            route for route in app.routes
            if route.path == "/api/v1/categories" and "POST" in route.methods
        )
        self.assertIn(require_manager, [dependency.call for dependency in post_route.dependant.dependencies])


if __name__ == "__main__":
    unittest.main()
