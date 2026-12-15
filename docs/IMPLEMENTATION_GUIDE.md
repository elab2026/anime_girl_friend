# Tài Liệu Triển Khai Dự Án: Hệ Thống Đặt Món Cafe Bằng Giọng Nói AI & Nhân Vật Ảo (Digital Human)

Tài liệu này là bản hướng dẫn kỹ thuật và điều phối công việc dành cho nhóm **4 thành viên** trong **4 tuần**, áp dụng mô hình **Monorepo** và **Contract-first** (chốt cứng cấu trúc JSON giao tiếp trong 2 ngày đầu) để cả 4 mảng có thể phát triển song song, giảm thiểu chờ đợi và xung đột code.

---

## 1. Tổng Quan Dự Án & Kiến Trúc Hệ Thống

### 1.1. Mục tiêu hệ thống
Xây dựng ứng dụng web đặt món tại bàn cho quán cafe (quét mã QR bàn `/order?table=XX`), cho phép khách hàng:
1. **Đặt món bằng tay (Touch Ordering):** Chọn món, tùy chỉnh size/đường/đá/topping, xem giỏ hàng, thanh toán VietQR động. Luồng này **phải hoạt động độc lập hoàn toàn ngay cả khi tắt AI**.
2. **Đặt món bằng giọng nói (AI Voice + Digital Human):** Nhấn giữ nút nói (Push-to-Talk) trên điện thoại để gọi món tự nhiên bằng tiếng Việt (kể cả tiếng lóng như *"nâu đá"*, *"đen không đường"*, *"trà đào cam sả"*). Trợ lý ảo hiển thị biểu cảm, phát giọng nói và cử động miệng (lip-sync), đồng thời tự động cập nhật giỏ hàng hoặc điều hướng màn hình.
3. **Màn hình Bếp/Pha chế Realtime (`/kitchen`):** Nhận đơn mới tức thì qua WebSocket kèm chuông báo, theo dõi trạng thái xử lý đơn hàng.

### 1.2. Công nghệ đề xuất theo từng mảng

| Mảng | Công nghệ đề xuất | Ghi chú triển khai |
| --- | --- | --- |
| **Backend Core** | FastAPI (Python), SQLite (dev/MVP) hoặc PostgreSQL (staging/prod), SQLAlchemy / Pydantic, WebSockets, VietQR API/chuẩn EMVCo | Quản lý menu, giỏ hàng theo phiên, đơn hàng, rate limit, phát sự kiện xuống bếp. |
| **AI Voice Pipeline** | FFmpeg, Groq Whisper (`whisper-large-v3` / `turbo`), Gemini Flash (Function Calling), EdgeTTS (`vi-VN-HoaiMyNeural` / `vi-VN-NamMinhNeural`) | Chuẩn hóa audio 16kHz WAV, nhận diện tiếng Việt, gọi tool cập nhật trực tiếp Cart Service, tách câu & cache TTS. |
| **Frontend Order & Kitchen** | React hoặc Vue + Tailwind CSS (Mobile-first), Fetch/Axios, WebSocket client | Tối ưu hiển thị 4G (< 3 giây), hoạt động độc lập khi tắt AI, giao diện `/kitchen` có âm báo. |
| **Digital Human & Audio UX** | `pixi-live2d-display` (Live2D) hoặc Rive, Web Audio API (`AudioContext`, `AnalyserNode`), `MediaRecorder` API | Model nhẹ < 3–5MB, xử lý mở khóa `AudioContext` trên iOS Safari, có phương án fallback ảnh PNG/WebP + CSS. |
| **Hạ tầng & Staging** | Docker, Docker Compose, Nginx, Cloudflare Tunnel (hoặc VPS có SSL) | Bắt buộc có **HTTPS** từ cuối Tuần 2 để trình duyệt di động cấp quyền micro. |

### 1.3. Sơ đồ kiến trúc & Luồng dữ liệu

#### Sơ đồ tổng quan hệ thống
```mermaid
flowchart LR
    Guest["Khách hàng (iOS / Android)"] -->|Quét QR /order?table=XX| FE["Frontend Mobile + Avatar"]
    FE -->|Chạm chọn món / Thanh toán VietQR| REST["Backend REST API (FastAPI)"]
    FE -->|Nhấn giữ nói: audio + session_id + table_id| VoiceAPI["AI Voice Endpoint (/api/v1/voice-order)"]

    subgraph Backend ["Backend Monolith (/backend)"]
        VoiceAPI --> FFmpeg["FFmpeg (WAV 16kHz)"]
        FFmpeg --> Whisper["Groq Whisper (ASR)"]
        Whisper --> Gemini["Gemini Flash (Function Calling)"]
        Gemini -->|Gọi trực tiếp| CartSvc["Cart & Menu Service"]
        REST --> CartSvc
        CartSvc --> DB[("DB: Menu, Aliases, Cart, Orders")]
        Gemini -->|reply_text + emotion + action| TTS["EdgeTTS + Sentence Split + Cache"]
        TTS -->|audio_url(s)| VoiceAPI
        CartSvc -->|Tạo đơn thành công| WS["WebSocket Manager (/ws/kitchen)"]
    end

    VoiceAPI -->|JSON: reply_text, emotion, cart, audio_url, action| FE
    FE -->|Phát âm thanh + Lip-sync + Cập nhật Cart| Guest
    WS -->|Push đơn mới + Chuông báo| Kitchen["Màn hình Bếp (/kitchen)"]
```

#### Luồng tương tác Hybrid (Chạm tay vs Giọng nói)
```mermaid
sequenceDiagram
    actor U as Khách hàng
    participant A as Avatar & PushToTalk (Người 4)
    participant F as Order UI & Store (Người 3)
    participant B as BE Core & DB (Người 1)
    participant AI as AI Pipeline (Người 2)
    participant K as Kitchen Dashboard

    Note over U,F: Luồng 1 - Đặt món bằng tay (Chạy độc lập khi tắt AI)
    U->>F: Chạm chọn món + đường/đá/topping
    F->>B: POST /api/v1/cart/items
    B-->>F: Trả về Cart mới nhất
    F-->>A: Thông báo đổi trạng thái (emotion: happy/recommend)

    Note over U,AI: Luồng 2 - Đặt món bằng giọng nói (Hybrid Voice)
    U->>A: Nhấn giữ Push-to-Talk & nói
    A->>A: Mở khóa AudioContext (iOS) + Ghi âm (webm/mp4)
    A->>AI: POST /api/v1/voice-order (audio, session_id, table_id)
    AI->>AI: FFmpeg -> Groq Whisper -> Gemini Flash
    AI->>B: Gọi Cart Service thêm/sửa/xóa món
    B-->>AI: Cart mới nhất + Tổng tiền
    AI->>AI: EdgeTTS (tách câu / lấy từ cache)
    AI-->>A: JSON (reply_text, emotion, cart, audio_url, action)
    A->>F: Đồng bộ Cart Store + Thực thi action (VD: OPEN_CART)
    A->>U: Đổi biểu cảm + Phát audio + Lip-sync

    Note over U,K: Luồng 3 - Đặt đơn & Thanh toán VietQR
    U->>F: Bấm Xác nhận đặt món / Thanh toán VietQR
    F->>B: POST /api/v1/orders
    B-->>F: Trả về mã đơn + ảnh VietQR động
    B-->>K: Push WebSocket /ws/kitchen (Đơn mới)
    K->>K: Phát chuông báo & hiển thị đơn pha chế
```

---

## 2. Phân Chia Vai Trò & Bản Đồ Sở Hữu Thư Mục

### 2.1. Bảng phân công trách nhiệm 4 thành viên

| Thành viên | Vai trò chính | Trách nhiệm cốt lõi | Đầu ra chính |
| --- | --- | --- | --- |
| **Người 1 (BE Core)** | Backend, DB & Hạ tầng | Thiết kế DB (menu, từ đồng nghĩa món, bàn, đơn hàng), quản lý trạng thái giỏ hàng theo phiên, WebSocket đẩy đơn xuống bếp, tạo mã VietQR động, dựng Docker và deploy server HTTPS. | REST API giỏ hàng/menu, WebSocket `/ws/kitchen`, môi trường staging có HTTPS. |
| **Người 2 (AI Engineer)** | AI & Pipeline giọng nói | Chuẩn hóa audio đầu vào (FFmpeg), nối ASR (Groq Whisper), viết System Prompt quán cafe + Function Calling (Gemini Flash) gọi thẳng vào service giỏ hàng của Người 1, nối TTS (EdgeTTS) + tách câu + cache câu cố định, chống spam API. | Module `/api/v1/voice-order` & `/api/v1/chat-order`, bộ test 20 kịch bản gọi món tiếng Việt. |
| **Người 3 (FE Core)** | Mobile Menu & Màn hình Bếp | Làm giao diện đặt món trên điện thoại (`/order?table=XX`): danh mục, popup chọn đường/đá/topping, giỏ hàng Bottom Sheet, màn hình thanh toán VietQR; làm trang quản lý đơn cho pha chế (`/kitchen`) có chuông báo. | Web Mobile Order hoàn chỉnh (chạy được cả khi tắt AI) + trang Kitchen Dashboard. |
| **Người 4 (Avatar & QA)** | Digital Human, Audio UX & Test thực tế | Tích hợp Live2D (`pixi-live2d-display`) hoặc Rive, tối ưu dung lượng model dưới 3–5MB, code Lip-sync theo âm lượng audio, xử lý nút Nhấn giữ để nói (Push-to-Talk) tương thích cả iOS Safari lẫn Android Chrome, quản lý kiểm thử ngoài quán thật. | Component `<AvatarStage>` + `<PushToTalkButton>`, báo cáo test thực tế 4G/tiếng ồn. |

### 2.2. Cấu trúc thư mục dự án & Quyền sở hữu (Code Ownership)

Để tránh xung đột khi merge code, mỗi thư mục được gán rõ người sở hữu chính và các vùng **dùng chung (Shared Contracts)** cần thống nhất trước khi sửa:

```text
anime_girl_friend/
├── docs/                                # Tài liệu kiến trúc, API contract, hướng dẫn triển khai (Cả nhóm)
│   └── IMPLEMENTATION_GUIDE.md
├── infra/                               # Hạ tầng triển khai & HTTPS Staging [Người 1]
│   ├── docker/                          # Dockerfile, docker-compose cho BE/FE/Redis/DB
│   ├── nginx/                           # Reverse proxy, cấu hình SSL & WebSocket upgrade
│   └── tunnel/                          # Cấu hình Cloudflare Tunnel test trên điện thoại từ Tuần 2
├── backend/                             # Toàn bộ mã nguồn Backend [Người 1 + Người 2]
│   ├── app/
│   │   ├── core/                        # Config, biến môi trường, rate limit, logging, security [Người 1]
│   │   ├── db/
│   │   │   ├── migrations/              # Script khởi tạo / nâng cấp schema DB [Người 1]
│   │   │   └── seeds/                   # Dữ liệu mẫu 25–30 món cafe, topping, aliases, bàn [Người 1]
│   │   ├── schemas/                     # [SHARED BE] Pydantic models chốt Hợp đồng dữ liệu 1, 2, 3 [Người 1 + Người 2]
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── endpoints/           # REST endpoints: menu, cart, orders, vietqr, voice-order, chat-order [Người 1 + Người 2]
│   │   │       └── ws/                  # WebSocket endpoint /ws/kitchen [Người 1]
│   │   ├── services/                    # Business logic: MenuService, CartService, OrderService, VietQRService [Người 1]
│   │   ├── ai/                          # Toàn bộ AI Voice Pipeline [Người 2]
│   │   │   ├── audio/                   # FFmpeg converter (webm/mp4 -> wav 16kHz mono), kiểm tra độ dài audio
│   │   │   ├── asr/                     # Client gọi Groq Whisper + xử lý từ dễ nhận nhầm
│   │   │   ├── llm/                     # Client Gemini Flash + định nghĩa Function Calling tools
│   │   │   ├── prompts/                 # System prompt quán cafe, quy tắc hỏi lại, giới hạn < 25 từ
│   │   │   ├── tts/                     # EdgeTTS, tách câu ngắn (sentence splitting), quản lý cache 10–15 câu cố định
│   │   │   └── pipeline/                # Orchestrator nối Audio -> ASR -> LLM -> CartService -> TTS
│   │   └── utils/                       # Hàm tiện ích dùng chung ở Backend [Người 1 + Người 2]
│   ├── storage/
│   │   ├── uploads/                     # File audio tạm từ client gửi lên (tự xóa sau khi xử lý) [Người 2]
│   │   └── tts_cache/                   # File audio TTS tạo sẵn / cache theo hash câu thoại [Người 2]
│   ├── scripts/                         # Script chạy thử pipeline độc lập, benchmark độ trễ, seed DB [Người 1 + Người 2]
│   └── tests/
│       ├── unit/                        # Unit test API & Cart logic [Người 1]
│       └── ai_scenarios/                # Bộ test 20 kịch bản gọi món tiếng Việt [Người 2]
├── frontend/                            # Toàn bộ mã nguồn Frontend [Người 3 + Người 4]
│   ├── public/
│   │   ├── models/                      # File model Live2D / Rive đã nén (< 3–5MB) [Người 4]
│   │   ├── fallback-avatar/             # Bộ ảnh PNG/WebP đa biểu cảm (dùng cho loading & phương án dự phòng) [Người 4]
│   │   └── sounds/                      # Âm thanh chuông báo đơn mới (/kitchen) & hiệu ứng bấm [Người 3 + Người 4]
│   └── src/
│       ├── assets/                      # Hình ảnh món ăn, icon, CSS toàn cục [Người 3]
│       ├── contracts/                   # [SHARED FE] TypeScript types/interfaces khớp với backend/app/schemas [Người 3 + Người 4]
│       ├── mocks/                       # [SHARED FE] Mock JSON menu, cart, AI response để FE/Avatar chạy Tuần 1 [Người 3 + Người 4]
│       ├── services/                    # HTTP API client, WebSocket client, quản lý session_id [Người 3]
│       ├── stores/                      # [SHARED FE] State toàn cục: cartStore, avatarStore, sessionStore [Người 3 + Người 4]
│       ├── components/                  # UI components dùng chung (Modal, Toast, ErrorBanner, NetworkStatus) [Người 3]
│       └── features/
│           ├── order/                   # Giao diện đặt món Mobile-first (/order?table=XX) [Người 3]
│           │   ├── components/          # Danh mục, MenuItemCard, Popup đường/đá/topping, CartBottomSheet, VietQRModal
│           │   └── pages/               # Trang OrderPage, trang báo lỗi mất mạng / hết phiên
│           ├── kitchen/                 # Màn hình Bếp (/kitchen) [Người 3]
│           │   ├── components/          # OrderTicketCard, SoundAlertToggle, FilterTabs
│           │   └── pages/               # Trang KitchenDashboardPage
│           └── avatar/                  # Digital Human & Audio UX [Người 4]
│               ├── stage/               # Component <AvatarStage>, bộ điều khiển biểu cảm & fallback renderer
│               ├── audio/               # Component <PushToTalkButton>, mở khóa AudioContext iOS, bộ phân tích lip-sync
│               └── sandbox/             # Trang test độc lập cho Avatar & audio trong Tuần 1–2
└── qa/                                  # Quản lý kiểm thử thực tế tại quán cafe [Người 4 chủ trì, cả nhóm phối hợp]
    ├── test_cases/                      # Kịch bản 30 tình huống lắt léo (giọng vùng miền, đổi ý, hủy món, ồn)
    ├── reports/                         # Báo cáo độ trễ 4G, tỷ lệ nhận diện đúng, bug trên iOS/Android thật
    └── demos/                           # Video quay màn hình & kịch bản demo cuối Tuần 4
```

> **Quy tắc sửa file dùng chung (`[SHARED]`):**
> Bất kỳ thay đổi nào trong `backend/app/schemas/`, `frontend/src/contracts/`, `frontend/src/mocks/`, hoặc `frontend/src/stores/` đều phải thông báo cho các thành viên liên quan trước khi mở Pull Request vào `dev`.

---

## 3. Ba "Hợp Đồng Dữ Liệu" Bắt Buộc Chốt Trong Ngày 1–2

Trong 2 ngày đầu tiên, cả 4 thành viên họp chốt cứng 3 hợp đồng dưới đây. Sau khi chốt, **Người 3** và **Người 4** tạo dữ liệu giả trong `frontend/src/mocks/` để làm giao diện ngay mà không cần đợi Backend hay AI xong.

### 3.1. Hợp đồng 1: Cấu trúc giao tiếp AI (`/api/v1/voice-order` & `/api/v1/chat-order`)

#### Request gửi lên
- **`POST /api/v1/voice-order`** (`multipart/form-data`):
  - `audio`: File ghi âm từ trình duyệt (`audio/webm` hoặc `audio/mp4`).
  - `session_id`: Chuỗi định danh phiên theo bàn (UUID hoặc Session Token do BE cấp).
  - `table_id`: Mã bàn quét từ QR (ví dụ `"05"` hoặc `"table-05"`).
- **`POST /api/v1/chat-order`** (`application/json`) — dùng cho kiểm thử nhanh hoặc dự phòng khi khách không tiện nói:
  ```json
  {
    "session_id": "sess_b05_8f9a21",
    "table_id": "05",
    "text": "Cho anh hai nâu đá ít ngọt và một trà đào cam sả size L"
  }
  ```

#### Response JSON chuẩn trả về từ AI
Cả `/api/v1/voice-order` và `/api/v1/chat-order` đều trả về **cùng một cấu trúc**:

```json
{
  "request_id": "req_01JABCXYZ",
  "transcript": "Cho anh hai nâu đá ít ngọt và một trà đào cam sả size lớn",
  "reply_text": "Dạ em đã thêm 2 cà phê sữa đá ít ngọt và 1 trà đào cam sả size L cho mình rồi ạ.",
  "emotion": "happy",
  "action": "OPEN_CART",
  "action_payload": {
    "highlight_item_ids": ["ca-phe-sua-da", "tra-dao-cam-sa"]
  },
  "audio_url": "/storage/tts_cache/reply_01JABCXYZ.mp3",
  "audio_urls": [
    "/storage/tts_cache/cached_da_em_da_them.mp3",
    "/storage/tts_cache/reply_01JABCXYZ_part2.mp3"
  ],
  "cart": {
    "session_id": "sess_b05_8f9a21",
    "table_id": "05",
    "total_items": 3,
    "subtotal": 123000,
    "discount": 0,
    "total_amount": 123000,
    "items": [
      {
        "cart_item_id": "ci_001",
        "item_id": "ca-phe-sua-da",
        "name": "Cà phê sữa đá",
        "quantity": 2,
        "size": "M",
        "temperature": "ICED",
        "sugar_level": 50,
        "ice_level": 100,
        "toppings": [],
        "unit_price": 32000,
        "line_total": 64000,
        "note": ""
      },
      {
        "cart_item_id": "ci_002",
        "item_id": "tra-dao-cam-sa",
        "name": "Trà đào cam sả",
        "quantity": 1,
        "size": "L",
        "temperature": "ICED",
        "sugar_level": 100,
        "ice_level": 100,
        "toppings": [
          {
            "topping_id": "tp-thach-dao",
            "name": "Thạch đào",
            "price": 7000
          }
        ],
        "unit_price": 52000,
        "line_total": 59000,
        "note": ""
      }
    ]
  },
  "meta": {
    "asr_ms": 420,
    "llm_ms": 680,
    "tts_ms": 510,
    "total_ms": 1690
  }
}
```

#### Quy ước các tập giá trị cố định (Enum)
- **`emotion`** (tập cố định 5 trạng thái):
  - `idle`: Trạng thái chờ mặc định.
  - `happy`: Vui vẻ, xác nhận đã thêm món / thanh toán thành công.
  - `thinking`: Đang xử lý hoặc đang hỏi lại làm rõ tùy chọn.
  - `recommend`: Gợi ý món bán chạy, topping hoặc combo đi kèm.
  - `sorry`: Xin lỗi khi không nghe rõ, hết món, hoặc vượt giới hạn lượt gọi AI.
- **`action`** (cờ điều khiển giao diện):
  - `NONE`: Chỉ hiển thị lời thoại và phát âm thanh, không đổi màn hình.
  - `OPEN_CART`: Tự động mở Bottom Sheet giỏ hàng để khách kiểm tra lại.
  - `OPEN_CHECKOUT`: Mở màn hình xác nhận đặt đơn / mã thanh toán VietQR.
  - `HIGHLIGHT_ITEM`: Cuộn tới và làm nổi bật món được nhắc đến (dựa theo `action_payload.highlight_item_ids`).
- **`audio_url` và `audio_urls`**:
  - Hỗ trợ cả 1 URL (`audio_url`) cho câu ngắn và mảng URL (`audio_urls`) khi Người 2 tách câu để giảm độ trễ (ví dụ câu đầu lấy từ cache phát ngay, câu sau nối tiếp). Người 4 ưu tiên phát tuần tự `audio_urls` nếu mảng có dữ liệu; nếu không thì phát `audio_url`.
- **Nguyên tắc tính tiền:** Toàn bộ `unit_price`, `line_total`, `subtotal`, `total_amount` do **Backend (Người 1)** tính từ bảng giá trong DB, Frontend và AI tuyệt đối không tự cộng tiền.

---

### 3.2. Hợp đồng 2: Định dạng mã món, tùy chọn & Từ đồng nghĩa (`aliases`)

#### Quy ước tùy chọn món chuẩn hóa
| Trường | Kiểu dữ liệu | Tập giá trị hợp lệ | Giá trị mặc định khuyến nghị |
| --- | --- | --- | --- |
| `size` | `string` | `"S"`, `"M"`, `"L"` | `"M"` (hoặc theo cấu hình từng món) |
| `temperature` | `string` | `"HOT"`, `"ICED"` | `"ICED"` (nếu món hỗ trợ cả nóng & đá thì AI cần hỏi lại nếu khách chưa nói) |
| `sugar_level` | `integer` | `0`, `30`, `50`, `70`, `100` | `100` (*"ít ngọt"* -> `50`, *"không đường"* -> `0`, *"ngọt vừa"* -> `70`) |
| `ice_level` | `integer` | `0`, `30`, `50`, `70`, `100` | `100` (*"ít đá"* -> `50`, *"không đá"* -> `0`, món nóng mặc định `0`) |
| `toppings` | `array` | Danh sách `topping_id` hợp lệ từ DB | `[]` |

#### Ví dụ bản ghi Menu Item trong DB / API `/api/v1/menu`
```json
{
  "item_id": "ca-phe-sua-da",
  "category_id": "ca-phe",
  "name": "Cà phê sữa đá",
  "base_price": 29000,
  "is_available": true,
  "supports_hot": true,
  "supports_iced": true,
  "default_size": "M",
  "sizes": [
    { "code": "S", "label": "Nhỏ", "price_delta": -4000 },
    { "code": "M", "label": "Vừa", "price_delta": 0 },
    { "code": "L", "label": "Lớn", "price_delta": 6000 }
  ],
  "allowed_toppings": [
    { "topping_id": "tp-kem-muoi", "name": "Kem muối", "price": 10000 },
    { "topping_id": "tp-thach-ca-phe", "name": "Thạch cà phê", "price": 7000 }
  ],
  "aliases": [
    "nâu đá",
    "cà phê nâu",
    "bạc xỉu ít sữa",
    "cafe sữa",
    "cf sữa đá",
    "cà phê sữa"
  ],
  "image_url": "/assets/menu/ca-phe-sua-da.webp",
  "description": "Cà phê phin truyền thống pha cùng sữa đặc."
}
```

#### Ví dụ một số từ đồng nghĩa (`aliases`) bắt buộc chuẩn bị sẵn trong dữ liệu mẫu
- **Cà phê sữa đá:** `"nâu đá"`, `"cafe nâu"`, `"cf sữa"`, `"cà phê nâu đá"`
- **Cà phê đen:** `"đen đá"`, `"đen không đường"`, `"americano đá"` (nếu tách riêng thì map đúng mã), `"cf đen"`
- **Trà đào cam sả:** `"trà đào"`, `"đào cam sả"`, `"trà đào sả"`
- **Trà sữa trân châu đường đen:** `"trà sữa đường đen"`, `"sữa tươi trân châu đường đen"` (tùy menu thực tế)
- **Từ khóa chỉnh sửa tùy chọn:** `"ít đường"` / `"ít ngọt"` -> `50`, `"giảm đá"` / `"ít đá"` -> `50`, `"không đường"` -> `0`, `"nóng"` -> `HOT`, `"đá"` -> `ICED`.

#### Cấu trúc gói tin WebSocket `/ws/kitchen`
```json
{
  "event": "NEW_ORDER",
  "order": {
    "order_id": "ORD-20261215-0014",
    "table_id": "05",
    "status": "PENDING",
    "payment_status": "WAITING_TRANSFER",
    "created_at": "2026-12-15T10:25:12+07:00",
    "total_amount": 123000,
    "items": [
      {
        "name": "Cà phê sữa đá",
        "quantity": 2,
        "size": "M",
        "temperature": "ICED",
        "sugar_level": 50,
        "ice_level": 100,
        "toppings": [],
        "note": ""
      }
    ]
  }
}
```
> Các giá trị `status` đơn hàng: `PENDING` (Mới nhận) -> `PREPARING` (Đang pha) -> `READY` (Hoàn tất / Mang ra bàn) -> `COMPLETED` / `CANCELLED`.

---

### 3.3. Hợp đồng 3: Định dạng thu âm gửi từ trình duyệt & Xử lý Audio

1. **Định dạng gửi từ Frontend (Người 4):**
   - Dùng `MediaRecorder` API tự động chọn MIME type được trình duyệt hỗ trợ:
     - **Android Chrome / Desktop Chrome:** `audio/webm;codecs=opus` (hoặc `audio/webm`).
     - **iOS Safari:** `audio/mp4` (AAC).
   - Gửi kèm `session_id` và `table_id` trong `FormData`.
   - **Ràng buộc chống nhấn nhầm ở Frontend:**
     - Thời lượng ghi âm tối thiểu `>= 400ms` (nếu ngắn hơn, bỏ qua và nhắc nhẹ *"Bạn nhấn giữ lâu hơn một chút nhé"*).
     - Thời lượng ghi âm tối đa `15 giây` (tự động ngắt và gửi lên để tránh file quá nặng trên mạng 4G).
2. **Chuẩn hóa ở Backend (Người 2):**
   - Nhận file gốc (`webm` / `mp4` / `ogg`), dùng **FFmpeg** chuyển đổi bắt buộc về chuẩn:
     - Container: **WAV**
     - Sample rate: **16,000 Hz** (`-ar 16000`)
     - Kênh âm thanh: **Mono** (`-ac 1`)
     - Codec: **PCM 16-bit** (`pcm_s16le`)
   - Nếu sau khi chuyển đổi mà âm lượng gần như im lặng hoặc thời lượng < 0.4s -> không gọi Groq Whisper, trả ngay `emotion: "sorry"`, `reply_text: "Em chưa nghe rõ, bạn nói lại giúp em nhé."` (có thể dùng file TTS cache sẵn).
   - Xóa file upload tạm trong `backend/storage/uploads/` ngay sau khi xử lý xong để tránh đầy ổ cứng.

---

## 4. Hướng Dẫn Triển Khai Kỹ Thuật Theo Từng Thành Viên

### 4.1. Người 1 — Backend Core, DB & Hạ tầng

1. **Thiết kế Database (`backend/app/db/`):**
   - `tables`: Mã bàn (`table_id`), tên hiển thị, trạng thái hoạt động, secret/salt phục vụ tạo session.
   - `categories` & `menu_items`: Thông tin món, giá gốc, `supports_hot`, `supports_iced`, bảng `menu_item_sizes`, bảng `toppings` và bảng liên kết món-topping.
   - `menu_aliases`: Lưu các tên gọi vùng miền/tiếng lóng trỏ về `item_id` để phục vụ cả tìm kiếm tay lẫn AI matching.
   - `sessions`: `session_id`, `table_id`, `ai_calls_count`, `expires_at`, trạng thái hoạt động.
   - `cart_items`: Giỏ hàng gắn với `session_id` (lưu `item_id`, `quantity`, `size`, `temperature`, `sugar_level`, `ice_level`, `topping_ids`, `note`).
   - `orders` & `order_items`: Đơn hàng đã chốt, trạng thái pha chế, trạng thái thanh toán VietQR.
2. **Hệ thống REST API & WebSocket (`backend/app/api/v1/`):**
   - `POST /api/v1/sessions`: Khởi tạo hoặc khôi phục phiên theo `table_id` khi khách quét QR.
   - `GET /api/v1/menu`: Trả về danh mục, 25–30 món mẫu, size, topping, `aliases`.
   - `GET /api/v1/cart`, `POST /api/v1/cart/items`, `PATCH /api/v1/cart/items/{id}`, `DELETE /api/v1/cart/items/{id}`: CRUD giỏ hàng.
   - `POST /api/v1/orders`: Tạo đơn từ giỏ hàng hiện tại, sinh **ảnh/URL VietQR động** (gồm đúng số tiền và nội dung chuyển khoản chứa mã đơn + số bàn), đồng thời broadcast sự kiện `NEW_ORDER` qua WebSocket `/ws/kitchen`.
   - `GET /api/v1/orders/{order_id}` & `PATCH /api/v1/orders/{order_id}/status`: Bếp cập nhật trạng thái (`PREPARING`, `READY`, `CANCELLED`).
   - `WS /ws/kitchen`: Duy trì danh sách kết nối màn hình bếp, hỗ trợ ping/pong giữ kết nối.
3. **Cart Service dùng chung cho AI:**
   - Viết các hàm service rõ ràng trong `backend/app/services/cart_service.py` (như `add_item`, `update_item`, `remove_item`, `clear_cart`, `get_cart`) để **Người 2** import và gọi trực tiếp bên trong Python (không cần AI tự gọi vòng qua HTTP).
4. **Bảo vệ phiên & Hạ tầng HTTPS:**
   - **Rate limit:** Giới hạn số lượt gọi `/api/v1/voice-order` mỗi phiên (ví dụ tối đa 20–30 lượt/phiên hoặc cooldown 1.5s giữa 2 lần gọi) để tránh spam API Groq/Gemini.
   - **Auto-cleanup:** Dọn các `sessions` và `cart_items` hết hạn (ví dụ quá 2 giờ không hoạt động).
   - **Staging HTTPS từ Tuần 2:** Dựng Docker Compose + Cloudflare Tunnel (hoặc VPS Nginx + Let's Encrypt) trỏ sẵn 1 domain HTTPS ổn định cho cả nhóm test trực tiếp trên iPhone/Android.

---

### 4.2. Người 2 — AI & Voice Pipeline

1. **Luồng xử lý chuẩn trong `backend/app/ai/pipeline/`:**
   - Bước 1 (`audio/`): Kiểm tra dung lượng file, dùng FFmpeg convert `webm`/`mp4` -> WAV 16kHz mono.
   - Bước 2 (`asr/`): Gửi WAV sang **Groq Whisper** (`language="vi"`), truyền thêm `prompt` gợi ý tên các món đặc trưng của quán để giảm lỗi nhận sai chữ (ví dụ: *"Cà phê sữa đá, bạc xỉu, trà đào cam sả, kem muối..."*).
   - Bước 3 (`llm/` + `prompts/`): Gửi văn bản vào **Gemini Flash** kèm:
     - Lịch sử hội thoại rút gọn của phiên (3–5 lượt gần nhất).
     - Danh sách menu tóm tắt (mã món, tên chuẩn, `aliases`, tùy chọn hợp lệ) và trạng thái giỏ hàng hiện tại.
     - Bộ **Function Calling Tools** gọi thẳng vào `CartService` và `MenuService` của Người 1.
   - Bước 4 (`tts/`): Sinh âm thanh tiếng Việt bằng **EdgeTTS**.
2. **Thiết kế Function Calling Tools cho Gemini Flash:**
   - `search_menu_items(query)`: Tìm món theo tên hoặc `aliases`.
   - `add_to_cart(item_id, quantity, size, temperature, sugar_level, ice_level, topping_ids, note)`: Thêm món vào giỏ hàng.
   - `update_cart_item(cart_item_id_or_item_name, quantity, size, temperature, sugar_level, ice_level, topping_ids)`: Đổi size, bớt đường, đổi số lượng khi khách đổi ý.
   - `remove_from_cart(item_id_or_name)`: Xóa/hủy món khỏi giỏ.
   - `get_cart_summary()`: Kiểm tra lại khách đã gọi những gì và tổng tiền.
   - `trigger_ui_action(action)`: Yêu cầu mở giỏ hàng (`OPEN_CART`) hoặc mở thanh toán (`OPEN_CHECKOUT`) khi khách nói *"tính tiền đi em"*, *"xem giỏ hàng"*.
3. **Nguyên tắc viết System Prompt (`backend/app/ai/prompts/`):**
   - Xưng hô nhất quán, thân thiện (ví dụ *"em"* - *"anh/chị"* hoặc *"mình"*).
   - **Câu trả lời dưới 25 từ**, tự nhiên để đọc thành tiếng nhanh, không liệt kê dấu gạch đầu dòng rườm rà.
   - Nếu món hỗ trợ cả nóng & đá (`supports_hot && supports_iced`) mà khách chưa nói rõ -> tự động hỏi lại ngắn gọn (ví dụ *"Cà phê sữa mình dùng nóng hay đá ạ?"*) với `emotion: "thinking"`.
   - Chỉ chọn `emotion` trong đúng 5 giá trị đã chốt.
   - Không bịa món ngoài menu; nếu hết món hoặc không có -> dùng `emotion: "sorry"` và gợi ý món tương tự (`recommend`).
4. **Tối ưu độ trễ (< 2.5–3s tổng thời gian) & Chống spam:**
   - **TTS Cache (`storage/tts_cache/`):** Sinh sẵn 10–15 câu cố định dùng nhiều (chào mở đầu, *"Dạ em chưa nghe rõ, bạn nói lại giúp em nhé"*, *"Dạ mình đợi em một chút nha"*, *"Dạ em mở giỏ hàng cho mình kiểm tra nhé"*).
   - **Tách câu TTS (Sentence Splitting):** Nếu `reply_text` gồm 2 câu, tách theo dấu câu (`.`, `?`, `!`) để chạy EdgeTTS song song hoặc ghép câu đầu từ cache + câu sau sinh mới, trả về `audio_urls`.
   - **Chống spam API:** Kiểm tra khóa xử lý theo `session_id` (tránh 1 phiên gửi 2 request song song cùng lúc) và tôn trọng rate limit từ `core/`.
5. **Bộ test 20 kịch bản tiếng Việt (`backend/tests/ai_scenarios/`):**
   - Bao gồm: gọi nhiều món 1 lúc, dùng tiếng lóng (*"nâu đá"*, *"đen không đường"*), đổi ý giữa chừng (*"thôi đổi sang size L ít đá"*), hủy món, hỏi món gợi ý, thiếu nóng/đá, câu vô nghĩa/nhiễu, yêu cầu tính tiền.

---

### 4.3. Người 3 — Frontend Core (Mobile Order & Kitchen Dashboard)

1. **Mobile Order (`/order?table=XX`) (`frontend/src/features/order/`):**
   - **Đọc tham số bàn:** Lấy `table` từ URL query, gọi `POST /api/v1/sessions` để giữ `session_id` trong `sessionStorage`/`localStorage`.
   - **Chế độ hoạt động độc lập (AI-off fallback):** Toàn bộ menu, popup chọn size/đường/đá/topping, giỏ hàng Bottom Sheet và thanh toán VietQR phải dùng được trơn tru bằng tay dù server AI đang tắt hoặc lỗi.
   - **Thanh tìm kiếm & Danh mục:** Lọc nhanh theo danh mục và khớp cả tên món lẫn `aliases`.
   - **Popup tùy chỉnh món:** Nút chọn trực quan size (`S`, `M`, `L`), Nóng/Đá, mức đường/đá (`0`, `30`, `50`, `70`, `100`), danh sách topping.
   - **Giỏ hàng Bottom Sheet & Thanh toán VietQR:** Hiển thị tổng tiền từ Backend, nút xác nhận đặt món, màn hình hiển thị mã QR động + số tiền + nội dung chuyển khoản + trạng thái đơn.
   - **Ghép khu vực Digital Human (Tuần 3):** Dành sẵn khung màn hình dọc phía trên/góc gọn gàng cho `<AvatarStage>` và thanh điều khiển dưới đáy cho `<PushToTalkButton>`, đồng bộ `cartStore` ngay lập tức khi Người 4 nhận kết quả từ `/api/v1/voice-order`.
2. **Kitchen Dashboard (`/kitchen`) (`frontend/src/features/kitchen/`):**
   - Kết nối WebSocket `/ws/kitchen` có cơ chế tự động kết nối lại (exponential backoff) khi rớt mạng.
   - Hiển thị danh sách phiếu đơn theo cột/trạng thái (`Mới nhận`, `Đang pha`, `Hoàn tất`), nổi bật các tùy chọn đường/đá/topping/ghi chú để pha chế không làm nhầm.
   - **Chuông báo đơn mới:** Phát âm thanh từ `frontend/public/sounds/` khi có sự kiện `NEW_ORDER` (kèm nút *"Bật âm thanh"* để người dùng bấm lần đầu mở khóa audio trên trình duyệt bếp).
3. **Tối ưu 4G (< 3 giây) & Xử lý lỗi mạng (Tuần 4):**
   - **Tải trang ưu tiên (Progressive Loading):** Render ngay khung giao diện menu + ảnh tĩnh nhân vật (`public/fallback-avatar/`) trước; tải model Live2D/Rive bất đồng bộ sau để không chặn thao tác đặt món trên 4G yếu.
   - **Trạng thái mất mạng / Timeout:** Hiển thị banner rõ ràng khi mất kết nối API/WebSocket, cho phép thử lại ngay mà không mất giỏ hàng đã chọn.

---

### 4.4. Người 4 — Digital Human, Audio UX & Kiểm Thử Thực Tế

1. **Component `<AvatarStage>` (`frontend/src/features/avatar/stage/`):**
   - Tích hợp Live2D (`pixi-live2d-display`) hoặc Rive, kiểm soát chặt tổng dung lượng asset tải ban đầu **dưới 3–5MB** (nén texture, bỏ motion thừa).
   - Hỗ trợ nhận prop/store gồm `emotion` (5 trạng thái: `idle`, `happy`, `thinking`, `recommend`, `sorry`), `isSpeaking`, và `audioLevel` (`0.0` -> `1.0`).
   - **Lip-sync theo âm lượng:** Dùng Web Audio API (`AnalyserNode`) đọc biên độ tần số giọng nói theo từng frame (`requestAnimationFrame`) để điều khiển độ mở miệng (`ParamMouthOpenY` trên Live2D hoặc state tương ứng trên Rive).
   - **Tương tác Hybrid (Tuần 3):** Lắng nghe sự kiện từ `cartStore` khi khách **tự chạm menu** thêm món -> kích hoạt biểu cảm `happy` hoặc `recommend` và hiển thị bong bóng gợi ý món kèm ngắn gọn.
   - **Trang test độc lập (`features/avatar/sandbox/`):** Dùng để kiểm tra 5 biểu cảm và chạy lip-sync với 1 file `.mp3` mẫu ngay từ Tuần 1 mà không cần đợi FE Order hay Backend.
2. **Component `<PushToTalkButton>` & Audio UX (`frontend/src/features/avatar/audio/`):**
   - Xử lý sự kiện chạm đa nền tảng (`PointerEvents` / `TouchEvents`) tránh bị kẹt trạng thái giữ khi ngón tay trượt ra ngoài nút hoặc khi hiện menu ngữ cảnh trên iOS.
   - **Mở khóa `AudioContext` trên iOS Safari:** Ngay trong sự kiện cử chỉ chạm đầu tiên của người dùng (nhấn giữ nút nói hoặc chạm bắt đầu), gọi `audioContext.resume()` và phát buffer im lặng nếu cần để Safari cho phép phát audio trả về từ AI ngay sau đó.
   - Tự động chọn định dạng ghi âm phù hợp (`audio/mp4` trên Safari/iOS, `audio/webm` trên Chrome/Android), hiển thị sóng âm / thời gian đang thu và giới hạn tối đa 15 giây.
   - Đọc `audio_urls` (hoặc `audio_url`), phát nối tiếp mượt mà từng đoạn và báo trạng thái `isSpeaking` cho `<AvatarStage>`.
3. **Phương án dự phòng bắt buộc ở Tuần 3:**
   - Nếu tới **giữa Tuần 3**, model Live2D bị giật, lag FPS hoặc crash trình duyệt trên máy Android tầm thấp/yếu -> **chuyển ngay sang phương án dự phòng** trong `public/fallback-avatar/`: dùng bộ ảnh nhân vật PNG/WebP sắc nét theo 5 biểu cảm + animation CSS nhẹ (nhún thở, nháy mắt/đổi miệng theo mức âm lượng) hoặc Rive tối giản, đảm bảo không làm trễ mốc nghiệm thu chung.
4. **Kế hoạch kiểm thử thực tế tại quán cafe (`qa/`):**
   - Chuẩn bị **30 tình huống gọi món lắt léo** trên mạng 4G trong môi trường có nhạc nền và tiếng ồn quán cafe thật: nói nhanh, giọng Bắc/Trung/Nam, đổi ý giữa câu, hủy món vừa gọi, nói ngắt quãng, vừa chạm vừa nói.
   - Đo và ghi nhận số liệu vào `qa/reports/`: thời gian tải trang trên 4G, độ trễ từ lúc thả nút nói đến khi nhân vật cất tiếng, tỷ lệ nhận diện đúng món, lỗi UI trên màn hình nhỏ (iPhone SE / Android màn hình nhỏ).
   - Quay video demo luồng Hybrid hoàn chỉnh lưu tham chiếu tại `qa/demos/`.

---

## 5. Lộ Trình Triển Khai 4 Tuần & Checklist Nghiệm Thu

### Tuần 1: Khởi tạo & Chạy độc lập
- **Người 1 (BE Core):** Dựng khung FastAPI, thiết kế DB SQLite/Postgres, nhập dữ liệu mẫu 25–30 món cafe + `aliases`, viết API lấy menu và CRUD giỏ hàng.
- **Người 2 (AI Engineer):** Thử nghiệm độc lập bằng script Python (`backend/scripts/`): Audio -> Groq Whisper -> Gemini Flash Tool Calling -> EdgeTTS. Đo độ trễ từng khâu.
- **Người 3 (FE Core):** Dựng khung giao diện Mobile-first (Vue/React + Tailwind), làm màn hình Menu, popup tùy chỉnh món và giỏ hàng bằng dữ liệu mock (`src/mocks/`).
- **Người 4 (Avatar & QA):** Chọn model Live2D/Rive nhẹ (< 3–5MB), dựng trang test riêng (`features/avatar/sandbox/`) hiển thị nhân vật, test đổi 5 biểu cảm và chạy lip-sync với 1 file `.mp3` mẫu.
- **Mốc nghiệm thu cuối Tuần 1:** Chốt xong 3 hợp đồng dữ liệu JSON; từng mảng chạy demo độc lập trên máy cá nhân.

### Tuần 2: Nối luồng cốt lõi
- **Người 1 (BE Core):** Làm API tạo đơn, sinh ảnh VietQR động, dựng WebSocket `/ws/kitchen`, cấu hình tunnel/server **HTTPS** cho cả nhóm test trên điện thoại.
- **Người 2 (AI Engineer):** Đóng gói pipeline AI thành API (`/api/v1/voice-order`, `/api/v1/chat-order`) nối trực tiếp vào Cart Service của Người 1. Tinh chỉnh Prompt tiếng Việt (trả lời dưới 25 từ, tự hỏi lại khi thiếu nóng/đá).
- **Người 3 (FE Core):** Nối FE với API thật của Người 1. Hoàn thiện luồng quét QR -> chọn món -> thanh toán VietQR. Làm xong giao diện `/kitchen` có tiếng báo đơn mới.
- **Người 4 (Avatar & QA):** Hoàn thiện nút Push-to-Talk (xử lý mở khóa `AudioContext` trên iOS Safari), đóng gói thành component hoàn chỉnh ghép được vào khung màn hình dọc.
- **Mốc nghiệm thu cuối Tuần 2:** Quét QR trên điện thoại thật (qua HTTPS) đặt món bằng tay xong là đơn nhảy về màn hình Bếp; AI đặt được món qua Postman/Swagger.

### Tuần 3: Ghép toàn hệ thống
- **Người 1 (BE Core):** Thêm cơ chế Session Token theo bàn, giới hạn lượt gọi AI mỗi phiên (rate limit) và tự dọn giỏ hàng hết hạn.
- **Người 2 (AI Engineer):** Làm cơ chế tách câu TTS để giảm thời gian chờ, cache sẵn 10–15 câu chào/xác nhận hay dùng, xử lý lỗi khi khách nói không rõ.
- **Người 3 (FE Core):** Ghép component `<AvatarStage>` và `<PushToTalkButton>` của Người 4 vào trang Order; đồng bộ cập nhật giỏ hàng ngay khi AI trả kết quả.
- **Người 4 (Avatar & QA):** Kết nối trạng thái chạm menu với biểu cảm nhân vật (khách tự bấm chọn món -> nhân vật vẫn cười và hiện gợi ý món kèm). Sửa lỗi UI trên màn hình nhỏ. *(Đánh giá hiệu năng Live2D vào giữa Tuần 3 để quyết định giữ hay chuyển sang phương án dự phòng).*
- **Mốc nghiệm thu cuối Tuần 3:** Toàn bộ luồng Hybrid (chạm + nói + nhân vật cử động + giỏ hàng tự cập nhật + đẩy bếp) chạy mượt trên iPhone và Android thật qua HTTPS.

### Tuần 4: Tối ưu & Test quán thật
- **Người 1 (BE Core):** Tối ưu Docker, ghi log lỗi và theo dõi thời gian phản hồi thực tế; hỗ trợ sửa bug hệ thống.
- **Người 2 (AI Engineer):** Tinh chỉnh lại Prompt, bổ sung từ điển tên món/tiếng lóng hay nhận diện nhầm từ dữ liệu test thực tế.
- **Người 3 (FE Core):** Làm hiệu ứng tải trang mượt (hiện menu và ảnh tĩnh nhân vật trước, tải model động sau), hoàn thiện trang báo lỗi khi mất mạng.
- **Người 4 (Avatar & QA):** Mang điện thoại dùng 4G ra quán cafe có nhạc nền test 30 tình huống gọi món lắt léo (đổi ý, hủy món, nói nhanh, giọng vùng miền). Quay video demo.
- **Mốc nghiệm thu cuối Tuần 4:**
  - Tải trang trên 4G **dưới 3 giây**.
  - Độ trễ phản hồi giọng nói **dưới 2.5–3 giây**.
  - Xử lý ổn định trong môi trường có tiếng ồn quán cafe.

---

## 6. Quy Tắc Phối Hợp, Git Workflow & Quản Trị Rủi Ro

### 6.1. Quy trình Git & Monorepo
- Dùng chung **1 Git Repository** với 2 mảng code chính `/backend` (Người 1, 2) và `/frontend` (Người 3, 4), kèm `/infra`, `/docs`, `/qa`.
- **Chiến lược nhánh:**
  - `main`: Nhánh ổn định chỉ để chạy bản demo/release, **tuyệt đối không push thẳng**.
  - `dev`: Nhánh tích hợp chung. Mọi tính năng chỉ được merge vào `dev` qua **Pull Request** có ít nhất 1 thành viên khác review.
  - Nhánh cá nhân đặt tên rõ ràng theo mảng: `feat/be-...`, `feat/ai-...`, `feat/fe-...`, `feat/avatar-...`.

### 6.2. Lịch đồng bộ cố định
- **Bắt buộc test trên điện thoại thật từ cuối Tuần 2:** Do trình duyệt di động (đặc biệt là iOS Safari) chặn microphone trên HTTP thường và có cơ chế khóa `AudioContext` riêng, Người 1 phải dựng HTTPS staging sớm để Người 3 và Người 4 kiểm thử liên tục trên iPhone + Android thật.
- **2 buổi họp ngắn mỗi tuần:**
  - **Đầu tuần (15 phút):** Chốt đầu việc tuần, rà lại thay đổi ở các file `[SHARED]` nếu có.
  - **Tối Thứ Sáu (30 phút):** Merge code về `dev`, deploy lên HTTPS staging và cùng test 1 luồng End-to-End hoàn chỉnh trên điện thoại thật.

### 6.3. Bảng quản trị rủi ro & KPI nghiệm thu

| Rủi ro | Dấu hiệu nhận biết | Phương án xử lý tức thì |
| --- | --- | --- |
| Live2D nặng, giật trên Android yếu | FPS thấp, nóng máy, tải model > 5MB làm chậm trang | Kích hoạt phương án dự phòng giữa Tuần 3: dùng ảnh PNG/WebP đa biểu cảm + CSS animation hoặc Rive nhẹ. |
| iOS Safari chặn ghi âm hoặc không phát tiếng | Nhấn Push-to-Talk không thu được hoặc AI trả audio nhưng im lặng | Kiểm tra HTTPS hợp lệ, ép `audio/mp4`, mở khóa `AudioContext.resume()` ngay trong handler chạm đầu tiên. |
| AI nhận diện sai tên món tiếng Việt | Whisper nghe nhầm món đặc thù hoặc tiếng lóng vùng miền | Bổ sung từ khóa vào `prompt` của Groq Whisper và thêm biến thể vào bảng `menu_aliases` trong DB. |
| Độ trễ giọng nói vượt quá 3 giây | Khách phải đợi lâu sau khi thả nút nói | Kiểm tra log `meta` (`asr_ms`, `llm_ms`, `tts_ms`), bật tách câu EdgeTTS và mở rộng tập câu cache sẵn. |
| Rớt mạng hoặc tắt server AI giữa chừng | Endpoint `/api/v1/voice-order` lỗi 5xx / timeout | Hiện thông báo thân thiện, giữ nguyên trải nghiệm chạm tay đặt món để quán vẫn bán hàng bình thường. |
