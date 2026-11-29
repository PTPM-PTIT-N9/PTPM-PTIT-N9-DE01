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

### Tài khoản mẫu Auth

Sau khi chạy `database/init.sql`, mở `database/seed.sql` trong MySQL Workbench và thực thi. Có thể chạy lại để đặt lại thông tin hai tài khoản mẫu; script cũng xóa hai email mẫu cũ `*.demo@example.com`.

| Vai trò | Email | Mật khẩu |
| --- | --- | --- |
| CUSTOMER | `customer@gmail.com` | `123456789` |
| ADMIN | `admin@gmail.com` | `123456789` |

Đây là tài khoản demo local; mật khẩu được lưu dưới dạng bcrypt hash. Không dùng tài khoản/mật khẩu mẫu ngoài môi trường phát triển.

## Xác thực JWT và phân quyền (Task 06)

Cả 5 service có `app.dependencies.auth.get_current_user` và `require_admin`. Gắn dependency vào endpoint để bắt buộc Bearer token hoặc giới hạn Admin:

```python
from fastapi import Depends
from app.dependencies.auth import CurrentUser, get_current_user, require_admin

@router.get("/private")
def private_route(user: CurrentUser = Depends(get_current_user)):
    return {"user_id": user.user_id, "role": user.role}

@router.post("/admin-only")
def admin_route(user: CurrentUser = Depends(require_admin)):
    return {"message": "admin access granted"}
```

Thiếu token, token sai chữ ký/hết hạn hoặc claim không hợp lệ trả `401`; token hợp lệ nhưng không có role `ADMIN` trả `403`. Mỗi máy tạo secret riêng trong `.env`; các service cùng một máy đọc chung key để xác minh token.

Để thử ngay trong Auth Service, dùng `GET /api/v1/auth/me` để kiểm tra token và `GET /api/v1/auth/admin-check` để kiểm tra quyền Admin. Hai route này phục vụ kiểm chứng Task 06; khi có API nghiệp vụ thật, gắn dependency vào các route tương ứng.

## Hồ sơ người dùng và khóa tài khoản (Task 07)

Các API dưới đây đi qua Gateway `http://localhost:8080` và cần gửi `Authorization: Bearer <access_token>`:

- `GET /api/v1/users/profile`: xem hồ sơ của tài khoản trong token.
- `PUT /api/v1/users/profile`: cập nhật `phone` (10 chữ số bắt đầu bằng `0`) và/hoặc `address`. Ví dụ body: `{"phone":"0912345678","address":"12 Nguyen Trai, Quan 1"}`. Gửi `null` cho `address` để xóa địa chỉ.
- `GET /api/v1/users`: chỉ Admin được xem danh sách người dùng; hỗ trợ `skip` và `limit` (tối đa 100 bản ghi), không trả password/hash.
- `PATCH /api/v1/users/{user_id}/status`: chỉ Admin được dùng; body `{"is_active":false}` để khóa hoặc `{"is_active":true}` để mở khóa. Admin không thể tự khóa tài khoản của mình.

Khóa tài khoản ngăn đăng nhập mới; JWT đã cấp vẫn có hiệu lực cho đến khi hết hạn. Bộ kiểm thử chức năng hồ sơ và trạng thái tài khoản chạy bằng `python -m unittest discover -s tests -v` sau khi cài `services/auth/requirements.txt`.

Gateway phục vụ frontend ở `/`, định tuyến `/api/v1/auth` và `/users` tới Auth, `/categories` và `/products` tới Product, `/inventories` tới Inventory, `/carts`, `/orders`, `/vouchers` tới Order, và `/payments` tới Payment. Các API có rate limit 10 request/giây mỗi IP (burst 20); CORS cho các origin localhost để hỗ trợ phát triển giao diện.

## Thư mục
- `services/{auth,product,inventory,order,payment}`: ứng dụng FastAPI độc lập, mỗi service có cấu hình kết nối SQLAlchemy riêng trong `app/database.py`.
- `gateway/nginx.conf`: định tuyến API và phục vụ web tĩnh.
- `database/init.sql`: chạy trong MySQL Workbench để tạo 5 schema và bảng nghiệp vụ nền.
- `docs/architecture.md`: sơ đồ SOA, quyền sở hữu dữ liệu và luồng đặt hàng.
- `frontend/`: trang chủ khởi tạo.

## Trạng thái khung
- Mỗi service có package `routers`, `schemas` và `models`; SQLAlchemy model khớp các bảng nền trong schema riêng. Dependency `get_db()` sẵn sàng để inject session vào router.
- `GET /health` kiểm tra service; `GET /health/ready` kiểm tra cả kết nối MySQL. Đăng ký, đăng nhập và dependency JWT/RBAC đã triển khai; quản lý sản phẩm, đặt hàng, kho và thanh toán chưa triển khai.
- Các route NGINX là tiền tố dự kiến theo tài liệu.
- Compose chuyển thông tin user/password từ `.env` vào các service. Hiện dùng `root` để tiện phát triển local; nên tạo user database riêng và giới hạn quyền trước khi triển khai dùng chung.
