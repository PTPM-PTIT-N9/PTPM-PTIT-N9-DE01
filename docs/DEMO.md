# Kịch bản demo bảo vệ (5–7 phút)

1. Giới thiệu kiến trúc: NGINX 8080 nhận request từ HTML/JS và chuyển đến 5 FastAPI service; mỗi service có database riêng.
2. Mở website, đăng nhập Customer, xem danh mục và sản phẩm mẫu. Mở Swagger từng service nếu giảng viên hỏi API.
3. Mở Postman, chạy folder Integration theo thứ tự. Chỉ ra test 403, 409, tạo đơn 201, thanh toán SUCCESS và trạng thái CONFIRMED.
4. Chỉ ra test FAILED: so sánh available_qty và reserved_qty trước/sau, đơn chuyển FAILED. Giải thích Payment gửi webhook cho Order, Order gọi Inventory để hoàn kho.
5. Mở Workbench, trình bày 5 schema và 22 sản phẩm, voucher, đơn mẫu; mở folder API checks và kết quả chạy thực tế.
6. Kết luận: JWT phân quyền, gateway định tuyến, dữ liệu tách riêng, kiểm tra tích hợp. Nếu có test đỏ, trình bày lỗi thực tế thay vì báo đã pass.
