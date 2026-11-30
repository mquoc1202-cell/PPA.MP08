# Implementation Plan: Public Service & Order Progress Lookup (PUB-04)

**Branch**: `011-public-progress-lookup` | **Date**: 2026-11-27 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/spec.md)  
**Input**: Feature specification from `specs/011-public-progress-lookup/spec.md`

## Summary

Xây dựng module **PUB-04 — Tra cứu tiến độ công khai** trên nền tảng `PUB-01`/`PUB-02`/`PUB-03` và dữ liệu vận hành `TRN-01..05` (`Trip`, `TripEvent`, `TripIssue`):
1. Mở rộng tối thiểu mô hình hiện có để hỗ trợ liên kết 1-1 `ServiceRequest.order_code` + `ServiceRequest.linked_trip_id` (`BR-05`) và hạn hiệu lực tùy chọn `RequestLookupToken.expires_at` (`NFR-03`), kèm bảng `lookup_attempt_logs` (`LookupAttemptLog`) đếm thử sai theo IP trong 15 phút.
2. Xây dựng tầng Repository & Service (`LookupAttemptRepository`, `ProgressLookupService`) xác thực cặp `lookup_code` (`REQ-...` hoặc `ORD-...`) + `lookup_token` qua hash SHA-256 constant-time (`LookupTokenService.verify_token`), trả **một thông báo chung duy nhất (`404`)** cho mọi lỗi (sai mã, sai token, bị thu hồi, hết hiệu lực), kích hoạt chặn tạm (`429`) sau 10 lần thất bại/IP trong 15 phút mà không ảnh hưởng các trang công khai khác (`NFR-03`), và lọc nghiêm ngặt toàn bộ dữ liệu theo allowlist `BR-18` / `POL-PUB-002`.
3. Cung cấp giao diện công khai `GET`/`POST /lookup` kế thừa `public_base.html` (`0px` radius BMW Design DNA, responsive `1366×768` & `390 px`), endpoint JSON `POST /api/v1/public/lookup`, điều hướng trên `public_base.html` & `request_receipt.html` (không đưa token lên URL, bật `Cache-Control: no-store`, không log token/hash), và bổ sung dữ liệu UAT đại diện trong `src/core/seed.py`.

## Technical Context

**Language/Version**: Python 3.11+ (tested on Python 3.13.15)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x ORM, Pydantic v2, Jinja2 Templates, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12  
**Storage**: SQLite (`SessionLocal`, parameterized ORM queries, auto-migration columns in `src/main.py` lifespan)  
**Testing**: pytest + FastAPI `TestClient` (`httpx`), `caplog` audit verification  
**Target Platform**: Web application (Desktop `1366×768` & Mobile `390 px`, timezone `Asia/Ho_Chi_Minh`)  
**Project Type**: Layered monolithic web application (`src/` + `tests/`)  
**Performance Goals**: Phản hồi tra cứu công khai < 2 giây (`NFR-04` / `SC-001`)  
**Constraints**: `BR-05`, `BR-17`, `BR-18`, `NFR-03` (10 thất bại/IP/15 phút, không lộ token trên URL/log), `NFR-06`, `NFR-08`, `NFR-12` (XSS sanitization)  
**Scale/Scope**: Website công khai cho khách `GST` + dữ liệu UAT đại diện cho 3 kịch bản tra cứu

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Compliance Strategy | Gate Status |
|-----------|---------------------|-------------|
| **I. Layered Architecture & Separation of Concerns** | Router (`src/web/public.py`, `src/api/v1/public_lookup.py`) chỉ validate Pydantic schema và gọi `ProgressLookupService`; truy vấn DB nằm trong `ServiceRequestRepository`, `LookupTokenRepository`, `LookupAttemptRepository`; không viết SQL/nghiệp vụ trong router hay Jinja2. | **PASS** (Pre & Post Design) |
| **II. State Machine Integrity & Immutable Audit Trail** | Không tự chế vị trí GPS hay nhảy cóc trạng thái; đọc trực tiếp chuỗi sự kiện `TripEvent` và trạng thái `TripIssue`/`ServiceRequest` đã ghi nhận; bảo toàn `LookupTokenAuditLog` hiện có (`BR-17`). | **PASS** (Pre & Post Design) |
| **III. Strict Concurrency & ACID Booking** | Không can thiệp vào luồng booking; ghi nhận `LookupAttemptLog` commit độc lập an toàn khi từ chối tra cứu. | **PASS** (Pre & Post Design) |
| **IV. Test-Driven Verification (TDD)** | Viết unit, contract và integration test cho: tra cứu `REQ-`/`ORD-` dùng chung token, cập nhật mốc mới, lọc nghiêm ngặt `BR-18` trên cả JSON & HTML, 4 trường hợp thất bại chung thông báo (`404`), ngưỡng 10 lần sai/IP/15p (`429`) không chặn trang công khai, XSS `NFR-12`, `no-store`, và log safety `NFR-08`. | **PASS** (Pre & Post Design) |
| **V. Security, Observability & Simplicity** | Không `print()`, dùng `logging` (không log token/hash/PII); token gửi qua body `POST` (không qua URL); `Cache-Control: no-store` cho `/lookup` & `/api/v1/public/lookup`; mở rộng tối thiểu bảng hiện có thay vì tạo microservice hay bảng trùng lặp. | **PASS** (Pre & Post Design) |
| **VI. Unified Precision UI/UX Design System** | Trang `src/templates/public/lookup.html` kế thừa `public_base.html` + `theme.css` (`0px` border-radius, `#1c69d4`, `#1a2129`, Bootstrap Icons 1.11+, GSAP `.gsap-reveal`), responsive không tràn ngang ở `1366×768` và `390 px` (`NFR-06`). | **PASS** (Pre & Post Design) |

## Project Structure

### Documentation (this feature)

```text
specs/011-public-progress-lookup/
├── spec.md                              # Feature specification (US1-US4, FR-001..FR-012, SC-001..SC-006)
├── checklists/requirements.md           # Specification quality checklist (16/16 pass)
├── plan.md                              # This file
├── research.md                          # Phase 0 architectural decisions
├── data-model.md                        # Schema extensions, LookupAttemptLog & BR-18 DTOs
├── quickstart.md                        # E2E validation scenarios
└── contracts/
    └── public-lookup-contract.yaml      # OpenAPI / SSR endpoint contract
```

### Source Code (repository root)

```text
src/
├── core/
│   ├── security.py                      # Apply no-store headers for /lookup and /api/v1/public/lookup
│   └── seed.py                          # Add idempotent UAT representative lookup profiles (PUB-04)
├── models/
│   ├── __init__.py                      # Export LookupAttemptLog
│   ├── service_request.py               # Add nullable UNIQUE order_code & linked_trip_id (BR-05)
│   ├── lookup_token.py                  # Add nullable expires_at (UTC) for expired-token validation
│   └── lookup_attempt.py                # New SQLAlchemy model LookupAttemptLog (NFR-03)
├── schemas/
│   └── progress_lookup.py               # PublicLookupRequest + strict BR-18 PublicProgressView DTOs
├── repositories/
│   ├── service_request_repo.py          # Add get_by_request_or_order_code() with Trip eager loading
│   └── lookup_attempt_repo.py           # New repository for counting/recording IP failure attempts
├── services/
│   └── progress_lookup_service.py       # ProgressLookupService (NFR-03 throttle, verify, BR-18 mapper)
├── api/v1/
│   ├── api_router.py                    # Register public_lookup_router
│   └── public_lookup.py                 # POST /api/v1/public/lookup (JSON API, 200/400/404/429)
├── web/
│   └── public.py                        # Add GET /lookup and POST /lookup (SSR)
├── main.py                              # Auto-migrate new columns + seed UAT data via seed_initial_data
└── templates/
    ├── public_base.html                 # Add "Tra Cứu Tiến Độ" nav link (/lookup)
    └── public/
        ├── request_receipt.html         # Add CTA button linking to /lookup (without token in URL)
        └── lookup.html                  # Public progress lookup screen + timeline + FAQ/POL-PUB-002 notes

tests/
├── conftest.py                          # Mount public_lookup_router if isolated app needs v1 router (already via api_router)
├── unit/
│   └── test_progress_lookup_service.py  # Unit tests: REQ/ORD lookup, milestones, BR-18, NFR-03, NFR-12, NFR-08
├── contract/
│   └── test_public_lookup_api.py        # Contract tests: POST /api/v1/public/lookup 200/400/404/422/429 & BR-18
└── integration/
    └── test_public_progress_lookup.py   # Integration tests: SSR /lookup, live Trip milestone updates, cooldown vs public pages
```

**Structure Decision**: Duy trì kiến trúc phân tầng monolithic hiện có (`src/models`, `src/schemas`, `src/repositories`, `src/services`, `src/api/v1`, `src/web`, `src/templates`, `tests/{unit,contract,integration}`). Mọi kiểm tra `NFR-03`, `NFR-12` và lọc `BR-18` được tập trung tại `ProgressLookupService` và `PublicProgressView`.

## Complexity Tracking

*Không có ngoại lệ hay vi phạm Hiến pháp cần giải trình — toàn bộ Gate đạt PASS.*
