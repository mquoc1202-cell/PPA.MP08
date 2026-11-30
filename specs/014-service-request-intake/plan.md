# Implementation Plan: Sales Service Request Intake & Clarification (SAL-02)

**Branch**: `014-service-request-intake` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/spec.md)  
**Input**: Feature specification from `specs/014-service-request-intake/spec.md`

## Summary

Xây dựng module **SAL-02 — Tiếp nhận và làm rõ yêu cầu dịch vụ** nối trực tiếp giữa Website Công Khai (`PUB-02`/`PUB-03`) và Quản lý Khách hàng (`SAL-01`):
1. Mở rộng `ServiceRequest` thêm `assigned_user_id`, `linked_from_request_id` (`BR-02`), `closed_reason` (`CLOSED_LOST`), `version` (optimistic locking), mở rộng `LookupTokenAuditLog.verification_method` (`NFR-03`), và thêm hai thực thể bất biến mới: `ServiceRequestClarification` (`TPL-SAL-002`) và `ServiceRequestAuditLog` (`BR-17`).
2. Xây dựng `ServiceRequestIntakeService` kế thừa bộ chuẩn hóa/validate của `ServiceRequestService` cho luồng `INTERNAL`, thực thi nghiêm ngặt máy trạng thái SRS Mục 4.1 (`NEW -> CLARIFYING <-> QUOTING -> CONFIRMED` và `CLOSED_LOST` kèm lý do), kiểm tra gắn `Customer` `ACTIVE` & đủ thông tin trước khi sang `QUOTING`, kiểm soát `version` đồng thời, và tích hợp cấp lại token bắt buộc xác minh thủ công (`verification_method` + `reason`).
3. Cung cấp bộ giao diện `/sales/requests*` (hộp yêu cầu tập trung lọc/tìm kiếm/phân trang, tạo `INTERNAL`, màn hình chi tiết tách rõ gốc website vs làm rõ bổ sung, gắn khách hàng, đổi trạng thái, cấp lại token 1 lần, bảng audit `BR-17` theo `Asia/Ho_Chi_Minh`, read-only với `MGR`) và API `/api/v1/sales/intake/requests*` (`SAL` ghi, `SAL`+`MGR` đọc, `DSP`/`ADM` bị chặn `403`).

## Technical Context

**Language/Version**: Python 3.11+ (tested on Python 3.13.15)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x ORM, Pydantic v2, Jinja2 Templates, Bootstrap 5 + Bootstrap Icons 1.11+  
**Storage**: SQLite (`SessionLocal`, parameterized ORM queries, atomic audit logging, optimistic version check, auto-migration in `src/main.py`)  
**Testing**: pytest + FastAPI `TestClient` (`httpx`), `caplog` verification  
**Target Platform**: Web application (Internal Sales Desktop `1366×768`, timezone `Asia/Ho_Chi_Minh`)  
**Project Type**: Layered monolithic web application (`src/` + `tests/`)  
**Performance Goals**: Hộp yêu cầu & chi tiết phản hồi < 2 giây (`NFR-04`, `NFR-06`)  
**Constraints**: `BR-01`, `BR-02`, `BR-10`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-03`, `NFR-06`, `NFR-08`, `NFR-12`, SRS Mục 4.1  
**Scale/Scope**: Hỗ trợ đồng bộ `WEBSITE` & `INTERNAL`, 3 nhóm dịch vụ, và vòng đời tiền báo giá

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Compliance Strategy | Gate Status |
|-----------|---------------------|-------------|
| **I. Layered Architecture & Separation of Concerns** | Routers (`src/web/sales_requests_intake.py`, `src/api/v1/sales_intake.py`) chỉ validate input và gọi `ServiceRequestIntakeService`; truy vấn DB nằm trong Repository (`ServiceRequestRepository`, `ServiceRequestAuditRepository`); không viết SQL/nghiệp vụ trong router hay Jinja2. | **PASS** (Pre & Post Design) |
| **II. State Machine Integrity & Immutable Audit Trail** | Thi hành chặt máy trạng thái SRS Mục 4.1 (cấm nhảy cóc và cấm hạ cấp `CONFIRMED`); bảo toàn bản gốc `WEBSITE` và bản ghi `CLOSED_LOST` (`BR-16`); ghi đồng thời `ServiceRequestClarification` & `ServiceRequestAuditLog` (`BR-17`). | **PASS** (Pre & Post Design) |
| **III. Strict Concurrency & ACID Booking** | Thực thi optimistic version lock (`WHERE id = :id AND version = :expected_version`) khi gắn khách hàng, thêm làm rõ, và đổi trạng thái để tránh ghi đè đồng thời (`409 CONCURRENCY_CONFLICT`). | **PASS** (Pre & Post Design) |
| **IV. Test-Driven Verification (TDD)** | Viết unit, contract và integration test cho: hộp yêu cầu `WEBSITE`+`INTERNAL`, tạo `INTERNAL` 3 dịch vụ, bảo toàn gốc `WEBSITE`, chặn `QUOTING` khi chưa có KH `ACTIVE`/đủ thông tin, máy trạng thái SRS 4.1, cấp lại token xác minh thủ công + `NFR-08` log safety, RBAC (`SAL` vs `MGR` read-only vs `DSP`/`ADM`), và `BR-18` cô lập `PUB-04`. | **PASS** (Pre & Post Design) |
| **V. Security, Observability & Simplicity** | Không `print()`, dùng `logging` (zero token/hash in logs); token cấp lại chỉ hiển thị 1 lần qua signed session hoặc JSON response với `Cache-Control: no-store`; tái sử dụng `ServiceRequestService` & `LookupTokenService`. | **PASS** (Pre & Post Design) |
| **VI. Unified Precision UI/UX Design System** | Templates `src/templates/sales/requests/*` kế thừa `base.html` (`0px` radius, `theme.css`, Bootstrap Icons 1.11+, `thead.table-light`, empty state `bi-inbox`, modal đóng `CLOSED_LOST` bắt buộc lý do, read-only cho `MGR`). | **PASS** (Pre & Post Design) |

## Project Structure

### Documentation (this feature)

```text
specs/014-service-request-intake/
├── spec.md                              # Feature specification (US1-US4, FR-001..FR-012, SC-001..SC-005)
├── checklists/requirements.md           # Quality checklist (16/16 pass)
├── plan.md                              # This file
├── research.md                          # Phase 0 architectural decisions
├── data-model.md                        # Schema extensions, clarifications, audit & DTOs
├── quickstart.md                        # E2E validation scenarios
└── contracts/
    └── sales-intake-contract.yaml       # SSR & JSON API contract (SAL write / MGR read)
```

### Source Code (repository root)

```text
src/
├── core/
│   └── seed.py                          # Ensure existing/demo requests compatible (optional demo intake seed)
├── models/
│   ├── __init__.py                      # Export ServiceRequestClarification, ServiceRequestAuditLog, AuditAction
│   ├── lookup_token.py                  # Add nullable verification_method on LookupTokenAuditLog (NFR-03)
│   ├── service_request.py               # Add assigned_user_id, linked_from_request_id, closed_reason, version
│   ├── service_request_clarification.py # ServiceRequestClarification (TPL-SAL-002)
│   └── service_request_audit.py         # ServiceRequestAuditLog (BR-17)
├── schemas/
│   ├── lookup_token.py                  # Keep PUB-03 compatible; add optional verification_method
│   └── sales_request.py                 # InternalServiceRequestCreate, AttachCustomerRequest, Clarification, Status, Detail
├── repositories/
│   ├── lookup_token_repo.py             # Support verification_method in audit log creation
│   ├── service_request_repo.py          # Inbox filter/paginate, detail joinedload, update_with_version_lock
│   └── service_request_audit_repo.py    # Append & list clarification and audit entries
├── services/
│   ├── lookup_token_service.py          # Accept verification_method when reissuing/revoking
│   └── sales_intake_service.py          # ServiceRequestIntakeService: INTERNAL create, attach customer, clarify, SRS 4.1 state machine, token reissue
├── api/v1/
│   ├── api_router.py                    # Register sales_intake_router
│   └── sales_intake.py                  # REST /api/v1/sales/intake/requests* (SAL write, SAL+MGR read)
├── web/
│   └── sales_requests_intake.py         # SSR /sales/requests* (mount after sales_tokens so /token matches first)
├── main.py                              # Auto-migrate new columns + mount web_sales_intake_router
└── templates/
    ├── base.html                        # Add "Hộp Yêu Cầu" (/sales/requests) link for SAL & MGR
    └── sales/
        └── requests/
            ├── inbox.html               # Unified WEBSITE & INTERNAL inbox with filters & pagination
            ├── create.html              # Internal 3-service intake form preserving inputs on 400
            └── detail.html              # Original vs Clarifications, Customer attach, SRS 4.1 status, Verified token reissue, BR-17 audit

tests/
├── conftest.py                          # Mount web_sales_intake_router cleanly after web_sales_tokens_router
├── unit/
│   └── test_sales_intake_service.py     # Unit tests: state machine SRS 4.1, original preserved, QUOTING guard, version lock, verified token reissue
├── contract/
│   └── test_sales_intake_api.py         # Contract tests: SAL vs MGR read-only vs DSP/ADM/401, endpoints 200/201/400/409
└── integration/
    └── test_sales_intake_workflow.py    # E2E SSR flow: inbox, INTERNAL create, clarify without overwrite, verified token reissue + PUB-04 BR-18 check
```

**Structure Decision**: Tái sử dụng tối đa logic chuẩn hóa SĐT / dịch vụ / `NFR-12` từ `ServiceRequestService`, khóa `Customer.status == 'ACTIVE'` từ `CustomerService` (`SAL-01`), và cấp/thu hồi token SHA-256 192-bit từ `LookupTokenService` (`PUB-03`), giữ 100% tương thích ngược với tất cả module đã nghiệm thu.

## Complexity Tracking

*Không có ngoại lệ hay vi phạm Hiến pháp — toàn bộ Gate đạt PASS.*
