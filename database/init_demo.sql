-- SOA Store - MySQL 8.0
-- One database per service. Foreign keys stay inside their owning database.

CREATE DATABASE IF NOT EXISTS auth_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS product_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS inventory_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS `order_db`
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS payment_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Identity & Auth Service (port 8001)
USE auth_db;
CREATE TABLE IF NOT EXISTS users (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  email VARCHAR(150) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  phone VARCHAR(20) NULL,
  address TEXT NULL,
  role ENUM('CUSTOMER', 'MANAGER', 'ADMIN') NOT NULL DEFAULT 'CUSTOMER',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email),
  KEY ix_users_role_active (role, is_active)
) ENGINE=InnoDB;

-- Product Service (port 8002)
USE product_db;
CREATE TABLE IF NOT EXISTS categories (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL,
  slug VARCHAR(120) NOT NULL,
  description TEXT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  PRIMARY KEY (id),
  UNIQUE KEY uq_categories_slug (slug),
  KEY ix_categories_active_name (is_active, name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  category_id INT UNSIGNED NOT NULL,
  sku VARCHAR(50) NOT NULL,
  name VARCHAR(200) NOT NULL,
  description TEXT NULL,
  price DECIMAL(15,2) NOT NULL,
  image_url VARCHAR(500) NULL,
  status ENUM('ACTIVE', 'INACTIVE') NOT NULL DEFAULT 'ACTIVE',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_products_sku (sku),
  KEY ix_products_category_status (category_id, status),
  KEY ix_products_name (name),
  CONSTRAINT fk_products_category
    FOREIGN KEY (category_id) REFERENCES categories(id),
  CONSTRAINT ck_products_price_nonnegative CHECK (price >= 0)
) ENGINE=InnoDB;

-- Inventory Service (port 8003)
USE inventory_db;
CREATE TABLE IF NOT EXISTS inventories (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  product_id BIGINT UNSIGNED NOT NULL COMMENT 'Logical reference to product_db.products.id; no cross-service FK',
  available_qty INT UNSIGNED NOT NULL DEFAULT 0,
  reserved_qty INT UNSIGNED NOT NULL DEFAULT 0,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_inventories_product (product_id),
  CONSTRAINT ck_inventories_available_nonnegative CHECK (available_qty >= 0),
  CONSTRAINT ck_inventories_reserved_nonnegative CHECK (reserved_qty >= 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inventory_logs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  inventory_id BIGINT UNSIGNED NOT NULL,
  order_id BIGINT UNSIGNED NULL COMMENT 'Logical reference to order_db.orders.id; no cross-service FK',
  change_type ENUM('IMPORT', 'RESERVE', 'DEDUCT', 'RELEASE') NOT NULL,
  quantity INT UNSIGNED NOT NULL,
  note VARCHAR(255) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_inventory_logs_inventory_created (inventory_id, created_at),
  KEY ix_inventory_logs_order (order_id),
  CONSTRAINT fk_inventory_logs_inventory
    FOREIGN KEY (inventory_id) REFERENCES inventories(id),
  CONSTRAINT ck_inventory_logs_quantity_positive CHECK (quantity > 0)
) ENGINE=InnoDB;

-- Order Service (port 8004). `order_db` is quoted because ORDER is a SQL keyword.
USE `order_db`;
CREATE TABLE IF NOT EXISTS carts (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL COMMENT 'Logical reference to auth_db.users.id; no cross-service FK',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_carts_user (user_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cart_items (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  cart_id BIGINT UNSIGNED NOT NULL,
  product_id BIGINT UNSIGNED NOT NULL COMMENT 'Logical reference to product_db.products.id; no cross-service FK',
  quantity INT UNSIGNED NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_cart_items_cart_product (cart_id, product_id),
  KEY ix_cart_items_product (product_id),
  CONSTRAINT fk_cart_items_cart FOREIGN KEY (cart_id) REFERENCES carts(id) ON DELETE CASCADE,
  CONSTRAINT ck_cart_items_quantity_positive CHECK (quantity > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS vouchers (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  code VARCHAR(30) NOT NULL,
  discount_type ENUM('PERCENT', 'FIXED') NOT NULL,
  discount_value DECIMAL(15,2) NOT NULL,
  min_order_value DECIMAL(15,2) NOT NULL DEFAULT 0,
  usage_limit INT UNSIGNED NOT NULL,
  used_count INT UNSIGNED NOT NULL DEFAULT 0,
  expired_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_vouchers_code (code),
  KEY ix_vouchers_expired (expired_at),
  CONSTRAINT ck_vouchers_discount_positive CHECK (discount_value > 0),
  CONSTRAINT ck_vouchers_min_order_nonnegative CHECK (min_order_value >= 0),
  CONSTRAINT ck_vouchers_usage_count CHECK (used_count <= usage_limit)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  order_code VARCHAR(30) NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL COMMENT 'Logical reference to auth_db.users.id; no cross-service FK',
  voucher_id INT UNSIGNED NULL,
  shipping_address TEXT NOT NULL,
  receiver_phone VARCHAR(20) NOT NULL,
  total_amount DECIMAL(15,2) NOT NULL,
  discount_amount DECIMAL(15,2) NOT NULL DEFAULT 0,
  final_amount DECIMAL(15,2) NOT NULL,
  status ENUM('PENDING_PAYMENT', 'CONFIRMED', 'SHIPPING', 'COMPLETED', 'CANCELLED', 'FAILED')
    NOT NULL DEFAULT 'PENDING_PAYMENT',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_orders_code (order_code),
  KEY ix_orders_user_created (user_id, created_at),
  KEY ix_orders_status_created (status, created_at),
  CONSTRAINT fk_orders_voucher FOREIGN KEY (voucher_id) REFERENCES vouchers(id),
  CONSTRAINT ck_orders_amounts_nonnegative CHECK (
    total_amount >= 0 AND discount_amount >= 0 AND final_amount >= 0
  )
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_items (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  order_id BIGINT UNSIGNED NOT NULL,
  product_id BIGINT UNSIGNED NOT NULL COMMENT 'Logical reference to product_db.products.id; no cross-service FK',
  product_name VARCHAR(200) NOT NULL,
  unit_price DECIMAL(15,2) NOT NULL,
  quantity INT UNSIGNED NOT NULL,
  subtotal DECIMAL(15,2) NOT NULL,
  PRIMARY KEY (id),
  KEY ix_order_items_order (order_id),
  KEY ix_order_items_product (product_id),
  CONSTRAINT fk_order_items_order FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
  CONSTRAINT ck_order_items_values CHECK (unit_price >= 0 AND quantity > 0 AND subtotal >= 0)
) ENGINE=InnoDB;

-- Payment Service (port 8005)
USE payment_db;
CREATE TABLE IF NOT EXISTS payments (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  order_id BIGINT UNSIGNED NOT NULL COMMENT 'Logical reference to order_db.orders.id; no cross-service FK',
  transaction_code VARCHAR(64) NOT NULL,
  amount DECIMAL(15,2) NOT NULL,
  payment_method ENUM('COD', 'VNPAY_SANDBOX', 'MOMO_SANDBOX') NOT NULL,
  status ENUM('PENDING', 'SUCCESS', 'FAILED', 'REFUNDED') NOT NULL DEFAULT 'PENDING',
  paid_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_payments_order (order_id),
  UNIQUE KEY uq_payments_transaction_code (transaction_code),
  KEY ix_payments_status_created (status, created_at),
  CONSTRAINT ck_payments_amount_nonnegative CHECK (amount >= 0)
) ENGINE=InnoDB;


-- Task 31: demo data, run on a fresh local database.
USE auth_db;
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

USE product_db;
INSERT IGNORE INTO categories (id,name,slug) VALUES (9001,'Laptop','demo-laptop'),(9002,'Phụ kiện','demo-accessories');
INSERT IGNORE INTO products (id,category_id,sku,name,price) VALUES
(9101,9001,'DEMO-01','Laptop Lenovo',10000000),
(9102,9001,'DEMO-02','Laptop Asus',10500000),
(9103,9001,'DEMO-03','Laptop Acer',11000000),
(9104,9001,'DEMO-04','Laptop Dell',11500000),
(9105,9001,'DEMO-05','Laptop HP',12000000),
(9106,9001,'DEMO-06','Laptop MSI',12500000),
(9107,9001,'DEMO-07','Laptop LG',13000000),
(9108,9001,'DEMO-08','Laptop Samsung',13500000),
(9109,9001,'DEMO-09','Laptop Gigabyte',14000000),
(9110,9001,'DEMO-10','Laptop Apple',14500000),
(9111,9002,'DEMO-11','Chuột có dây',100000),
(9112,9002,'DEMO-12','Chuột không dây',150000),
(9113,9002,'DEMO-13','Bàn phím cơ',200000),
(9114,9002,'DEMO-14','Bàn phím văn phòng',250000),
(9115,9002,'DEMO-15','Tai nghe',300000),
(9116,9002,'DEMO-16','Loa mini',350000),
(9117,9002,'DEMO-17','USB 64GB',400000),
(9118,9002,'DEMO-18','SSD 512GB',450000),
(9119,9002,'DEMO-19','Webcam',500000),
(9120,9002,'DEMO-20','Hub USB',550000),
(9121,9002,'DEMO-21','Đế tản nhiệt',600000),
(9122,9002,'DEMO-22','Túi laptop',650000);
USE inventory_db;
INSERT IGNORE INTO inventories (product_id,available_qty,reserved_qty) VALUES
(9101,100,0),
(9102,100,0),
(9103,100,0),
(9104,100,0),
(9105,100,0),
(9106,100,0),
(9107,100,0),
(9108,100,0),
(9109,100,0),
(9110,100,0),
(9111,100,0),
(9112,100,0),
(9113,100,0),
(9114,100,0),
(9115,100,0),
(9116,100,0),
(9117,100,0),
(9118,100,0),
(9119,100,0),
(9120,100,0),
(9121,100,0),
(9122,0,0);
USE order_db;
INSERT IGNORE INTO vouchers (id,code,discount_type,discount_value,min_order_value,usage_limit,expired_at) VALUES
(9001,'DEMO10','PERCENT',10,100000,100,DATE_ADD(NOW(), INTERVAL 1 YEAR)),
(9002,'DEMO50K','FIXED',50000,200000,100,DATE_ADD(NOW(), INTERVAL 1 YEAR));
INSERT IGNORE INTO orders (id,order_code,user_id,shipping_address,receiver_phone,total_amount,discount_amount,final_amount,status)
SELECT 9001,'DEMO-ORDER-01',id,'TP.HCM','0900000001',100000,0,100000,'COMPLETED' FROM auth_db.users WHERE email='customer@gmail.com';
INSERT IGNORE INTO order_items (id,order_id,product_id,product_name,unit_price,quantity,subtotal)
VALUES (9001,9001,9111,'Chuột có dây',100000,1,100000);
USE payment_db;
INSERT IGNORE INTO payments (id,order_id,transaction_code,amount,payment_method,status,paid_at)
VALUES (9001,9001,'DEMO-PAY-01',100000,'COD','SUCCESS',NOW());
