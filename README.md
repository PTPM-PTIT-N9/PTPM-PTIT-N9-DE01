# Hệ thống Quản lý Bán hàng và Đặt hàng Trực tuyến SOA

Bộ khung khởi tạo theo SRS, báo cáo và bảng task của nhóm: NGINX Gateway, 5 dịch vụ FastAPI và 5 schema MySQL độc lập theo Database-per-Service. Auth Service đã có API đăng ký và đăng nhập; các nghiệp vụ khác sẽ được bổ sung theo danh sách task.

## Công nghệ
Python 3.11+, FastAPI, Uvicorn, MySQL 8.0, NGINX, HTML/CSS/JavaScript.

## Chạy với MySQL cài trên Windows

Mỗi thành viên clone dự án chạy một lần để tạo `.env` và JWT key riêng:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Mở `.env` để xem `JWT_SECRET_KEY` của máy đó; sửa `DB_PASSWORD` theo MySQL của mình. Script không ghi đè `.env` đã có. Khởi động dịch vụ MySQL Server trên Windows trước. Trong MySQL Workbench, mở và chạy `database/init.sql` để tạo 5 schema cùng các bảng.

## Chạy các service bằng Docker Compose

Cần Docker Desktop và MySQL Server trên Windows đang chạy. Compose chỉ khởi động 5 FastAPI service cùng NGINX; các service kết nối tới máy Windows qua `host.docker.internal:3306`.

```powershell
docker compose up --build
```

Cấu hình nằm trong `.env`. Compose truyền `DB_USER` và `DB_PASSWORD` vào từng service; Auth Service cũng nhận JWT key riêng của máy, thuật toán và thời hạn token. Bên trong container, host MySQL là `host.docker.internal:3306`. Nếu chạy FastAPI trực tiếp trên Windows, `database.py` tự nạp `.env` và dùng `DB_HOST=127.0.0.1`, `DB_PORT=3306`; mỗi service chọn schema mặc định riêng.

Mở http://localhost:8080. OpenAPI: http://localhost:8001/docs đến http://localhost:8005/docs. Kiểm tra kết nối database tại `/health/ready` trên từng cổng, ví dụ http://localhost:8001/health/ready. Dừng bằng Ctrl+C; chạy nền với `docker compose up --build -d`.

## Đăng ký và đăng nhập (Tasks 04–05)

`POST http://localhost:8080/api/v1/auth/register` nhận JSON:

```json
{
  "email": "khach@example.com",
  "password": "MatKhau123!",
  "full_name": "Nguyen Van A",
  "phone": "0912345678"
}
```

Email được chuẩn hóa chữ thường; email trùng trả `409`; số điện thoại Việt Nam phải có đúng 10 chữ số và bắt đầu bằng `0`; mật khẩu phải dài ít nhất 8 ký tự và được băm bằng bcrypt. API trả thông tin hồ sơ, không trả password/hash.

Đăng nhập tại `POST http://localhost:8080/api/v1/auth/login` với JSON `{"email":"khach@example.com","password":"MatKhau123!"}`. Thông tin hợp lệ trả JWT Bearer có claim `user_id`, `email`, `role`, `iat`, `exp`; sai thông tin trả `401`, tài khoản bị khóa trả `403`. Secret ký JWT và thời hạn 60 phút được cấu hình qua `.env` (`JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`).

Gateway phục vụ frontend ở `/`, định tuyến `/api/v1/auth` và `/users` tới Auth, `/categories` và `/products` tới Product, `/inventories` tới Inventory, `/carts`, `/orders`, `/vouchers` tới Order, và `/payments` tới Payment. Các API có rate limit 10 request/giây mỗi IP (burst 20); CORS cho các origin localhost để hỗ trợ phát triển giao diện.

## Thư mục
- `services/{auth,product,inventory,order,payment}`: ứng dụng FastAPI độc lập, mỗi service có cấu hình kết nối SQLAlchemy riêng trong `app/database.py`.
- `gateway/nginx.conf`: định tuyến API và phục vụ web tĩnh.
- `database/init.sql`: chạy trong MySQL Workbench để tạo 5 schema và bảng nghiệp vụ nền.
- `docs/architecture.md`: sơ đồ SOA, quyền sở hữu dữ liệu và luồng đặt hàng.
- `frontend/`: trang chủ khởi tạo.

## Trạng thái khung
- Mỗi service có package `routers`, `schemas` và `models`; SQLAlchemy model khớp các bảng nền trong schema riêng. Dependency `get_db()` sẵn sàng để inject session vào router.
- `GET /health` kiểm tra service; `GET /health/ready` kiểm tra cả kết nối MySQL. Đăng ký và đăng nhập đã triển khai; quản lý sản phẩm, đặt hàng, kho và thanh toán chưa triển khai.
- Các route NGINX là tiền tố dự kiến theo tài liệu.
- Compose chuyển thông tin user/password từ `.env` vào các service. Hiện dùng `root` để tiện phát triển local; nên tạo user database riêng và giới hạn quyền trước khi triển khai dùng chung.
