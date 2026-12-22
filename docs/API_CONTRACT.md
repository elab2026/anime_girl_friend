# API đặt món tại bàn

**Thiết kế đã duyệt** · [Kiến trúc](BACKEND_ARCHITECTURE.md) · [Dữ liệu](DATABASE.md)

Frontend dùng JSON UTF-8, tên trường `snake_case`. Các ID là chuỗi. Mọi thao tác giỏ trả về **toàn bộ giỏ sau thao tác**. Frontend dùng kết quả này để cập nhật giao diện kể cả khi khách đặt món bằng giọng nói.

| Phương thức và đường dẫn | Đầu vào | Thành công |
| --- | --- | --- |
| `GET /health` | Không | 200 `{"status":"ok"}` |
| `POST /api/v1/sessions` | `table_id`, có thể kèm `session_id` | 201 tạo mới, 200 khôi phục |
| `GET /api/v1/menu` | Không | 200 danh mục và món |
| `GET /api/v1/cart` | Header phiên | 200 Cart |
| `POST /api/v1/cart/items` | Header phiên và món cần thêm | 200 Cart |
| `PATCH /api/v1/cart/items/{cart_item_id}` | Header phiên và trường cần sửa | 200 Cart |
| `DELETE /api/v1/cart/items/{cart_item_id}` | Header phiên | 200 Cart |

## Phiên theo bàn

Khi quét `/order?table=05`, gửi `{"table_id":"05"}` đến `POST /api/v1/sessions`. Để khôi phục, gửi `{"table_id":"05","session_id":"sess_abc"}`. Cả hai trả cùng cấu trúc.

```json
{
  "session_id": "sess_abc",
  "table_id": "05",
  "expires_at": "2026-12-16T10:00:00Z"
}
```

Frontend lưu phiên trong `sessionStorage` theo mã bàn và gửi `X-Session-Id: sess_abc` cho tất cả đường dẫn `/api/v1/cart`. Backend lấy bàn từ phiên. Giữ mã phiên ngoài URL và log. Nếu khôi phục thất bại, báo cho khách trước khi tạo giỏ mới. Chỉ có mã bàn thì luôn tạo phiên mới.

## Menu

`GET /api/v1/menu` trả hai mảng. Frontend ghép theo `category_id`, dùng `aliases` để tìm kiếm và chỉ hiển thị các tùy chọn mà món hỗ trợ.

```json
{
  "categories": [{"category_id": "ca-phe", "name": "Cà phê", "sort_order": 1}],
  "items": [{
    "item_id": "ca-phe-sua-da",
    "category_id": "ca-phe",
    "name": "Cà phê sữa đá",
    "description": "Cà phê phin và sữa đặc",
    "image_url": "/assets/menu/ca-phe-sua-da.webp",
    "aliases": ["nâu đá", "cf sữa đá"],
    "is_available": true,
    "supports_hot": false,
    "supports_iced": true,
    "base_price": 30000,
    "default_size": "M",
    "sizes": [
      {"code": "M", "label": "Vừa", "price_delta": 0},
      {"code": "L", "label": "Lớn", "price_delta": 5000}
    ],
    "allowed_toppings": [
      {"topping_id": "tp-thach-ca-phe", "name": "Thạch cà phê", "price": 7000}
    ]
  }]
}
```

## Giỏ hàng

Ví dụ thêm hai ly nâu đá ít ngọt qua `POST /api/v1/cart/items`.

```json
{
  "item_id": "ca-phe-sua-da",
  "quantity": 2,
  "size": "L",
  "temperature": "ICED",
  "sugar_level": 50,
  "ice_level": 100,
  "topping_ids": ["tp-thach-ca-phe"],
  "note": ""
}
```

| Trường | Quy tắc khi thêm món |
| --- | --- |
| `item_id` | Bắt buộc, phải tồn tại và đang bán. |
| `quantity` | Số nguyên dương, mặc định 1. |
| `size` | Một trong các mã S/M/L có trong `sizes`, mặc định `default_size`. |
| `temperature` | `HOT` hoặc `ICED`. Nếu chỉ có một lựa chọn thì dùng lựa chọn đó. Nếu có cả hai thì yêu cầu khách chọn. |
| `sugar_level`, `ice_level` | Nhận 0, 30, 50, 70 hoặc 100. Mặc định 100, riêng món nóng chỉ nhận 0 đá. |
| `topping_ids` | Mảng ID hợp lệ, không trùng, mặc định `[]`. |
| `note` | Chuỗi bỏ khoảng trắng đầu cuối, mặc định `""`. |

Chỉ nhận các trường ghi trong bảng. Từ chối `null`, trường lạ và mọi giá tiền client gửi lên.

**Cart trả về** cho ví dụ trên khi giỏ ban đầu trống.

```json
{
  "session_id": "sess_abc",
  "table_id": "05",
  "total_items": 2,
  "subtotal": 84000,
  "discount": 0,
  "total_amount": 84000,
  "items": [{
    "cart_item_id": "ci_001",
    "item_id": "ca-phe-sua-da",
    "name": "Cà phê sữa đá",
    "quantity": 2,
    "size": "L",
    "temperature": "ICED",
    "sugar_level": 50,
    "ice_level": 100,
    "toppings": [
      {"topping_id": "tp-thach-ca-phe", "name": "Thạch cà phê", "price": 7000}
    ],
    "unit_price": 35000,
    "line_total": 84000,
    "note": ""
  }]
}
```

### Thêm, sửa và xóa

- **Thêm** cùng món, size, nhiệt độ, đường, đá, tập topping và ghi chú thì cộng số lượng vào dòng hiện có. Thứ tự topping không ảnh hưởng. Khi mất phản hồi, đọc lại giỏ trước khi thử thêm lần nữa.
- **Sửa** bằng `PATCH /api/v1/cart/items/ci_001` với `{"quantity":1,"topping_ids":[]}` để đặt số lượng về 1 và bỏ hết topping. Kết quả còn 35.000đ. Gửi ít nhất một trường, giữ nguyên trường bỏ qua và không cho đổi `item_id`. Khi đổi sang nóng, tự đặt đá về 0 nếu bỏ qua `ice_level`. Nếu sửa thành trùng dòng khác, cộng vào dòng kia và bỏ dòng vừa sửa.
- **Xóa** bằng `DELETE /api/v1/cart/items/ci_001`. Nếu hết món trong giỏ, trả `items: []` và các trường tổng bằng 0. Luôn tìm dòng theo cả phiên và `cart_item_id`.

<a id="tinh-tien"></a>

### Tính tiền

Backend dùng số nguyên VND. `unit_price` là giá theo size, topping được tính cho từng ly.

```text
unit_price   = base_price + price_delta
line_total   = quantity × (unit_price + tổng giá topping của một ly)
total_items  = tổng quantity
subtotal     = tổng line_total
total_amount = subtotal - discount
```

Chưa áp dụng khuyến mãi nên `discount = 0`.

## Lỗi

```json
{
  "error": {
    "code": "INVALID_OPTION",
    "message": "Món nóng không hỗ trợ thêm đá.",
    "field": "ice_level"
  }
}
```

Client xử lý theo `code`. `field` là tên trường hoặc `null` nếu lỗi chung. Lỗi ghi giữ nguyên giỏ.

| HTTP | Mã lỗi | Tình huống |
| --- | --- | --- |
| 401 | `INVALID_SESSION`, `SESSION_EXPIRED` | Thiếu phiên khi đọc hoặc ghi giỏ, phiên sai, đã đóng hoặc hết hạn. |
| 403 | `SESSION_TABLE_MISMATCH`, `TABLE_INACTIVE` | Phiên thuộc bàn khác hoặc bàn đã ngừng hoạt động. |
| 404 | `TABLE_NOT_FOUND`, `ITEM_NOT_FOUND`, `CART_ITEM_NOT_FOUND` | Thiếu bàn, món hoặc dòng giỏ thuộc phiên hiện tại. |
| 409 | `ITEM_UNAVAILABLE` | Món đã ngừng bán khi thêm hoặc sửa. Vẫn cho phép xóa. |
| 422 | `VALIDATION_ERROR`, `INVALID_OPTION` | Sai kiểu, thiếu trường, số lượng không hợp lệ hoặc tùy chọn không được hỗ trợ. |
| 503 | `DB_BUSY`, `DB_UNAVAILABLE` | Quá thời gian chờ ghi hoặc DB không sẵn sàng. |

## Giao diện Python cho AI

Các phương thức trong `app.services.menu_service` và `app.services.cart_service` dùng chung schema Pydantic với API. `CartItemCreate`, `CartItemPatch` và `Cart` lần lượt tương ứng với body thêm, body sửa và kết quả giỏ ở trên.

```python
class MenuService:
    def search_menu_items(self, query: str) -> list[MenuItem]: ...

class CartService:
    def get_cart(self, session_id: str) -> Cart: ...
    def add_item(self, session_id: str, item: CartItemCreate) -> Cart: ...
    def update_item(self, session_id: str, cart_item_id: str, changes: CartItemPatch) -> Cart: ...
    def remove_item(self, session_id: str, cart_item_id: str) -> Cart: ...
    def clear_cart(self, session_id: str) -> Cart: ...
```

Tool lấy phiên từ request đã kiểm tra, tự tìm `cart_item_id` trong giỏ hiện tại và hỏi lại nếu tên món khớp nhiều dòng. Khi service báo lỗi nghiệp vụ, dùng mã lỗi ở trên. Khi thành công, đặt nguyên kết quả vào trường `cart` của phản hồi AI.

Định dạng voice/chat, enum giao diện và sự kiện bếp `NEW_ORDER` dùng mục 3 của [hướng dẫn triển khai](IMPLEMENTATION_GUIDE.md). Các endpoint tạo đơn, thanh toán và WebSocket sẽ được bổ sung ở giai đoạn tích hợp.
