# Kiến trúc SOA và phân quyền dữ liệu

Tài liệu này xác định ranh giới của từng service trong hệ thống bán hàng trực tuyến. Trình duyệt chỉ truy cập NGINX ở cổng `8080`; mỗi service sở hữu schema riêng và chỉ đọc/ghi schema của chính mình.

## Sơ đồ thành phần

```mermaid
flowchart LR
    Browser[Trình duyệt<br/>HTML CSS JavaScript] -->|HTTP :8080| Gateway[NGINX API Gateway<br/>static web + reverse proxy]
    Gateway -->|/api/v1/auth, /users| Auth[Identity & Auth<br/>FastAPI :8001]
    Gateway -->|/api/v1/categories, /products| Product[Product<br/>FastAPI :8002]
    Gateway -->|/api/v1/inventories| Inventory[Inventory<br/>FastAPI :8003]
    Gateway -->|/api/v1/carts, /orders, /vouchers| Order[Order<br/>FastAPI :8004]
    Gateway -->|/api/v1/payments| Payment[Payment<br/>FastAPI :8005]
    Auth --> AuthDB[(auth_db)]
    Product --> ProductDB[(product_db)]
    Inventory --> InventoryDB[(inventory_db)]
    Order --> OrderDB[(order_db)]
    Payment --> PaymentDB[(payment_db)]
    Product -. HTTPX khi tạo sản phẩm .-> Inventory
    Order -. HTTPX lấy giá .-> Product
    Order -. HTTPX giữ / hoàn / trừ kho .-> Inventory
    Order -. HTTPX tạo giao dịch .-> Payment
    Payment -. webhook HMAC kết quả .-> Order
```

## Service và quyền sở hữu dữ liệu

| Service | Cổng | Trách nhiệm | Database sở hữu |
| --- | ---: | --- | --- |
| Identity & Auth | 8001 | Tài khoản, hồ sơ, JWT và vai trò | `auth_db` |
| Product | 8002 | Danh mục, sản phẩm, SKU và giá niêm yết | `product_db` |
| Inventory | 8003 | Số lượng khả dụng/giữ chỗ và log kho | `inventory_db` |
| Order | 8004 | Giỏ hàng, voucher, đơn hàng và chi tiết snapshot | `order_db` |
| Payment | 8005 | Giao dịch và trạng thái thanh toán | `payment_db` |
| NGINX Gateway | 8080 | Phục vụ frontend, định tuyến API và giới hạn tần suất | Không có database |

## Vai trò người dùng

| Vai trò | Quyền chính |
| --- | --- |
| `CUSTOMER` | Dùng chức năng mua sắm và quản lý hồ sơ cá nhân |
| `MANAGER` | Quản lý danh mục và nghiệp vụ sản phẩm |
| `ADMIN` | Quản lý tài khoản, khóa/mở khóa và gán vai trò |

Các vai trò được phân tách rõ; `ADMIN` không tự có quyền thao tác danh mục của `MANAGER`. Admin có thể phân role `MANAGER` cho tài khoản trong Auth Service.

Mỗi database là schema riêng trong cùng một MySQL instance khi chạy local/đồ án. Ranh giới sở hữu dữ liệu vẫn theo service: không tạo foreign key hoặc truy vấn trực tiếp sang schema của service khác. ID từ service ngoài được lưu như tham chiếu logic. Order lưu snapshot tên và giá sản phẩm để lịch sử không đổi khi catalog thay đổi.

## Luồng đặt hàng dự kiến

1. Trình duyệt gửi yêu cầu đến NGINX; Gateway chuyển tiếp đến Order Service.
2. Order Service gọi Product Service để lấy trạng thái và giá hiện tại, sau đó tính voucher.
3. Order Service gọi Inventory Service để giữ hàng. Inventory cập nhật khả dụng/giữ chỗ trong transaction và ghi log.
4. Order Service lưu đơn `PENDING_PAYMENT`, các dòng hàng snapshot, rồi gọi Payment Service tạo giao dịch.
5. Payment Service nhận kết quả sandbox và callback Order Service. Khi thành công, Order điều phối chốt kho; khi thất bại/hủy, Order yêu cầu Inventory giải phóng lượng đã giữ.

Các lời gọi liên service dùng REST/JSON qua HTTPX. Không có giao dịch SQL chung giữa các database; việc khôi phục trạng thái dùng các thao tác bù trừ kiểu Saga.

## Mô phỏng thanh toán Sandbox

Payment Service trả URL `payment-sandbox.html` cho các phương thức `VNPAY_SANDBOX` và `MOMO_SANDBOX`. Giao diện cho phép chọn kết quả giả lập; Payment cập nhật giao dịch rồi gửi webhook HMAC-signed đến `POST /api/v1/orders/internal/payment-webhook`. Order xác nhận và trừ kho khi thành công, hoặc đánh dấu đơn thất bại và hoàn kho khi thất bại. Webhook và thao tác trừ/hoàn kho có thể gửi lại an toàn khi cần retry; luồng này không gọi cổng thanh toán thật.

API tra cứu `GET /api/v1/payments/lookup` nhận đúng một trong `order_id` hoặc `transaction_code`. Khách hàng và Admin xác thực bằng Bearer token; Payment Service chuyển tiếp token đến Order Service để kiểm tra quyền truy cập đơn trước khi trả thông tin giao dịch.

## Schema đã khởi tạo

DDL trong `database/init.sql` tạo năm schema và các bảng nghiệp vụ nền: `users`; `categories`, `products`; `inventories`, `inventory_logs`; `carts`, `cart_items`, `vouchers`, `orders`, `order_items`; và `payments`. Khóa ngoại chỉ xuất hiện trong cùng một schema.
