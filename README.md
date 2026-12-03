# Hệ thống Quản lý Bán hàng và Đặt hàng Trực tuyến SOA

Dự án triển khai theo SRS, báo cáo và bảng task của nhóm: NGINX Gateway, 5 dịch vụ FastAPI và 5 schema MySQL độc lập theo Database-per-Service. Các nghiệp vụ hiện có gồm xác thực và quản lý người dùng, danh mục/sản phẩm, giỏ hàng/đơn hàng, kho, voucher, thống kê và thanh toán Sandbox.

## Công nghệ
Python 3.11+, FastAPI, Uvicorn, MySQL 8.0, NGINX, HTML/CSS/JavaScript.

## Chạy với MySQL cài trên Windows

Mỗi thành viên clone dự án chạy một lần để tạo `.env` và JWT key riêng:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Mở `.env` để xem `JWT_SECRET_KEY` của máy đó; sửa `DB_PASSWORD` theo MySQL của mình. Script không ghi đè `.env` đã có. Khởi động dịch vụ MySQL Server trên Windows trước. Trong MySQL Workbench, mở và chạy `database/init.sql` để tạo 5 schema cùng các bảng. Nếu nâng cấp database đã tạo từ phiên bản trước, chạy thêm `database/migrations/001_add_manager_role.sql` để bổ sung role `MANAGER`.

## Chạy các service bằng Docker Compose

Cần Docker Desktop và MySQL Server trên Windows đang chạy. Compose chỉ khởi động 5 FastAPI service cùng NGINX; các service kết nối tới máy Windows qua `host.docker.internal:3306`.

```powershell
docker compose up --build
```

Cấu hình nằm trong `.env`. Compose truyền `DB_USER` và `DB_PASSWORD` vào từng service; Auth Service cũng nhận JWT key riêng của máy, thuật toán và thời hạn token. Bên trong container, host MySQL là `host.docker.internal:3306`. Nếu chạy FastAPI trực tiếp trên Windows, `database.py` tự nạp `.env` và dùng `DB_HOST=127.0.0.1`, `DB_PORT=3306`; mỗi service chọn schema mặc định riêng.

ID chính của các bảng được MySQL tự tăng (`AUTO_INCREMENT`). Khi gọi API tạo mới, không gửi trường `id`; API trả về ID do database sinh. Các trường như `category_id`, `product_id`, `user_id` là ID của bản ghi liên quan nên vẫn cần gửi khi nghiệp vụ yêu cầu.

Mở website qua Gateway tại http://localhost:8080. Gateway cũng nhận các API `/api/v1/...`; đây không phải cổng Swagger. Mỗi service có cổng và Swagger UI riêng:

| Service | Cổng | Swagger UI |
| --- | ---: | --- |
| Auth | 8001 | http://localhost:8001/docs |
| Product | 8002 | http://localhost:8002/docs |
| Inventory | 8003 | http://localhost:8003/docs |
| Order | 8004 | http://localhost:8004/docs |
| Payment | 8005 | http://localhost:8005/docs |

Ví dụ, thử API danh mục ở Product Service tại http://localhost:8002/docs hoặc gọi qua Gateway ở `http://localhost:8080/api/v1/categories`. Kiểm tra kết nối database tại `/health/ready` trên từng service, ví dụ http://localhost:8001/health/ready. Dừng bằng Ctrl+C; chạy nền với `docker compose up --build -d`.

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

Sau khi chạy `database/init.sql`, mở `database/seed.sql` trong MySQL Workbench và thực thi. Script tạo/cập nhật ba tài khoản demo, bốn danh mục và 12 sản phẩm mẫu; tồn kho chỉ được thêm cho sản phẩm chưa có bản ghi tồn kho nên các thay đổi kho khi test được giữ lại nếu chạy seed lần nữa. Script cũng xóa hai email mẫu cũ `*.demo@example.com`.

| Vai trò | Email | Mật khẩu |
| --- | --- | --- |
| CUSTOMER | `customer@gmail.com` | `123456789` |
| MANAGER | `manager@gmail.com` | `123456789` |
| ADMIN | `admin@gmail.com` | `123456789` |

Đây là tài khoản demo local; mật khẩu được lưu dưới dạng bcrypt hash. Không dùng tài khoản/mật khẩu mẫu ngoài môi trường phát triển.

### Sản phẩm mẫu để kiểm thử

`database/seed.sql` thêm 12 sản phẩm thuộc bốn danh mục (`Điện thoại`, `Laptop`, `Âm thanh`, `Phụ kiện`) với nhiều mức giá và tồn kho, gồm một sản phẩm hết hàng để thử kiểm tra tồn kho. Trong MySQL Workbench, mở file này và bấm nút tia sét để chạy; sau đó tải lại `http://localhost:8080`. Có thể tìm theo tên/SKU, lọc danh mục/giá, mở chi tiết, thêm hàng còn tồn vào giỏ và thử thanh toán. Một số ảnh sản phẩm cần kết nối Internet; nếu ảnh không tải được, thông tin và thao tác sản phẩm vẫn dùng được.

Hệ thống có ba vai trò riêng: `CUSTOMER` sử dụng chức năng mua hàng; `MANAGER` quản lý danh mục/sản phẩm; `ADMIN` quản lý tài khoản và phân quyền. Khi nâng cấp database cũ, chạy migration `database/migrations/001_add_manager_role.sql` trước `database/seed.sql` để thêm và tạo tài khoản Manager mẫu.

## Xác thực JWT và phân quyền (Task 06)

Cả 5 service có `app.dependencies.auth.get_current_user`, `require_manager` và `require_admin`. Customer dùng API dành cho người mua; Manager quản lý danh mục/sản phẩm; Admin quản lý tài khoản và vai trò. Các vai trò không tự kế thừa quyền của nhau.

```python
from fastapi import Depends
from app.dependencies.auth import CurrentUser, get_current_user, require_admin, require_manager

@router.get("/private")
def private_route(user: CurrentUser = Depends(get_current_user)):
    return {"user_id": user.user_id, "role": user.role}

@router.post("/admin-only")
def admin_route(user: CurrentUser = Depends(require_admin)):
    return {"message": "admin access granted"}

@router.post("/manager-only")
def manager_route(user: CurrentUser = Depends(require_manager)):
    return {"message": "manager access granted"}
```

Thiếu token, token sai chữ ký/hết hạn hoặc claim không hợp lệ trả `401`; token hợp lệ nhưng không có đúng role mà endpoint yêu cầu trả `403`. Mỗi máy tạo secret riêng trong `.env`; các service cùng một máy đọc chung key để xác minh token.

Để thử trong Auth Service, dùng `GET /api/v1/auth/me`, `/api/v1/auth/manager-check` hoặc `/api/v1/auth/admin-check` để kiểm tra role tương ứng.

## Hồ sơ người dùng và khóa tài khoản (Task 07)

Các API dưới đây đi qua Gateway `http://localhost:8080` và cần gửi `Authorization: Bearer <access_token>`:

- `GET /api/v1/users/profile`: xem hồ sơ của tài khoản trong token.
- `PUT /api/v1/users/profile`: cập nhật `phone` (10 chữ số bắt đầu bằng `0`) và/hoặc `address`. Ví dụ body: `{"phone":"0912345678","address":"12 Nguyen Trai, Quan 1"}`. Gửi `null` cho `address` để xóa địa chỉ.
- `GET /api/v1/users`: chỉ Admin được xem danh sách người dùng; hỗ trợ `skip` và `limit` (tối đa 100 bản ghi), không trả password/hash.
- `PATCH /api/v1/users/{user_id}/status`: chỉ Admin được dùng; body `{"is_active":false}` để khóa hoặc `{"is_active":true}` để mở khóa. Admin không thể tự khóa tài khoản của mình.
- `PATCH /api/v1/users/{user_id}/role`: chỉ Admin được dùng; body `{"role":"MANAGER"}` để phân vai trò Manager hoặc `CUSTOMER` / `ADMIN`. Admin không thể tự đổi vai trò của mình.

Khóa tài khoản ngăn đăng nhập mới; JWT đã cấp vẫn có hiệu lực cho đến khi hết hạn. Cài dependencies kiểm thử bằng `pip install -r tests/requirements.txt`, sau đó chạy `python -m unittest discover -s tests -v`.

## Quản lý danh mục sản phẩm (Task 08)

Product Service cung cấp các API qua Gateway `http://localhost:8080`:

- `GET /api/v1/categories` và `GET /api/v1/categories/{category_id}` để xem danh mục.
- `POST /api/v1/categories` để tạo; body gồm `name`, `slug`, có thể thêm `description`.
- `PUT /api/v1/categories/{category_id}` để cập nhật `name`, `slug`, `description`, `is_active`.
- `DELETE /api/v1/categories/{category_id}` để xóa danh mục.

Các thao tác tạo/sửa/xóa cần Bearer token của Manager. Admin quản lý tài khoản/role và không có quyền nghiệp vụ Manager. Slug được chuẩn hóa chữ thường và chỉ nhận chữ không dấu, số, dấu gạch ngang; slug trùng trả `409`. Không xóa danh mục có sản phẩm `ACTIVE` (trả `400`); nếu vẫn còn sản phẩm `INACTIVE` tham chiếu thì cũng cần chuyển hoặc xóa sản phẩm trước do khóa ngoại. Chạy toàn bộ test bằng `python -m unittest discover -s tests -v`.

## Quản lý sản phẩm (Task 09)

Product Service cung cấp `GET /api/v1/products`, `GET /api/v1/products/{id}`, `POST /api/v1/products`, `PUT /api/v1/products/{id}` và `DELETE /api/v1/products/{id}`. Hai API GET công khai sản phẩm đang hoạt động; các thao tác tạo/sửa/ngừng kinh doanh yêu cầu Bearer token Manager. Manager có thể yêu cầu xem cả sản phẩm ngừng kinh doanh. Tạo sản phẩm cần một `category_id` đang hoạt động. Body mẫu:

```json
{
  "category_id": 1,
  "sku": "SKU-001",
  "name": "Nuoc suoi",
  "description": "Nuoc tinh khiet",
  "price": 12000.50,
  "image_url": "https://example.com/water.png",
  "status": "ACTIVE"
}
```

Dữ liệu gồm `category_id`, `sku`, `name`, `description`, `price` (`DECIMAL(15,2)`), `image_url`, `status` (`ACTIVE` / `INACTIVE`). SKU được chuẩn hóa chữ hoa và phải duy nhất; danh mục phải tồn tại và đang hoạt động. `DELETE /api/v1/products/{id}` ngừng kinh doanh bằng cách chuyển sản phẩm sang `INACTIVE` để giữ tham chiếu lịch sử và tồn kho.

Khi tạo sản phẩm, Product Service gọi `POST /api/v1/inventories/internal/initialize` trong Inventory Service, truyền tiếp Bearer token Manager. Inventory tạo bản ghi khả dụng `0`, đang giữ `0`; thao tác khởi tạo lặp lại không ghi đè lượng kho hiện có. Nếu Inventory Service không phản hồi thành công, Product Service trả `502` và bù trừ bằng cách xóa sản phẩm vừa tạo.

## Tìm kiếm, lọc và phân trang sản phẩm (Task 10)

`GET /api/v1/products` hỗ trợ `keyword` (tìm trong tên hoặc SKU), `category_id`, `min_price`, `max_price`, `sort_by` (`created_at`, `name`, `price`, `sku`), `sort_order` (`asc` / `desc`), `page` và `page_size` (1–100). Ví dụ:

```text
http://localhost:8080/api/v1/products?keyword=water&category_id=1&min_price=5000&max_price=20000&sort_by=price&sort_order=asc&page=1&page_size=10
```

Response chuẩn nằm trong `data`: `items`, `total`, `page`, `page_size`, `total_pages`. Mặc định chỉ trả sản phẩm `ACTIVE`; Manager có thể thêm `include_inactive=true` để xem cả sản phẩm đã ngừng kinh doanh.

## Tra cứu giá và trạng thái nhiều sản phẩm (Task 11)

Order Service dùng `POST /api/v1/products/batch` để lấy dữ liệu mới nhất từ Product Service trước khi xử lý đơn hàng. Endpoint yêu cầu Bearer token. Gửi tối đa 100 ID dương tính; ID trùng lặp được loại bỏ. Sản phẩm được trả theo thứ tự ID yêu cầu, gồm cả sản phẩm `INACTIVE` để Order Service có thể từ chối sản phẩm ngừng kinh doanh. ID không tồn tại được liệt kê trong `missing_ids`.

```http
POST http://localhost:8080/api/v1/products/batch
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{"product_ids": [1, 2, 999]}
```

Response có `data.products` (các trường `id`, `category_id`, `sku`, `name`, `price`, `status`) và `data.missing_ids`. Mảng rỗng, ID không dương hoặc hơn 100 ID sẽ bị từ chối với lỗi validation `422`.

Gateway phục vụ frontend ở `/`, định tuyến `/api/v1/auth` và `/users` tới Auth, `/categories` và `/products` tới Product, `/inventories` tới Inventory, `/carts`, `/orders`, `/vouchers` tới Order, và `/payments` tới Payment. Các API có rate limit 10 request/giây mỗi IP (burst 20); CORS cho các origin localhost để hỗ trợ phát triển giao diện.

## Thư mục
- `services/{auth,product,inventory,order,payment}`: ứng dụng FastAPI độc lập, mỗi service có cấu hình kết nối SQLAlchemy riêng trong `app/database.py`.
- `gateway/nginx.conf`: định tuyến API và phục vụ web tĩnh.
- `database/init.sql`: chạy trong MySQL Workbench để tạo 5 schema và bảng nghiệp vụ nền.
- `docs/architecture.md`: sơ đồ SOA, quyền sở hữu dữ liệu và luồng đặt hàng.
- `frontend/`: trang chủ khởi tạo.

## Trạng thái dự án
- Các service FastAPI tách theo Auth, Product, Inventory, Order và Payment; NGINX làm API Gateway và phục vụ giao diện web.
- `GET /health` kiểm tra service; `GET /health/ready` kiểm tra cả kết nối MySQL. Auth/JWT/RBAC, danh mục và sản phẩm (bao gồm tìm kiếm, phân trang và tra cứu hàng loạt), cùng một số luồng kho/đơn hàng/thanh toán được triển khai theo từng task.
- Compose lấy cấu hình kết nối MySQL từ `.env`. Hiện `root` được dùng cho phát triển local; khi chia sẻ hoặc triển khai nên dùng tài khoản DB riêng với quyền giới hạn.

## Mô phỏng thanh toán Sandbox (Task 23)

Khi tạo đơn bằng `VNPAY_SANDBOX` hoặc `MOMO_SANDBOX`, API trả `payment_url` trỏ đến trang `http://localhost:8080/payment-sandbox.html`. Trang hiển thị giao dịch và cho phép chọn kết quả thành công/thất bại; đây là mô phỏng, không phát sinh thanh toán thật.

Payment Service lưu trạng thái `SUCCESS` hoặc `FAILED`, sau đó gửi webhook có chữ ký HMAC đến Order Service. Thành công sẽ xác nhận đơn và trừ lượng đã giữ trong kho; thất bại chuyển đơn sang `FAILED` và hoàn lượng đã giữ. Nếu Order Service tạm thời lỗi, có thể bấm gửi lại cùng kết quả trên trang Sandbox để thử webhook lại. Các thao tác trừ/hoàn kho được xử lý lặp an toàn theo mã đơn.

Payment Service chỉ tạo giao dịch cho đơn đang chờ thanh toán của đúng khách hàng và kiểm tra số tiền khớp với tổng đơn. Các API thay đổi tồn kho (`reserve`, `deduct`, `release`) chỉ nhận lời gọi service nội bộ từ Order Service; API nhập tồn kho vẫn dành cho Admin.

Khách hàng xem được giao dịch thuộc đơn của mình; Admin xem được giao dịch của mọi đơn bằng `GET /api/v1/payments/lookup?order_id=41` hoặc `GET /api/v1/payments/lookup?transaction_code=PAY-...`. Gửi Bearer token và chỉ truyền đúng một tham số tra cứu. Payment Service xác minh quyền xem đơn qua Order Service trước khi trả chi tiết giao dịch.
