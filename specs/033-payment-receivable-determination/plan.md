# Implementation Plan: PAY-01 — Xác định khoản phải thu (Payment Receivable Determination)

**Branch**: `033-payment-receivable-determination` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/033-payment-receivable-determination/spec.md`

---

## Summary

PAY-01 thiết lập phân hệ Tài chính xác định khoản phải thu chuẩn theo từng đơn dịch vụ (`BR-03`, `BR-06`, `BR-13`..`BR-17`, `NEG-16`). Hệ thống tái sử dụng phép tính phải thu nguyên VND từ `ServiceOrderService` (`giá báo giá đã chốt + phụ phí APPROVED`), hiển thị tách biệt báo giá nháp/không hiệu lực và phụ phí `PENDING`/`REJECTED` ở vùng tham khảo loại trừ, chặn hoàn toàn việc `FIN` chỉnh sửa giá báo giá hay phụ phí nguồn, loại bỏ đơn `CANCELLED` khỏi danh sách cần thu mặc định (hiển thị `0 đồng` & `NOT_APPLICABLE` nhưng bảo toàn giá gốc lịch sử), hỗ trợ hồ sơ nghĩa vụ tài chính ngoại lệ do `FIN` phê duyệt cho đơn `CANCELLED`, cung cấp góc nhìn phối hợp tối giản theo phạm vi dịch vụ cho `DSP`/`WHS` và bảo vệ nghiêm ngặt dữ liệu công khai `PUB-04` (`BR-18`).

---

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM/Core, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+, GSAP 3.12, starlette SessionMiddleware, pytest, httpx

**Storage**: SQLite (`Base.metadata.create_all` + auto-migration trong `src/main.py`)

**Testing**: pytest (`tests/unit/`, `tests/contract/`, `tests/integration/`)

**Target Platform**: Linux / Windows Server (Web SSR + REST JSON API)

**Project Type**: Single web service project (`src/` + `tests/`)

**Performance Goals**: p95 < 250 ms cho truy vấn danh sách/chi tiết khoản phải thu phân trang (15 bản ghi/trang)

**Constraints**:
- Tuân thủ kiến trúc phân tầng Router → Service → Repository → Model (`AGENTS.md`, Constitution I)
- Không `print()`, dùng `logging` chuẩn (`src.core.logging.get_logger`)
- Không SQL trong Router/Service; kiểm soát đồng thời & idempotency cho hồ sơ ngoại lệ (`NFR-05`)
- Không JWT; session cookie HTTP-Only, phân quyền server-side (`NFR-01`)
- Giao diện 0px border-radius (`rounded-0`), màu tokens (`#1a2129`, `#1c69d4`, `#22c55e`, `#f59e0b`, `#dc2626`), Bootstrap Icons & GSAP `power2.out` (Constitution VI)

**Scale/Scope**: Bổ sung 1 model + audit enum mới, 1 repo, 1 schema module, 1 service, 1 API router, 1 Web SSR router, 3 Jinja2 templates + cập nhật navbar `base.html`, và ~25–30 test cases mới.

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|---|---|---|
| **I. Layered Architecture** | ✅ PASS | API/Web routers chỉ validate Pydantic & gọi `ReceivableService`; SQL qua `ReceivableRepository` |
| **II. State Machine Integrity** | ✅ PASS | Không tự đổi trạng thái vận hành hay thanh toán khi hoàn tất dịch vụ (`BR-06`); đơn `CANCELLED` không mở lại |
| **III. Strict Concurrency & ACID** | ✅ PASS | `threading.Lock` + transaction commit/rollback + `idempotency_key` khi tạo nghĩa vụ ngoại lệ |
| **IV. TDD** | ✅ PASS | Viết unit/contract/integration tests trước → RED → implement → GREEN |
| **V. Security & Simplicity** | ✅ PASS | Re-use `_compute_financial_summary()` tránh duplicate công thức; NFR-01 RBAC & NFR-12 XSS clean |
| **VI. UI/UX Design System** | ✅ PASS | Kế thừa `base.html`, `rounded-0`, `#1a2129` header, `#1c69d4` action, GSAP stagger, empty states |

---

## Project Structure

### Documentation (this feature)

```text
specs/033-payment-receivable-determination/
├── plan.md              ✅ This file
├── research.md          ✅ Phase 0 research
├── data-model.md        ✅ Phase 1 DB & Pydantic schemas
├── quickstart.md        ✅ Phase 1 validation scenarios
├── contracts/
│   └── payment-receivables-api.md  ✅ Phase 1 API & SSR contracts
└── tasks.md             🔜 Phase 2 (/speckit-tasks)
```

### Source Code (files to create/modify)

```text
src/
├── models/
│   ├── payment_exception.py        CREATE — CancellationFinancialException model
│   ├── service_order.py            MODIFY — add FINANCE_EXCEPTION_APPROVED to ServiceOrderAuditAction & CheckConstraint
│   └── __init__.py                 MODIFY — export CancellationFinancialException
│
├── schemas/
│   └── payment_receivable.py       CREATE — DTOs & CreateCancellationExceptionRequest
│
├── repositories/
│   └── receivable_repo.py          CREATE — ReceivableRepository (filtered orders, quotes map, exceptions, audit)
│
├── services/
│   └── receivable_service.py       CREATE — ReceivableService (list, detail, coordination, create_exception)
│
├── api/v1/
│   ├── finance_receivables.py      CREATE — REST JSON endpoints (/api/v1/finance/receivables...)
│   └── api_router.py               MODIFY — include finance_receivables router
│
├── web/
│   └── finance_receivables.py      CREATE — SSR routes (/finance/receivables..., /finance/coordination/...)
│
├── templates/
│   ├── base.html                   MODIFY — add "Khoản Phải Thu" nav link for FIN/SAL/MGR
│   └── finance/receivables/
│       ├── list.html               CREATE — danh sách công nợ phải thu + bộ lọc + KPI tổng hợp
│       ├── detail.html             CREATE — chi tiết cấu phần phải thu + nguồn loại trừ + form ngoại lệ đơn hủy
│       └── coordination.html       CREATE — màn hình phối hợp tối giản cho DSP/WHS
│
└── main.py                         MODIFY — include web router + SQLite auto-migration

tests/
├── conftest.py                     MODIFY — register web_finance_receivables_router in test_app
├── unit/
│   └── test_payment_receivable_service.py     CREATE — PAY-01 unit tests
├── contract/
│   └── test_payment_receivable_api.py         CREATE — PAY-01 API & RBAC contract tests
└── integration/
    └── test_payment_receivable_workflow.py    CREATE — PAY-01 E2E SSR & PUB-04 isolation tests
```

**Structure Decision**: Single-project layout (`src/` + `tests/`), tách riêng phân hệ tài chính `/finance/receivables` khỏi `/sales/orders` nhưng tái sử dụng logic tính toán chuẩn `BR-13` từ `ServiceOrderService` để bảo toàn nguyên tắc DRY.

---

## Implementation Phases

### Phase 0 ✅ — Research ([research.md](./research.md))
- Rà soát `ServiceOrderService._compute_financial_summary()` & `_derive_live_tracking()` → tái sử dụng thay vì viết trùng công thức `BR-13`.
- Thiết kế bảng tách biệt `cancellation_financial_exceptions` cho đơn `CANCELLED` + action kiểm toán `FINANCE_EXCEPTION_APPROVED`.
- Thiết kế endpoint/view phối hợp tối giản cho `DSP` (`FREIGHT`/`RENTAL`) và `WHS` (`WAREHOUSE`), chặn chéo loại dịch vụ.

### Phase 1 ✅ — Design & Contracts
- [data-model.md](./data-model.md): DB table `cancellation_financial_exceptions`, enum `FINANCE_EXCEPTION_APPROVED`, 8 Pydantic schemas.
- [contracts/payment-receivables-api.md](./contracts/payment-receivables-api.md): 4 JSON endpoints + 4 SSR routes + RBAC matrix.
- [quickstart.md](./quickstart.md): 5 kịch bản đối chiếu bắt buộc từ `06_Payment_Tracking.pdf` & `NEG-16`/`NEG-21`.

### Phase 2 🔜 — Tasks & TDD Implementation (`/speckit-tasks` → `/speckit-implement`)
1. Model `CancellationFinancialException` + `ServiceOrderAuditAction` + Pydantic schemas.
2. `ReceivableRepository` + `ReceivableService`.
3. JSON API router + Web SSR router + 3 templates + navbar `base.html` + `main.py`/`conftest.py`.
4. Unit, contract & integration tests (`pytest` 100% pass, `graphify update .`).

---

## Complexity Tracking

> Không có vi phạm Constitution cần giải trình. Mọi quyết định tái sử dụng logic sẵn có (`ServiceOrderService`, `ServiceRequestService.sanitize_plain_text`) và giữ schema tách biệt tối thiểu cho ngoại lệ sau hủy.
