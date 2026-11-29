import unittest
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "auth"))
for module_name in list(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]

from app.database import Base
from app.dependencies.auth import CurrentUser
from app.models.user import User
from app.main import app
from app.routers.users import get_profile, list_users, update_profile, update_user_role, update_user_status
from app.schemas.user import UserProfileUpdate, UserRoleUpdate, UserStatusUpdate


class UserApiTask07Tests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.customer = User(
            id=1,
            email="customer@example.com",
            password_hash="unused-test-hash",
            full_name="Test Customer",
            phone="0900000001",
            address="Dia chi cu",
            role="CUSTOMER",
            is_active=True,
        )
        self.admin = User(
            id=2,
            email="admin@example.com",
            password_hash="unused-test-hash",
            full_name="Test Admin",
            phone="0900000002",
            role="ADMIN",
            is_active=True,
        )
        self.session.add_all([self.customer, self.admin])
        self.session.commit()
        self.session.refresh(self.customer)
        self.session.refresh(self.admin)
        self.customer_identity = CurrentUser(
            user_id=self.customer.id, email=self.customer.email, role="CUSTOMER"
        )
        self.admin_identity = CurrentUser(
            user_id=self.admin.id, email=self.admin.email, role="ADMIN"
        )

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_customer_can_read_and_update_own_profile(self):
        before = get_profile(self.customer_identity, self.session)
        self.assertEqual(before.data.address, "Dia chi cu")

        result = update_profile(
            UserProfileUpdate(phone="0912345678", address="  12 Nguyen Trai   Quan 1 "),
            self.customer_identity,
            self.session,
        )

        self.assertEqual(result.data.phone, "0912345678")
        self.assertEqual(result.data.address, "12 Nguyen Trai Quan 1")

    def test_admin_can_list_users_without_password_hashes(self):
        result = list_users(skip=0, limit=50, current_user=self.admin_identity, db=self.session)
        self.assertEqual(len(result.data), 2)
        self.assertFalse(hasattr(result.data[0], "password_hash"))

    def test_task07_routes_are_registered(self):
        registered = {
            (route.path, method)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("/api/v1/users/profile", "GET"), registered)
        self.assertIn(("/api/v1/users/profile", "PUT"), registered)
        self.assertIn(("/api/v1/users", "GET"), registered)
        self.assertIn(("/api/v1/users/{user_id}/status", "PATCH"), registered)
        self.assertIn(("/api/v1/users/{user_id}/role", "PATCH"), registered)
        self.assertIn(("/api/v1/auth/manager-check", "GET"), registered)

    def test_profile_update_can_clear_address_but_rejects_invalid_phone(self):
        result = update_profile(
            UserProfileUpdate(address=None), self.customer_identity, self.session
        )
        self.assertIsNone(result.data.address)
        with self.assertRaises(ValidationError):
            UserProfileUpdate(phone="123")

    def test_admin_can_lock_and_unlock_account(self):
        locked = update_user_status(
            self.customer.id, UserStatusUpdate(is_active=False), self.admin_identity, self.session
        )
        self.assertFalse(locked.data.is_active)

        unlocked = update_user_status(
            self.customer.id, UserStatusUpdate(is_active=True), self.admin_identity, self.session
        )
        self.assertTrue(unlocked.data.is_active)

    def test_admin_can_assign_manager_and_cannot_change_own_role(self):
        result = update_user_role(
            self.customer.id, UserRoleUpdate(role="MANAGER"), self.admin_identity, self.session
        )
        self.assertEqual(result.data.role, "MANAGER")

        with self.assertRaises(HTTPException) as error:
            update_user_role(
                self.admin.id, UserRoleUpdate(role="MANAGER"), self.admin_identity, self.session
            )
        self.assertEqual(error.exception.status_code, 400)

    def test_admin_cannot_lock_own_account_and_missing_user_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            update_user_status(
                self.admin.id, UserStatusUpdate(is_active=False), self.admin_identity, self.session
            )
        self.assertEqual(error.exception.status_code, 400)

        with self.assertRaises(HTTPException) as error:
            update_user_status(
                999999, UserStatusUpdate(is_active=False), self.admin_identity, self.session
            )
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
