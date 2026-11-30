# Implementation Plan: 008-public-website-info (PUB-01)

**Branch**: `008-public-website-info` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/008-public-website-info/spec.md`

## Summary

Xây dựng phân hệ Website Công Khai (`PUB-01`) tại điểm vào gốc `/` và các tuyến đường công khai (`/about`, `/services`, `/services/{slug}`, `/fleet`, `/warehouse`, `/process`, `/faq`, `/contact`, `/pages/{slug}`, `/requests/new`) cho khách truy cập chưa đăng nhập (`GST`). Toàn bộ nội dung công khai (công ty, 3 nhóm dịch vụ, xe/tải trọng tham khảo, kho trung chuyển, quy trình, FAQ, liên hệ) được lưu trữ tách biệt khỏi giao diện trong bảng `public_contents` với trạng thái xuất bản (`DRAFT`, `PUBLISHED`, `HIDDEN`), làm sạch HTML chống XSS (`NFR-12`), không làm lộ dữ liệu vận hành nội bộ (`BR-18`), và đồng bộ giao diện đáp ứng trên desktop `1366×768` và mobile `390 px` (`NFR-06`) theo BMW Precision Design DNA. Đồng thời cập nhật tuyến `/` từ `007-default-login-routing` để `/` phục vụ Trang chủ công khai kèm nút **"Đăng nhập nội bộ"** tới `/login`, giữ nguyên toàn bộ bảo vệ xác thực và `Cache-Control: no-store` cho `/dashboard` và các phân hệ nội bộ.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Starlette SessionMiddleware, Jinja2, Uvicorn, SQLAlchemy 2.x, Pydantic v2, Bootstrap 5.3, Bootstrap Icons 1.11+, GSAP 3.12

**Storage**: SQLite (`freight_dev.db`) với SQLAlchemy ORM (`public_contents` table)

**Testing**: pytest, pytest-asyncio, httpx (`TestClient`)

**Target Platform**: Web application (Desktop `1366×768` & Mobile `390 px` responsive)

**Project Type**: Web service (FastAPI SSR Jinja2 + REST/Contract-ready schemas)

**Performance Goals**: Phản hồi các trang công khai `< 150ms` ở điều kiện chuẩn, đáp ứng `NFR-04` (`p95 <= 2s` với 200 phiên công khai đồng thời)

**Constraints**:
- Tuân thủ kiến trúc phân tầng (Router → Service → Repository → Model).
- Chỉ hiển thị nội dung `PUBLISHED`; mọi truy cập trực tiếp `DRAFT`/`HIDDEN` trả `404` (`FR-003`).
- Làm sạch nội dung HTML bằng bộ lọc allowlist chuẩn ở tầng Service (`NFR-12`), không thêm phụ thuộc nặng ngoài `requirements.txt`.
- Không truy vấn hoặc để lộ dữ liệu vận hành nội bộ (`Truck`, `Driver`, `ResourceBooking`, `Trip`, `User`) trong response công khai (`BR-18`, `ORG-COM-001`).
- Giá hiển thị (nếu có) bắt buộc gắn nhãn giá tham khảo (`FR-004`).

**Scale/Scope**: Bổ sung 1 model (`PublicContent`), 1 repository, 1 service, 1 schema module, 1 public web router, bộ template `src/templates/public/` + `public_base.html`, cập nhật `src/web/dashboard.py`, `src/core/security.py`, `src/core/seed.py`, `src/main.py`, cập nhật test `/` ở `tests/integration/test_rbac.py` & `tests/unit/test_auth.py`, và thêm bộ test mới cho PUB-01.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc | Đánh giá (Pre-Design & Post-Design) | Trạng thái |
|------------|---------------------------------------|------------|
| **I. Layered Architecture** | Tách rõ `src/web/public.py` (Router) → `src/services/public_content_service.py` (Service/Sanitizer/Business guard) → `src/repositories/public_content_repo.py` (DAO) → `src/models/public_content.py` (ORM). Không có SQL hay nghiệp vụ trong Router/Template. | **PASS** |
| **II. State Machine Integrity** | Không can thiệp vào máy trạng thái đơn vận tải (`UNASSIGNED` → `COMPLETED`); áp dụng kiểm soát hiển thị nghiêm ngặt theo trạng thái xuất bản `DRAFT` / `PUBLISHED` / `HIDDEN`. | **PASS** |
| **III. Strict Concurrency** | PUB-01 là luồng đọc nội dung công khai và khởi tạo dữ liệu mẫu idempotent; không thực hiện giữ lịch xe/tài xế. | **PASS** |
| **IV. Automated Testing** | Bổ sung unit test (sanitize XSS, publish filter, DTO isolation) và integration test (tất cả trang công khai, 404 với DRAFT/HIDDEN, chọn sẵn dịch vụ `/requests/new`, `BR-18`, và cập nhật regression tests của `007`). | **PASS** |
| **V. Security & Observability** | Làm sạch HTML chống XSS (`NFR-12`), dùng Python `logging`, giữ nguyên `Cache-Control: no-store` cho `/dashboard`, `/logout`, `/admin/*`, `/trips*`, `/schedule*`. | **PASS** |
| **VI. BMW Design DNA** | Sử dụng `src/templates/public_base.html` kế thừa `theme.css` (`0px` border-radius, `#1c69d4`, `#1a2129`, Bootstrap Icons 1.11+, GSAP với `prefers-reduced-motion`). Layout công khai tách riêng thanh điều hướng nội bộ khỏi khách `GST` để bảo vệ `BR-18`. | **PASS** |

## Project Structure

### Documentation (this feature)

```text
specs/008-public-website-info/
├── spec.md                              # Đặc tả yêu cầu người dùng (PUB-01)
├── plan.md                              # Kế hoạch triển khai kỹ thuật (file này)
├── research.md                          # Khảo sát & quyết định kỹ thuật (Phase 0)
├── data-model.md                        # Mô hình dữ liệu PublicContent & DTO (Phase 1)
├── quickstart.md                        # Kịch bản kiểm chứng đầu-cuối (Phase 1)
├── contracts/
│   └── public-website-contract.yaml     # Hợp đồng các tuyến đường công khai (Phase 1)
└── checklists/
    └── requirements.md                  # Bảng kiểm tra chất lượng đặc tả
```

### Source Code (repository root)

```text
src/
├── core/
│   ├── security.py                      # Loại bỏ "/" khỏi danh sách ép no-store; giữ nguyên route nội bộ
│   └── seed.py                          # Thêm seed_public_contents() dữ liệu mẫu 3 dịch vụ + DRAFT/HIDDEN
├── models/
│   ├── __init__.py                      # Export PublicContent
│   └── public_content.py                # Model PublicContent, PageType, PublishStatus, ServiceCategory
├── schemas/
│   └── public_content.py                # Pydantic DTOs công khai (khóa kín trường nội bộ theo BR-18)
├── repositories/
│   └── public_content_repo.py           # Truy vấn theo slug/page_type, lọc PUBLISHED
├── services/
│   └── public_content_service.py        # Nghiệp vụ hiển thị, HTML sanitizer (NFR-12), fallback & metadata parser
├── web/
│   ├── dashboard.py                     # Gỡ @router.get("/") root_entry_view, giữ nguyên /dashboard
│   └── public.py                        # Các endpoint công khai PUB-01 (/, /about, /services, /fleet, ...)
├── templates/
│   ├── public_base.html                 # Layout chuẩn công khai (BMW Design DNA, không lộ menu nội bộ)
│   └── public/
│       ├── home.html                    # Trang chủ công khai (/)
│       ├── about.html                   # Giới thiệu công ty (/about)
│       ├── services.html                # Danh sách 3 dịch vụ (/services)
│       ├── service_detail.html          # Chi tiết dịch vụ + nút đặt yêu cầu (/services/{slug})
│       ├── fleet.html                   # Loại xe & tải trọng tham khảo (/fleet)
│       ├── warehouse.html               # Thông tin kho trung chuyển tham khảo (/warehouse)
│       ├── process.html                 # Quy trình phục vụ (/process)
│       ├── faq.html                     # Câu hỏi thường gặp (/faq)
│       ├── contact.html                 # Liên hệ trực tiếp (/contact)
│       ├── page.html                    # Trang nội dung công khai theo slug (/pages/{slug})
│       └── request_placeholder.html     # Trang giữ chỗ PUB-02 (/requests/new?service=...)
└── main.py                              # Đăng ký web_public_router

tests/
├── unit/
│   ├── test_auth.py                     # Cập nhật assertion GET / theo PUB-01; giữ test /login, /dashboard
│   └── test_public_content_service.py   # Unit test sanitize XSS, trạng thái xuất bản, giá tham khảo
└── integration/
    ├── test_rbac.py                     # Cập nhật GET / trả 200 công khai; giữ 303 /login cho route nội bộ
    └── test_public_website.py           # Integration test toàn bộ hành trình PUB-01 & BR-18 & NFR-06/12
```

**Structure Decision**: Giữ nguyên kiến trúc đơn thể phân tầng hiện có dưới `src/` và `tests/`, tách riêng layout công khai (`public_base.html`) dùng chung `src/static/css/theme.css` để không làm lộ điều hướng nghiệp vụ nội bộ của `base.html` cho khách `GST`.

## Complexity Tracking

*Không có vi phạm hay ngoại lệ nào so với Hiến pháp dự án.*
