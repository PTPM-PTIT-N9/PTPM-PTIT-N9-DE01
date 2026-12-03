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

-- Demo-only catalog data for testing search, category filters, pagination,
-- product details, cart, checkout, and stock validation.
-- Re-running this section updates the demo product details and creates missing
-- inventory rows. Existing stock quantities are preserved.
USE product_db;

INSERT INTO categories (name, slug, description, is_active)
VALUES
  ('Điện thoại', 'dien-thoai', 'Điện thoại thông minh cho nhu cầu học tập và làm việc.', TRUE),
  ('Laptop', 'laptop', 'Laptop phục vụ học tập, văn phòng và giải trí.', TRUE),
  ('Âm thanh', 'am-thanh', 'Tai nghe và thiết bị âm thanh cá nhân.', TRUE),
  ('Phụ kiện', 'phu-kien', 'Phụ kiện công nghệ dùng hằng ngày.', TRUE)
ON DUPLICATE KEY UPDATE
  name = VALUES(name),
  description = VALUES(description),
  is_active = VALUES(is_active);

INSERT INTO products (category_id, sku, name, description, price, image_url, status)
SELECT c.id, s.sku, s.name, s.description, s.price, s.image_url, 'ACTIVE'
FROM (
  SELECT 'dien-thoai' AS category_slug, 'DEMO-PHONE-001' AS sku,
    'Điện thoại Nova X' AS name, 'Màn hình OLED 6.5 inch, camera kép, pin dùng cả ngày.' AS description,
    8990000.00 AS price, 'https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=900&q=85' AS image_url
  UNION ALL SELECT 'dien-thoai', 'DEMO-PHONE-002', 'Điện thoại Nova Lite', 'Thiết kế gọn nhẹ, màn hình sắc nét, phù hợp nhu cầu hằng ngày.', 5490000.00, 'https://images.unsplash.com/photo-1592899677977-9c10ca588bbd?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'dien-thoai', 'DEMO-PHONE-003', 'Điện thoại Pixel One', 'Camera độ phân giải cao, bộ nhớ rộng, hỗ trợ sạc nhanh.', 12990000.00, 'https://images.unsplash.com/photo-1598327105666-5b89351aff97?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'laptop', 'DEMO-LAPTOP-001', 'Laptop Air 14', 'Laptop 14 inch mỏng nhẹ, SSD 512 GB, phù hợp học tập và văn phòng.', 16990000.00, 'https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'laptop', 'DEMO-LAPTOP-002', 'Laptop Pro 15', 'Màn hình 15 inch, hiệu năng mạnh cho công việc đa nhiệm.', 24990000.00, 'https://images.unsplash.com/photo-1517336714731-489689fd1ca8?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'laptop', 'DEMO-LAPTOP-003', 'Laptop Study 15', 'Laptop học tập với bàn phím số, webcam HD và pin bền.', 11990000.00, 'https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'am-thanh', 'DEMO-AUDIO-001', 'Tai nghe Wave Pro', 'Tai nghe chụp tai không dây, âm thanh rõ và đệm tai êm.', 2190000.00, 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'am-thanh', 'DEMO-AUDIO-002', 'Tai nghe Buds Mini', 'Tai nghe Bluetooth nhỏ gọn, hộp sạc tiện lợi.', 990000.00, 'https://images.unsplash.com/photo-1606220945770-b5b6c2c55bf1?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'am-thanh', 'DEMO-AUDIO-003', 'Loa Bluetooth Go', 'Loa di động kết nối Bluetooth, phù hợp nghe nhạc trong phòng.', 1450000.00, 'https://images.unsplash.com/photo-1608043152269-423dbba4e7e1?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'phu-kien', 'DEMO-ACCESSORY-001', 'Đồng hồ thông minh Fit', 'Theo dõi hoạt động hằng ngày, nhịp tim và thông báo điện thoại.', 1790000.00, 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'phu-kien', 'DEMO-ACCESSORY-002', 'Sạc nhanh 30W', 'Củ sạc USB-C nhỏ gọn, hỗ trợ sạc nhanh cho thiết bị tương thích.', 390000.00, 'https://images.unsplash.com/photo-1591290619762-c5886e2d5bc9?auto=format&fit=crop&w=900&q=85'
  UNION ALL SELECT 'phu-kien', 'DEMO-ACCESSORY-003', 'Bàn phím không dây', 'Bàn phím Bluetooth gọn nhẹ, tương thích máy tính và máy tính bảng.', 850000.00, 'https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=900&q=85'
) AS s
JOIN categories AS c ON c.slug = s.category_slug
ON DUPLICATE KEY UPDATE
  category_id = VALUES(category_id),
  name = VALUES(name),
  description = VALUES(description),
  price = VALUES(price),
  image_url = VALUES(image_url),
  status = VALUES(status);

-- Insert demo stock only when a product has no inventory row yet. This keeps
-- stock changes made while testing when seed.sql is run again.
INSERT INTO inventory_db.inventories (product_id, available_qty, reserved_qty)
SELECT p.id,
  CASE p.sku
    WHEN 'DEMO-PHONE-001' THEN 18
    WHEN 'DEMO-PHONE-002' THEN 0
    WHEN 'DEMO-PHONE-003' THEN 7
    WHEN 'DEMO-LAPTOP-001' THEN 9
    WHEN 'DEMO-LAPTOP-002' THEN 4
    WHEN 'DEMO-LAPTOP-003' THEN 12
    WHEN 'DEMO-AUDIO-001' THEN 22
    WHEN 'DEMO-AUDIO-002' THEN 15
    WHEN 'DEMO-AUDIO-003' THEN 6
    WHEN 'DEMO-ACCESSORY-001' THEN 11
    WHEN 'DEMO-ACCESSORY-002' THEN 30
    WHEN 'DEMO-ACCESSORY-003' THEN 14
  END,
  0
FROM products AS p
WHERE p.sku LIKE 'DEMO-%'
ON DUPLICATE KEY UPDATE product_id = VALUES(product_id);
