# Dữ liệu bàn, menu và giỏ hàng

**Thiết kế đã duyệt** · [Kiến trúc](BACKEND_ARCHITECTURE.md) · [API](API_CONTRACT.md)

Mỗi phiên có một giỏ. Hai khách quét cùng mã bàn có thể giữ hai giỏ riêng. Mỗi dòng đại diện cho một hoặc nhiều ly có cùng tùy chọn.

```mermaid
erDiagram
    tables ||--o{ sessions : hosts
    sessions ||--o{ cart_items : contains
    categories ||--o{ menu_items : groups
    menu_items ||--|{ menu_item_sizes : offers
    menu_items ||--o{ menu_aliases : matches
    menu_items ||--o{ menu_item_toppings : allows
    toppings ||--o{ menu_item_toppings : links
    menu_item_sizes ||--o{ cart_items : selects
    cart_items ||--o{ cart_item_toppings : includes
    toppings ||--o{ cart_item_toppings : adds
```

## Bảng và ràng buộc

SQLite lưu mã định danh bằng `TEXT` để giữ số 0 đầu trong mã bàn như `"05"`. Số tiền là số nguyên VND, cờ boolean nhận 0 hoặc 1, thời gian lưu theo UTC. Các cột bắt buộc trừ khi ghi rõ.

| Bảng | Khóa chính | Cột khác và quy tắc |
| --- | --- | --- |
| `tables` | `table_id` | `name`, `is_active`. Chỉ bàn hoạt động mới nhận khách. |
| `sessions` | `session_id` | `table_id` → tables, `created_at`, `expires_at`, `is_active`, `ai_calls_count` mặc định 0. |
| `categories` | `category_id` | `name`, `sort_order`. |
| `menu_items` | `item_id` | `category_id` → categories, `name`, `description`, `image_url`, `base_price`, `default_size`, `supports_hot`, `supports_iced`, `is_available`. Phải hỗ trợ ít nhất một nhiệt độ. |
| `menu_item_sizes` | `(item_id, code)` | `item_id` → menu_items, `code` thuộc S/M/L, `label`, `price_delta` có thể âm. |
| `menu_aliases` | `(item_id, alias)` | `item_id` → menu_items, `normalized_alias`. Một tên có thể khớp nhiều món. `normalized_alias` là `alias` sau khi chuẩn hóa NFC, chuyển chữ thường (kể cả `Đ`) và gộp khoảng trắng; ORM tự điền khi tạo alias. |
| `toppings` | `topping_id` | `name`, `price` ≥ 0, `is_available` mặc định 1. |
| `menu_item_toppings` | `(item_id, topping_id)` | Hai khóa ngoại đến menu_items và toppings. |
| `cart_items` | `cart_item_id` | `session_id` → sessions, `(item_id, size)` → menu_item_sizes, `quantity` nguyên ≥ 1, `temperature`, `sugar_level`, `ice_level`, `note` mặc định chuỗi rỗng, `position` nguyên ≥ 1 và không trùng trong cùng phiên. |
| `cart_item_toppings` | `(cart_item_id, topping_id)` | Hai khóa ngoại đến cart_items và toppings. Mỗi loại topping xuất hiện tối đa một lần trên một dòng. |

- **DB** kiểm tra nhiệt độ thuộc `HOT`, `ICED`, mức đường và đá thuộc `0, 30, 50, 70, 100`. Món nóng có mức đá 0. Bật `PRAGMA foreign_keys=ON` trên từng kết nối.
- **MenuService** kiểm tra size mặc định tồn tại, giá sau điều chỉnh không âm, nhiệt độ và topping được phép theo món. Giỏ dùng giá hiện tại. Xem [công thức tính tiền](API_CONTRACT.md#tinh-tien).
- **CartService** gán `position = max(position) + 1` trong phiên khi thêm dòng và luôn đọc giỏ theo `ORDER BY position`, để các dòng giữ đúng thứ tự khách thêm vào.
- **Tra tên món:** chuẩn hóa câu khách nói bằng `normalize_lookup_text` rồi so với `normalized_alias`. Không dùng `lower()` của SQLite vì nó chỉ chuyển chữ ASCII. Dấu được giữ nguyên, nên "ít" và "it" là hai từ khác nhau.
- **Chỉ mục** trên `sessions(expires_at)`, `cart_items(session_id, item_id)` và `menu_aliases(normalized_alias)` phục vụ dọn phiên, tìm dòng và tra tên món.
- **Tên ràng buộc** theo quy ước `pk_<bảng>`, `fk_<bảng>_<cột>_<bảng đích>`, `uq_<bảng>_<cột>`, `ix_...`; ràng buộc CHECK đặt tên `ck_...` trong model. Tên cố định giúp migration sau này xóa hoặc thay đúng ràng buộc.

## Vòng đời dữ liệu

- Khi tạo phiên, sinh mã ngẫu nhiên và gắn cố định với một bàn. Phiên hết hạn sau 2 giờ không hoạt động. Khôi phục phiên hoặc ghi giỏ thành công sẽ gia hạn. Phiên đã hết hạn bị từ chối ngay cả khi chưa được dọn.
- Khi xóa phiên, dùng `ON DELETE CASCADE` từ phiên xuống dòng giỏ và từ dòng giỏ xuống topping đã chọn. Với món hoặc topping đang được tham chiếu, đánh dấu hết hàng bằng `is_available` để giữ lại lựa chọn của khách.
- Khi bổ sung `orders` và `order_items`, lưu tên món, tùy chọn và giá tại lúc chốt đơn. Lịch sử đơn phải tồn tại sau khi xóa phiên hoặc thay đổi menu.

## Vận hành SQLite

DB thật nằm trong named volume `backend_data` của Docker, tại `/app/data/cafe.db` trong container (xem [Kiến trúc](BACKEND_ARCHITECTURE.md#docker)). Test tự tạo file SQLite tạm cho từng ca. Nếu chạy backend trực tiếp bằng `uv`, app sẽ dùng một file riêng ở `backend/data/cafe.db`, không chung dữ liệu với Docker. Không đưa DB và các file phụ vào Git; mỗi người có DB riêng trên máy mình nên dữ liệu chung phải đến từ seed.

Dùng Alembic cho thay đổi schema, seed theo khóa ổn định để chạy lại không tạo bản ghi trùng. Trước khi nâng cấp, tạo bản sao bằng SQLite backup API và thử khôi phục trên file riêng với `PRAGMA integrity_check` và `PRAGMA foreign_key_check`.

Alembic chạy migration với `PRAGMA foreign_keys=OFF`. Chế độ batch của SQLite tạo lại bảng bằng `DROP TABLE`, và nếu khóa ngoại đang bật thì lệnh này kích hoạt `ON DELETE CASCADE`, xóa sạch `cart_items` và `cart_item_toppings`. Sau khi migrate, Alembic chạy `PRAGMA foreign_key_check` và báo lỗi nếu còn vi phạm. Ứng dụng vẫn bật khóa ngoại trên mọi kết nối.
