# Backend đặt món

FastAPI chạy trong một container. SQLite lưu dữ liệu tại `backend/data/cafe.db` trên máy. Hiện có endpoint kiểm tra kết nối DB, Swagger và cấu hình Alembic. Các bảng nghiệp vụ và API đặt món sẽ được bổ sung sau.

## Chạy bằng Docker

Khởi động Docker Desktop hoặc Docker Engine có Compose. Từ thư mục gốc repo, chạy cùng lệnh này khi khởi tạo hoặc sau khi sửa code.

```sh
docker compose up --build --wait
```

- [GET /health](http://127.0.0.1:8000/health) trả `200 {"status":"ok"}` khi đọc được SQLite. Nếu DB gặp lỗi, API trả `503` với mã `DB_UNAVAILABLE`.
- [Swagger UI](http://127.0.0.1:8000/docs) và [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) dùng để kiểm tra API.
- Xem log bằng `docker compose logs -f backend`. Dừng bằng `docker compose down`. Thư mục dữ liệu trên máy vẫn được giữ lại.

Container chạy `alembic upgrade head` trước khi khởi động Uvicorn. Nếu migration lỗi, xem log để biết nguyên nhân. Trên Linux, tài khoản trong container (UID 1000) cần quyền ghi vào `backend/data/`.

## Cấu hình

Mặc định chạy được ngay, không cần tạo `.env`.

| Biến | Nơi cấu hình | Mặc định |
| --- | --- | --- |
| `BACKEND_PORT` | Biến môi trường của shell hoặc `.env` tại gốc repo | `8000`, chỉ mở trên `127.0.0.1` |
| `DATABASE_URL` | Sao chép `backend/.env.example` thành `backend/.env` nếu cần đổi | `sqlite:///./data/cafe.db` |

Compose mount `backend/data/` vào `/app/data/`. Khi đổi tên DB, giữ file trong thư mục này để dữ liệu tồn tại sau khi thay container. Tránh mở đồng thời cùng một DB bằng backend local và Docker.

## Phát triển với uv

Trong thư mục `backend/`, dùng uv với Python 3.12. Test dùng file SQLite tạm riêng.

```sh
uv sync --locked
uv run pytest -q
```

Để chạy trực tiếp trên máy, dừng container trước rồi chạy từ `backend/`.

```sh
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Khi thêm model SQLAlchemy, khai báo trên `app.db.base.Base` và import model vào môi trường Alembic ở `app/db/migrations/env.py`. Tạo revision bằng `uv run alembic revision --autogenerate -m "mô tả thay đổi"`, kiểm tra nội dung rồi chạy `uv run alembic upgrade head`.
