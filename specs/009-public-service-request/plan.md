# Implementation Plan: 009-public-service-request (PUB-02)

**Branch**: `009-public-service-request` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/009-public-service-request/spec.md`

## Summary

Triển khai phân hệ tiếp nhận yêu cầu dịch vụ công khai (`PUB-02`) thay thế trang giữ chỗ `/requests/new` của `PUB-01`, cho phép khách hàng chưa đăng nhập (`GST`) gửi nhu cầu cho ba nhóm dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) với trường bắt buộc theo loại dịch vụ (`BR-02`, `BR-07`, `BR-10`), giải thích và bắt buộc xác nhận mục đích sử dụng dữ liệu (`POL-COM-001`), lưu duy nhất một `ServiceRequest` trạng thái `NEW` nguồn `WEBSITE` mà không tự tạo `Customer`/`Quote`/`ServiceOrder`/`ResourceBooking`. Hệ thống áp dụng khóa chống gửi trùng `submission_key` cho trường hợp mạng chậm, giới hạn tần suất **5 yêu cầu / IP trong 10 phút** (`NFR-12`), làm sạch đầu vào chống XSS/chuỗi quá dài (`NFR-12`), giữ lại toàn bộ dữ liệu hợp lệ khi báo lỗi từng trường và bảo vệ màn hình xác nhận qua session để không lộ mã yêu cầu qua URL.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Starlette SessionMiddleware, Jinja2, SQLAlchemy 2.x, Pydantic v2, Bootstrap 5.3, Bootstrap Icons 1.11+, GSAP 3.12

**Storage**: SQLite (`freight_dev.db`) với SQLAlchemy ORM (`service_requests`, `request_lot_lines`)

**Testing**: pytest, pytest-asyncio, httpx (`TestClient`)

**Target Platform**: Web application (Desktop `1366×768` & Mobile `390 px` responsive)

**Project Type**: Web service (FastAPI SSR Jinja2 + REST API `/api/v1/public/requests`)

**Performance Goals**: Xử lý tiếp nhận biểu mẫu `< 250ms` ở điều kiện chuẩn, đáp ứng `NFR-04` (`p95 <= 3s` cho thao tác ghi với 200 phiên công khai đồng thời)

**Constraints**:
- Tuân thủ kiến trúc phân tầng (Router → Service → Repository → Model).
- Mỗi lần gửi hợp lệ chỉ tạo `ServiceRequest` ở trạng thái `NEW`, nguồn `WEBSITE`; không tự tạo `Customer`, `Quote`, `ServiceOrder`, `ResourceBooking`, và không gộp khách hàng theo số điện thoại.
- Idempotency theo `submission_key` (gửi lặp cùng khóa trả về cùng kết quả; lỗi unique race-condition được xử lý an toàn ở Repository/Service).
- Rate limit `5` yêu cầu mới / IP / `10 phút` (`NFR-12`); lượt gửi lặp cùng `submission_key` đã tạo trước đó không tính là yêu cầu mới.
- Làm sạch đầu vào văn bản chống XSS/script và tuân thủ độ dài (`1–200` ký tự tên, `<= 2.000` ký tự ghi chú, chuẩn hóa điện thoại `+` và `8–15` chữ số).
- Không để lộ `client_ip` hay thông tin khách hàng khác ra phản hồi công khai (`BR-18`).

**Scale/Scope**: Bổ sung `src/models/service_request.py`, `src/schemas/service_request.py`, `src/repositories/service_request_repo.py`, `src/services/service_request_service.py`, cập nhật `src/web/public.py` + `src/api/v1/public_requests.py` + `src/api/v1/api_router.py`, thay `request_placeholder.html` bằng `request_form.html` & `request_receipt.html`, và viết bộ unit/integration/contract tests đầy đủ.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc | Đánh giá (Pre-Design & Post-Design) | Trạng thái |
|------------|---------------------------------------|------------|
| **I. Layered Architecture** | `src/web/public.py` & `src/api/v1/public_requests.py` (Router) → `src/services/service_request_service.py` (Validation, Sanitization, Rate-limit, Idempotency) → `src/repositories/service_request_repo.py` (DAO) → `src/models/service_request.py` (ORM). Không có SQL hay nghiệp vụ trong Router/Template. | **PASS** |
| **II. State Machine Integrity** | Khởi tạo `ServiceRequest` đúng trạng thái đầu `NEW` theo state machine `NEW -> CLARIFYING -> QUOTING -> CONFIRMED` (`00_Overall_SRS.pdf`), không bỏ qua bước để sinh đơn hay báo giá. | **PASS** |
| **III. Strict Concurrency** | Lưu `ServiceRequest` + `RequestLotLine` trong transaction nguyên tử; xử lý xung đột đồng thời trên `submission_key` (UNIQUE constraint) đảm bảo 2 request trùng khóa chỉ sinh 1 bản ghi. | **PASS** |
| **IV. Automated Testing** | Bổ sung unit test (validation theo 3 dịch vụ, chuẩn hóa SĐT, XSS sanitization, time window `Asia/Ho_Chi_Minh`) và integration/contract test (gửi hợp lệ 3 dịch vụ, bảo toàn input khi lỗi, idempotency double-submit, rate limit 5/IP/10 phút, `BR-18`). | **PASS** |
| **V. Security & Observability** | Rate limiting `NFR-12`, neutralize script/HTML, xác nhận lưu `consent_accepted`, dùng Python `logging`, không log dữ liệu cá nhân thừa, không lộ `request_code` qua URL công khai để tránh đoán mã. | **PASS** |
| **VI. BMW Design DNA** | `request_form.html` và `request_receipt.html` kế thừa `public_base.html` + `theme.css` (`0px` border-radius, `#1c69d4`, `#1a2129`, Bootstrap Icons 1.11+, GSAP tôn trọng `prefers-reduced-motion`, responsive `390 px` & `1366×768`). | **PASS** |

## Project Structure

### Documentation (this feature)

```text
specs/009-public-service-request/
├── spec.md                              # Đặc tả yêu cầu người dùng (PUB-02)
├── plan.md                              # Kế hoạch triển khai kỹ thuật (file này)
├── research.md                          # Khảo sát & quyết định kỹ thuật (Phase 0)
├── data-model.md                        # Mô hình dữ liệu ServiceRequest & RequestLotLine (Phase 1)
├── quickstart.md                        # Kịch bản kiểm chứng đầu-cuối (Phase 1)
├── contracts/
│   └── public-request-contract.yaml     # Hợp đồng route web & REST API tiếp nhận yêu cầu (Phase 1)
└── checklists/
    └── requirements.md                  # Bảng kiểm tra chất lượng đặc tả
```

### Source Code (repository root)

```text
src/
├── core/
│   └── exceptions.py                    # Bổ sung RateLimitExceededError (HTTP 429) nếu cần handler chuẩn
├── models/
│   ├── __init__.py                      # Export ServiceRequest, RequestLotLine, RequestSource, ServiceRequestStatus
│   └── service_request.py               # Model ServiceRequest, RequestLotLine và các Enum trạng thái/nguồn
├── schemas/
│   └── service_request.py               # Pydantic v2 validation theo 3 loại dịch vụ + DTO xác nhận BR-18
├── repositories/
│   └── service_request_repo.py          # DAO kiểm tra submission_key, đếm request gần nhất theo IP, lưu nguyên tử
├── services/
│   └── service_request_service.py       # Nghiệp vụ chuẩn hóa SĐT, lọc XSS, kiểm tra mốc thời gian HCM, rate limit, tạo mã REQ-*
├── api/v1/
│   ├── api_router.py                    # Mount public_requests router
│   └── public_requests.py               # REST endpoint POST /api/v1/public/requests
├── web/
│   └── public.py                        # Nâng cấp GET/POST /requests/new và GET /requests/confirmation
└── templates/public/
    ├── request_form.html                # Biểu mẫu động 3 dịch vụ + dòng hàng kho + xác nhận sử dụng dữ liệu
    └── request_receipt.html             # Màn hình xác nhận tiếp nhận (mã REQ-*, tóm tắt, lưu ý chưa chốt giá/xe)

tests/
├── unit/
│   └── test_service_request_service.py  # Unit test validate SĐT, thời gian, lot lines, XSS, idempotency, rate limit
├── integration/
│   └── test_public_service_request.py   # Integration test SSR GET/POST /requests/new, bảo toàn form lỗi, PRG confirmation
└── contract/
    └── test_public_request_api.py       # Contract test POST /api/v1/public/requests (201, 400, 429, idempotency)
```

**Structure Decision**: Tận dụng trọn vẹn khung `public_base.html` và `src/web/public.py` từ `008-public-website-info`, bổ sung lớp `ServiceRequest` hoàn toàn tách biệt khỏi `Customer`/`Truck`/`Driver`/`ResourceBooking`/`Trip` để đảm bảo đúng ranh giới nghiệp vụ của PUB-02.

## Complexity Tracking

*Không có vi phạm hay ngoại lệ nào so với Hiến pháp dự án.*
