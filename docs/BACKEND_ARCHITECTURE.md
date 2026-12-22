# Kiến trúc backend đặt món

**Thiết kế đã duyệt** · [Hợp đồng API](API_CONTRACT.md) · [Thiết kế SQLite](DATABASE.md)

## Luồng xử lý

Khách quét mã bàn, tạo phiên rồi chọn món. Giao diện chạm và tool AI dùng chung `CartService` để cập nhật giỏ và tính tiền.

```mermaid
flowchart LR
    FE["Giao diện đặt món"] -->|HTTP| REST["FastAPI"]
    REST --> Sessions["SessionService"]
    REST --> Menu["MenuService"]
    REST --> Cart["CartService"]
    AI["Tool AI khi tích hợp"] -->|Python| Menu
    AI -->|Python| Cart
    Cart --> Sessions
    Cart --> Menu
    Sessions --> DB[("SQLite")]
    Menu --> DB
    Cart --> DB
```

API đặt món bằng tay phải khởi động và chạy được khi chưa có khóa API, mô hình hoặc thư viện xử lý âm thanh. Chỉ nạp các phụ thuộc AI khi bật tính năng tương ứng.

## Ranh giới giữa các mô-đun

| Vị trí trong `backend/app/` | Trách nhiệm |
| --- | --- |
| `main.py`, `core/` | Khởi tạo FastAPI, cấu hình từ môi trường, đăng ký router, ghi log và chuyển lỗi nghiệp vụ thành HTTP. |
| `api/v1/endpoints/` | Đọc header, path, body và gọi service. Trả đúng mã HTTP cùng schema đã công bố. |
| `schemas/` | Pydantic v2 định nghĩa dữ liệu đầu vào, đầu ra cho REST và AI. Tách trường được phép ghi khỏi các trường giá do server tính. |
| `services/session_service.py` | Cấp, khôi phục và kiểm tra phiên, bàn và thời hạn. |
| `services/menu_service.py` | Đọc menu, tìm tên hoặc alias, xác thực tùy chọn theo món và tra giá. |
| `services/cart_service.py` | Xác định chủ giỏ, thêm, gộp, sửa, xóa dòng và tính toàn bộ giỏ hàng. |
| `db/` | Quản lý kết nối SQLAlchemy, models, migrations Alembic và dữ liệu mẫu. |
| `ai/` | Chuyển yêu cầu của khách thành lệnh gọi Python. Khi nhiều dòng cùng khớp tên món, hỏi lại trước khi sửa hoặc xóa. |

## Ghi giỏ hàng

Mỗi thao tác dùng một SQLAlchemy Session và một giao dịch ngắn. `CartService` lấy quyền ghi trước khi đọc giỏ (`BEGIN IMMEDIATE`) để hai lượt thêm đồng thời không ghi đè số lượng của nhau.

1. Kiểm tra phiên, quyền sửa dòng giỏ và tùy chọn của món.
2. Cập nhật dòng cùng topping rồi tính lại giỏ từ giá trong DB.
3. Trả kết quả sau khi commit. Nếu có lỗi, rollback lần ghi đó. Nếu quá thời gian chờ khóa, trả `DB_BUSY`.

Đóng giao dịch trước khi chờ phản hồi từ dịch vụ AI. Nếu một câu gọi nhiều món gặp lỗi giữa chừng, tool đọc lại giỏ để báo chính xác món đã thêm.

<a id="docker"></a>

## Chạy bằng Docker Compose

| Thành phần | Thiết kế cho môi trường phát triển |
| --- | --- |
| Ứng dụng | Một service `backend` chạy Python 3.12, FastAPI và Uvicorn với một worker. Dùng uv và lockfile để cài đúng phiên bản. |
| Cấu hình | `compose.yaml` tại gốc repo, Dockerfile trong `infra/docker/`, mã ứng dụng trong `backend/`. |
| Dữ liệu | Named volume `backend_data` gắn vào `/app/data`. SQLAlchemy dùng `sqlite:////app/data/cafe.db` bên trong container. Không dùng bind mount vì chế độ WAL cần file bộ nhớ chia sẻ `-shm`, thứ mà bind mount của Docker Desktop trên Windows và macOS không hỗ trợ ổn định. Container chạy với UID 1000 và là chủ của `/app/data`. DB không xuất hiện trong thư mục repo; muốn xem thì chép ra bằng `docker compose cp backend:/app/data/cafe.db ./cafe-docker.db`, muốn xóa sạch thì chạy `docker compose down -v`. |
| Khởi động | Mục tiêu là `docker compose up --build` tại gốc repo. Chạy `alembic upgrade head`, sau đó seed khi bật chế độ dữ liệu mẫu, cuối cùng mới chạy server. Dừng nếu migration lỗi. |
| Kiểm tra | Sau khi khởi động backend, mở Swagger tại `http://localhost:8000/docs`. `GET /health` trả 503 `DB_UNAVAILABLE` nếu không đọc được DB và 503 `DB_NOT_MIGRATED` nếu revision trong DB khác revision mới nhất của Alembic. |

## Kiểm tra trước khi tích hợp

- **Khởi động** trên volume trống (sau `docker compose down -v`), tạo giỏ rồi tạo lại container. Phiên còn hạn phải đọc được đúng giỏ và số món mẫu không tăng.
- **Kiểm thử nghiệp vụ** bằng pytest với file SQLite tạm cho từng test. Kiểm tra hai phiên cùng bàn, hai thao tác thêm đồng thời, giá topping và rollback khi có lỗi.
- **Kiểm thử HTTP** bằng HTTPX theo [kịch bản đặt món](API_CONTRACT.md). Chạy khi tắt AI và đối chiếu JSON thực tế với ví dụ dùng cho frontend.

Đơn hàng, VietQR, WebSocket bếp và HTTPS thuộc giai đoạn tích hợp tiếp theo. Lộ trình chung ở [hướng dẫn triển khai](IMPLEMENTATION_GUIDE.md).
