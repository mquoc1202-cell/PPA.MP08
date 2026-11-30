# Implementation Plan: RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)

**Branch**: `026-rental-record-completion` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/spec.md)

**Input**: Feature specification from `/specs/026-rental-record-completion/spec.md`

## Summary

Triển khai bước kết thúc vòng đời cho thuê xe **RNT-05 (`RETURNED -> COMPLETED`)** trên nền tảng phân hệ `RNT-01`..`RNT-04`:
1. Kiểm tra chặt điều kiện tiên quyết (`RETURNED`, đủ cả hai biên bản & bằng chứng `RNT-03`/`RNT-04` theo `TPL-RNT-001`, và `0` phụ phí `PENDING` theo `SAL-08`/`BR-16`), cập nhật nguyên tử hồ sơ thuê + đơn thuê `ServiceOrder` sang `COMPLETED` dưới `_RESERVATION_LOCK` + khóa lạc quan `version` + `completion_idempotency_key` (`NFR-05`), đồng thời **giữ nguyên số dư thanh toán thực tế** (không ép `PAID`).
2. Hiển thị đối soát chi tiết các khoản phụ phí `SAL-08` (`APPROVED` tăng tổng phải thu, `REJECTED` không tăng) và khối tóm tắt thanh toán **chỉ đọc** (`PAY-01`/`PAY-02`).
3. Khóa bất biến toàn bộ hồ sơ và biên bản gốc sau khi `COMPLETED`; bổ sung quy trình **chứng từ bổ sung xử lý ngoại lệ** (`RentalCompletionException`: `DSP`/`SAL` lập `PENDING`, `MGR` phê duyệt/từ chối kèm bằng chứng `NFR-07`, nhật ký `BR-17`), và phản ánh mốc `RENTAL_COMPLETED` an toàn lên cổng tra cứu công khai `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.13 / 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12 (`src/static/css/theme.css`)

**Storage**: SQLite (`freight.db` dev / in-memory hoặc tmp SQLite test, auto-migration cột mới tại `src/main.py`) + local filesystem uploads (`RENTAL_EVIDENCE_UPLOAD_DIR`, chuẩn `NFR-07 <= 5MB`)

**Testing**: `pytest` + FastAPI `TestClient` (`httpx`) — unit (`tests/unit/`), contract (`tests/contract/`), integration SSR + E2E (`tests/integration/`)

**Target Platform**: Linux / Windows Web Server (Uvicorn)

**Project Type**: Layered Full-Stack Web Application (REST JSON API `/api/v1/*` + SSR Jinja2 Web Routers)

**Performance Goals**: `< 2s` thời gian phản hồi người dùng khi chốt hoàn tất, hiển thị đối soát và đồng bộ sang đơn thuê / `PUB-04`; chống gửi lặp & cạnh tranh 100% ở mức khóa ứng dụng + DB

**Constraints**: Tuân thủ nghiêm Hiến pháp dự án v1.2.1 & `AGENTS.md`: zero `print()`, tuyệt đối `0px` border-radius trên UI, tách tầng Router -> Service -> Repository -> DB, không xóa/mở lại dữ liệu lịch sử sau `COMPLETED`, cách ly `BR-18` trên `PUB-04`

**Scale/Scope**: Mở rộng phân hệ `RNT` (1 bảng ngoại lệ mới + 1 bảng audit ngoại lệ + 5 cột hoàn tất trên `rental_records`, 4 endpoint API mới/mở rộng, 3 route SSR mới/mở rộng, cập nhật `detail.html`, `list.html` và `progress_lookup_service.py`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture**: **PASS** — Router (`src/api/v1/rentals.py`, `src/web/rentals.py`) chỉ validate Pydantic/Multipart và gọi `RentalReservationService`; mọi truy vấn DB nằm trong `RentalRepository`; không SQL/logic nghiệp vụ trong Router hay Template.
- **II. State Machine Integrity & Immutable Audit Trail**: **PASS** — Chỉ `RETURNED -> COMPLETED` hợp lệ khi đủ 2 biên bản + 0 phụ phí `PENDING`; cấm tuyệt đối mở lại `COMPLETED` hay sửa biên bản `RNT-03`/`RNT-04`; ghi nhận `RentalAuditLog(COMPLETED)` và `RentalCompletionExceptionAuditLog` bất biến.
- **III. Strict Concurrency & ACID Booking**: **PASS** — Dùng `_RESERVATION_LOCK` + `UPDATE ... WHERE status='RETURNED' AND version=expected_version` và `UPDATE ... WHERE status='PENDING' AND version=expected_version` cho chứng từ ngoại lệ + idempotency replay (`NFR-05`).
- **IV. Test-Driven Verification (TDD)**: **PASS** — Kế hoạch kiểm thử đủ 3 lớp (`unit`, `contract`, `integration`) bao phủ US1, US2, US3, concurrent race (`ThreadPoolExecutor`), RBAC matrix (`DSP`/`SAL`/`MGR`/`WHS`/`FIN`/`ADM`/anon), và `PUB-04` `BR-18`.
- **V. Security, Observability & Simplicity**: **PASS** — Dùng `get_logger(...)`, `NFR-07` file validation, `NFR-12` XSS sanitization, tái sử dụng `RentalReservationService` & `SurchargeService` không tạo microservice thừa.
- **VI. Unified Precision UI/UX Design System**: **PASS** — Kế thừa `base.html`, `theme.css`, tuyệt đối `0px` (`rounded-0`), Bootstrap Icons `bi-*`, bảng có `thead class="table-light"` & empty state `bi-inbox`.

*(Re-check Post-Phase 1 Design: Toàn bộ thiết kế `data-model.md`, `contracts/rentals-completion-api.md` và `quickstart.md` đáp ứng 6/6 nguyên tắc Hiến pháp, không có ngoại lệ phải giải trình.)*

## Project Structure

### Documentation (this feature)

```text
specs/026-rental-record-completion/
├── spec.md                              # Đặc tả nghiệp vụ RNT-05
├── checklists/requirements.md           # Checklist chất lượng đặc tả (16/16)
├── plan.md                              # Tài liệu này (/speckit-plan)
├── research.md                          # Phase 0 research & decisions
├── data-model.md                        # Phase 1 entities, schemas & state machine
├── quickstart.md                        # Phase 1 end-to-end validation scenarios
├── contracts/
│   └── rentals-completion-api.md        # Phase 1 JSON API, SSR & PUB-04 contracts
└── tasks.md                             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/
├── main.py                              # Auto-migrate 5 cột hoàn tất trên rental_records
├── models/
│   ├── __init__.py                      # Export RentalCompletionException* models
│   ├── rental_record.py                 # Thêm 5 cột hoàn tất & relationship completion_exceptions
│   └── rental_completion_exception.py   # [NEW] Model RentalCompletionException & AuditLog
├── schemas/
│   └── rental.py                        # RentalCompleteRequest, CompletionException DTOs, Surcharge/Payment RO summary
├── repositories/
│   └── rental_repo.py                   # Atomic confirm_completion_with_version_lock, completion exceptions CRUD/audit
├── services/
│   ├── rental_reservation_service.py    # confirm_completion, create_completion_exception, review_completion_exception, surcharge/payment RO, guards
│   └── progress_lookup_service.py       # PUB-04 RENTAL_COMPLETED milestone & status projection (BR-18)
├── api/v1/
│   └── rentals.py                       # POST /complete, POST /completion-exceptions, POST .../decision, GET .../evidence
├── web/
│   └── rentals.py                       # SSR detail extensions, POST /complete, POST /completion-exceptions, POST .../decision
└── templates/rentals/
    └── detail.html                      # #rnt05-completion-section: Surcharge/Payment RO, Complete form/banner, Exception amendment panel

tests/
├── unit/test_rental_completion_service.py         # [NEW] US1/US2/US3 unit + ThreadPoolExecutor concurrency
├── contract/test_rental_completion_api.py         # [NEW] API contracts, 400/409, download, full RBAC matrix
└── integration/test_rental_completion_workflow.py # [NEW] SSR workflows, form retention, E2E-02, PUB-04 BR-18
```

**Structure Decision**: Tiếp tục dùng kiến trúc phân tầng chuẩn của toàn bộ phân hệ thuê xe (`RNT-01`..`RNT-04`) tại `src/` và `tests/`, tách model chứng từ bổ sung ngoại lệ vào `src/models/rental_completion_exception.py` để giữ cấu trúc sạch, rõ ranh giới trước và sau `COMPLETED`.

## Complexity Tracking

Không có vi phạm Hiến pháp dự án nào cần ngoại lệ.
