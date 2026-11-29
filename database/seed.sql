-- Demo-only Auth accounts. Run after database/init.sql.
-- Login password for all three demo accounts: 123456789
-- Never use these credentials outside local development.

USE auth_db;

-- Remove the previous sample accounts when upgrading an existing local database.
DELETE FROM users
WHERE email IN ('customer.demo@example.com', 'admin.demo@example.com');

INSERT INTO users (email, password_hash, full_name, phone, role, is_active)
VALUES
  (
    'customer@gmail.com',
    '$2a$10$O1SrEy3KsgN0NQdQjaSU6OxjxDo0jf.j/e2goSwSEu4esz9i58dRm',
    'Customer Demo',
    '0900000001',
    'CUSTOMER',
    TRUE
  ),
  (
    'admin@gmail.com',
    '$2a$10$O1SrEy3KsgN0NQdQjaSU6OxjxDo0jf.j/e2goSwSEu4esz9i58dRm',
    'Admin Demo',
    '0900000002',
    'ADMIN',
    TRUE
  ),
  (
    'manager@gmail.com',
    '$2a$10$O1SrEy3KsgN0NQdQjaSU6OxjxDo0jf.j/e2goSwSEu4esz9i58dRm',
    'Manager Demo',
    '0900000003',
    'MANAGER',
    TRUE
  )
ON DUPLICATE KEY UPDATE
  password_hash = VALUES(password_hash),
  full_name = VALUES(full_name),
  phone = VALUES(phone),
  role = VALUES(role),
  is_active = VALUES(is_active);
