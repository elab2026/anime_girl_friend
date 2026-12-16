# Backend đặt món

FastAPI chạy trong một container. Docker và backend chạy trực tiếp trên máy dùng hai file SQLite riêng. Hiện có endpoint kiểm tra kết nối DB, Swagger và cấu hình Alembic.

## Chạy bằng Docker

Khởi động Docker Desktop hoặc Docker Engine có Compose. Từ thư mục gốc repo, chạy cùng lệnh này khi khởi tạo hoặc sau khi sửa code.

```sh
docker compose up --build --wait
```

- [GET /health](http://127.0.0.1:8000/health) trả `200 {"status":"ok"}` khi đọc được SQLite. Nếu DB gặp lỗi, API trả `503` với mã `DB_UNAVAILABLE`.
- [Swagger UI](http://127.0.0.1:8000/docs) và [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) dùng để kiểm tra API.
- Xem log bằng `docker compose logs -f backend`. Dừng bằng `docker compose down` để giữ dữ liệu. Thêm `-v` sẽ xóa cả volume chứa DB.

Container chạy `alembic upgrade head` trước khi khởi động Uvicorn. Nếu migration lỗi, xem log để biết nguyên nhân.

## Cấu hình

Mặc định chạy được ngay, không cần tạo `.env`.

| Biến | Nơi cấu hình | Mặc định |
| --- | --- | --- |
| `BACKEND_PORT` | Biến môi trường của shell hoặc `.env` tại gốc repo | `8000`, chỉ mở trên `127.0.0.1` |
| `DATABASE_URL` | Sao chép `backend/.env.example` thành `backend/.env` nếu cần đổi | `sqlite:///./data/cafe.db` |

| Cách chạy | Nơi lưu SQLite mặc định |
| --- | --- |
| Docker Compose | `/app/data/cafe.db` trong named volume `backend_data` của dự án |
| uv trên máy | `backend/data/cafe.db` trong thư mục dự án |

Đường dẫn SQLite tương đối trong `DATABASE_URL` luôn tính từ thư mục `backend/` (trong Docker là `/app`), không phụ thuộc thư mục đang đứng khi chạy lệnh. `backend/.env` cũng luôn được đọc từ `backend/`. Giữ DB và các file WAL trong cùng thư mục `data/` của từng môi trường. Khi chuyển từ bản dùng bind mount, file cũ vẫn nằm trên máy. Docker khởi tạo DB riêng khi volume còn trống và không tự nhập dữ liệu cũ.

## Phát triển với uv

Trong thư mục `backend/`, dùng uv với Python 3.12. Test dùng file SQLite tạm riêng.

```sh
uv sync --locked
uv run pytest -q
```

Để chạy trực tiếp trên máy, chạy từ `backend/`. Nếu Docker đang dùng cổng 8000, thêm `--port 8001` vào lệnh Uvicorn.

```sh
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Khi thêm model SQLAlchemy, khai báo trên `app.db.base.Base` và import model vào môi trường Alembic ở `app/db/migrations/env.py`. Tạo revision bằng `uv run alembic revision --autogenerate -m "mô tả thay đổi"`, kiểm tra nội dung rồi chạy `uv run alembic upgrade head`.
