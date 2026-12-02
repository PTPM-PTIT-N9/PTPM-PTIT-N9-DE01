# Task 30–32 — Hướng dẫn chạy và kiểm thử SOA

## 1. Cài đặt
Cần MySQL 8, Docker Desktop, Python 3 và Postman. Mở terminal tại thư mục gốc dự án.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Sửa DB_USER, DB_PASSWORD trong `.env` theo MySQL Windows. Giữ JWT_SECRET_KEY do script tạo. Khởi động MySQL. Trong Workbench, chạy `tasks_30_32/database/init.sql` trên MySQL local mới, không dùng dữ liệu thật. File này chứa DDL gốc và seed bổ sung, thay cho việc chạy hai script gốc. Nếu dùng DB cũ, cần kiểm tra trùng ID 9001–9122 và migration role MANAGER trước; không tự xóa dữ liệu. Seed không reset số lượng tồn kho khi chạy lại.

```powershell
docker compose up --build -d
docker compose ps
```

Mở http://localhost:8080 (HTML/JS được NGINX phục vụ). Không cần Live Server. Nếu lỗi DB, kiểm tra MySQL, quyền kết nối từ Docker qua host.docker.internal và `.env`.

| Service | Swagger | Database |
|---|---|---|
| Auth | http://localhost:8001/docs | auth_db |
| Product | http://localhost:8002/docs | product_db |
| Inventory | http://localhost:8003/docs | inventory_db |
| Order | http://localhost:8004/docs | order_db |
| Payment | http://localhost:8005/docs | payment_db |

Kiểm tra `/health/ready` trên từng cổng 8001–8005. Gateway gốc không chuyển tiếp health hoặc OpenAPI.

## 2. Task 30 — Postman
Import `SOA.postman_collection.json`. Chọn Run collection, chạy theo thứ tự, 1 iteration, delay 250 ms (gateway giới hạn 10 request/giây). Dùng DB demo riêng, giỏ Customer trống, sản phẩm 9101/9102 còn hàng và 9122 hết hàng. Không chạy đồng thời với người mua khác.

Tài khoản customer@gmail.com, admin@gmail.com, manager@gmail.com; mật khẩu demo: 123456789. Collection tự lưu JWT, mã đơn và mã giao dịch. Không dùng tài khoản này ngoài môi trường local.

- Thanh toán thành công: tạo đơn 201, sandbox SUCCESS, đơn CONFIRMED, tồn khả dụng giảm 1 và tồn giữ trở về ban đầu.
- Hết hàng: thêm sản phẩm 9122 vào giỏ trả 409.
- Thanh toán lỗi: sandbox FAILED, đơn FAILED, cả tồn khả dụng và tồn giữ trở về ban đầu.
- Phân quyền: Customer gọi danh sách users trả 403.
- Folder API checks: kiểm tra các API còn lại bằng đọc dữ liệu, dữ liệu thiếu hoặc ID không tồn tại. Đây là kiểm tra bao phủ endpoint, không phải kiểm thử đầy đủ mọi nghiệp vụ CRUD.

Nếu test thất bại, xem response và log `docker compose logs`; không coi kết quả kỳ vọng là kết quả thực tế. Collection tạo hai đơn thật trong DB demo mỗi lượt. Dọn giỏ bằng giao diện nếu lượt trước bị gián đoạn; không tự chạy xóa DB.

## 3. Task 31 — SQL
`database/init.sql` trong thư mục này tạo 5 database, 11 bảng, 3 tài khoản, 2 danh mục, 22 sản phẩm, tồn kho tương ứng, 2 voucher, 1 đơn hoàn thành và giao dịch mẫu. Sản phẩm 9122 có tồn kho 0 để test 409. Các tài khoản mẫu lấy từ seed gốc; khóa chính mẫu dùng dải riêng để dễ tra cứu.

## 4. Task 32 — OpenAPI và demo
Khi 5 service chạy, từ thư mục gốc thực thi:

```powershell
python tasks_30_32/export_openapi.py
```

Script lấy `/openapi.json` trực tiếp từ từng service vào `tasks_30_32/openapi/`. Xem `openapi/API_INDEX.md` để tra các đường dẫn từ source. Báo cáo Word và kịch bản demo nằm cùng thư mục này.

Dừng hệ thống: `docker compose down`.

## Trạng thái xác minh
Đã đối chiếu route, schema và dữ liệu mẫu với mã nguồn. Chưa chạy Docker/MySQL/Postman trong môi trường tạo file; các kết quả kiểm thử là kỳ vọng, cần chạy trên máy local để xác nhận.
