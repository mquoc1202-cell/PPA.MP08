# Implementation Plan: 007-default-login-routing

**Branch**: `007-default-login-routing` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/007-default-login-routing/spec.md`

## Summary

Tách biệt điểm truy cập gốc (`/`) khỏi màn hình điều khiển vận hành (`/dashboard`), xây dựng bộ định tuyến chuyên biệt kiểm tra phiên người dùng: chuyển hướng người dùng chưa đăng nhập về thẳng `/login` và người dùng đã đăng nhập về `/dashboard`. Đồng thời, bổ sung cảnh báo phiên trực quan trên màn hình đăng nhập và gắn chỉ thị `Cache-Control: no-cache, no-store` trên các trang SSR nhạy cảm để ngăn lộ dữ liệu điều phối khi đăng xuất.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Starlette SessionMiddleware, Jinja2, Uvicorn, SQLAlchemy, Pydantic v2, bcrypt

**Storage**: SQLite (`freight_dev.db`)

**Testing**: pytest, pytest-asyncio, httpx (TestClient)

**Target Platform**: Web application (Desktop/Mobile responsive)

**Project Type**: Web service (FastAPI SSR + REST API)

**Performance Goals**: Chuyển hướng gốc (`/` -> `/login`) hoàn tất trong < 50ms, thời gian tải trang < 100ms

**Constraints**: Tuân thủ triệt để Session-based Cookie Authentication (HTTP-Only, SameSite=Lax), bảo vệ Cache-Control chống rò rỉ dữ liệu sau đăng xuất, chuẩn hóa UI theo BMW Design DNA (0px border-radius)

**Scale/Scope**: Tối ưu hóa định tuyến web (`src/web/`), tinh chỉnh giao diện Jinja2 (`src/templates/auth/login.html`), bổ sung middleware/headers bảo vệ bộ nhớ đệm, mở rộng test suite `tests/integration/test_rbac.py` và `tests/unit/test_auth.py`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc | Đánh giá | Trạng thái |
|------------|----------|------------|
| **I. Layered Architecture** | Định tuyến nằm hoàn toàn tại tầng Web Router (`src/web/`), không lẫn logic nghiệp vụ tính toán hay SQL vào controller. | **PASS** |
| **II. State Machine Integrity** | Không can thiệp vào máy trạng thái đơn hàng (`UNASSIGNED` -> `COMPLETED`). | **PASS** |
| **III. Strict Concurrency** | Không ảnh hưởng đến khóa tài nguyên xe/tài xế. | **PASS** |
| **IV. Automated Testing** | Bổ sung test tự động kiểm tra chuyển hướng `/` (chưa xác thực và đã xác thực), kiểm tra cache-control header. | **PASS** |
| **V. Security & Observability** | Giữ nguyên signed cookie bảo mật, bổ sung `Cache-Control: no-store`, ghi log qua `logger`. | **PASS** |
| **VI. BMW Design DNA** | Banner thông tin phiên trên trang đăng nhập và trạng thái navbar giữ nguyên phong cách công nghiệp chính xác (0px border-radius, luminous palette). | **PASS** |

## Project Structure

### Documentation (this feature)

```text
specs/007-default-login-routing/
├── spec.md                     # Đặc tả yêu cầu người dùng
├── plan.md                     # Kế hoạch triển khai kỹ thuật
├── research.md                 # Khảo sát & quyết định kiến trúc
├── data-model.md               # Mô hình dữ liệu & máy trạng thái điều hướng
├── quickstart.md               # Hướng dẫn kiểm chứng tự động và thủ công
├── contracts/
│   └── root-routing-contract.yaml # Hợp đồng API / HTTP Redirect
└── checklists/
    └── requirements.md         # Bảng kiểm tra chất lượng đặc tả
```

### Source Code (repository root)

```text
src/
├── web/
│   ├── dashboard.py            # Tách riêng @router.get("/") thành root_entry_view
│   └── auth.py                 # Tinh chỉnh /login hỗ trợ hiển thị phiên đang hoạt động
├── templates/
│   ├── auth/
│   │   └── login.html          # Bổ sung active session badge & quick switch
│   └── layout/
│       └── base.html           # Kiểm tra hiển thị identity pill & nút Đăng xuất
└── main.py                     # Đảm bảo middleware cache-control cho authenticated routes

tests/
├── unit/
│   └── test_auth.py            # Unit test xác thực và phiên làm việc
└── integration/
    └── test_rbac.py            # Integration test chuyển hướng root và cache headers
```

**Structure Decision**: Giữ nguyên kiến trúc phân tầng chuẩn của dự án (FastAPI Router -> Jinja2 Template Response). Không tạo thêm package mới ngoài phạm vi.

## Complexity Tracking

*Không có vi phạm hay ngoại lệ nào so với Hiến pháp.*
