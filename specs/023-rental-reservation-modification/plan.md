# Implementation Plan: Module RNT-02 — Đổi hoặc bỏ giữ xe

**Branch**: `023-rental-reservation-modification` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/spec.md)

**Input**: Feature specification from `/specs/023-rental-reservation-modification/spec.md`

## Summary

Triển khai module **RNT-02 — Đổi hoặc bỏ giữ xe** mở rộng kiến trúc `RNT-01` cho phép điều phối viên (`DSP`) từ hồ sơ thuê đang `RESERVED` (trước bàn giao, đơn dịch vụ `CONFIRMED`) thực hiện:
1. **Đổi xe hoặc đổi khung thời gian giữ (`RESERVED -> RESERVED`)**: bắt buộc có lý do và ghi chú trao đổi khách hàng (`customer_communication_note`), kiểm tra lại toàn bộ điều kiện `BR-07`/`BR-08`/`BR-09` trên nguồn `ResourceBooking` dùng chung (`FREIGHT` & `RENTAL`, có loại trừ giữ chỗ hiện tại của chính hồ sơ thuê), thay thế giữ chỗ cũ bằng giữ chỗ mới trong **1 giao dịch nguyên tử có khóa `_RESERVATION_LOCK` + optimistic version** bảo đảm **tuyệt đối không mất booking cũ nếu giữ mới thất bại** (`NFR-05`).
2. **Bỏ giữ xe (`RESERVED -> UNASSIGNED`)**: giải phóng giữ chỗ dùng chung, xóa liên kết xe, đồng bộ `ServiceOrder.operational_status = 'UNASSIGNED'` trong khi **giữ nguyên `ServiceOrder.status == 'CONFIRMED'`** (hủy đơn đi qua `SAL-09`), hiển thị thống nhất trên `/schedule`, giữ nguyên bất biến giá chốt (`POL-RNT-001`, `SAL-08`), và lưu nhật ký `RentalAuditLog` (`BR-17`).

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2 (`extra="forbid"`), Jinja2, Bootstrap 5 + `src/static/css/theme.css` + Bootstrap Icons 1.11+  
**Storage**: SQLite (idempotent `PRAGMA table_info(rental_audit_logs)` auto-migration for `customer_communication_note` in `src/main.py`)  
**Testing**: `pytest` + `TestClient` + `concurrent.futures.ThreadPoolExecutor` concurrency verification  
**Target Platform**: Web server (Uvicorn) + Desktop `1366x768` (`NFR-06`)  
**Project Type**: Monolithic Layered SSR + REST API Web Application  
**Performance Goals**: `< 2s` p95 cho tra cứu lịch/xe thay thế; `< 3s` p95 cho thao tác đổi/bỏ giữ (`NFR-04`)  
**Constraints**:
- Validate target vehicle & schedule constraints completely BEFORE mutating existing `ResourceBooking` rows; atomic rollback preserves old booking on any failure (`NFR-05`).
- Shared `_RESERVATION_LOCK` across `RNT-01` and `RNT-02` prevents cross-operation double-booking races.
- Release returns `RentalRecord` to `UNASSIGNED` only; never cancels `ServiceOrder` (`SAL-09`).
- Strict `DSP` RBAC vs `SAL`/`MGR` read-only (`NFR-01`); strict `0px` Design System parity (`Constitution VI`).
**Scale/Scope**: Incremental vertical slice extending `RentalAuditLog`, `RentalRepository`, `ResourceBookingRepository`, `RentalReservationService`, `src/api/v1/rentals.py`, `src/web/rentals.py`, `src/templates/rentals/detail.html`, and dedicated test suites.

## Constitution Check

*GATE: Evaluated before Phase 0 and re-checked post Phase 1 design — ALL GATES PASS.*

| Principle | Compliance Strategy for RNT-02 | Status |
| --- | --- | --- |
| **I. Layered Architecture** | API (`src/api/v1/rentals.py`) & SSR (`src/web/rentals.py`) delegate exclusively to `RentalReservationService` (`src/services/rental_reservation_service.py`) and Repositories (`RentalRepository`, `ResourceBookingRepository`); zero SQL or business rules in routers/templates. | PASS |
| **II. State Machine & Audit Trail** | Enforces strict `RESERVED -> RESERVED` (modify) and `RESERVED -> UNASSIGNED` (release) pre-handover guards; rejects `UNASSIGNED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, `CANCELLED`; records immutable `RentalAuditLog` (`RESERVE_UPDATED` / `RESERVE_RELEASED`) with reason and customer communication note (`BR-17`). | PASS |
| **III. Concurrency & ACID Booking** | Uses shared `_RESERVATION_LOCK` + SQL conditional `UPDATE` (`version` & `status == 'RESERVED'`) + inline `cancel_bookings_by_reference_inline(...)` + `add_rental_booking_inline(...)` + single `commit()`; rollback guarantees old booking is preserved on failure (`NFR-05`). | PASS |
| **IV. Test-Driven Verification** | Dedicated unit, contract, and integration test suites covering modify, same-truck time-shift, rollback-on-failure, multi-thread race, release-not-cancelling-order (`SAL-09`), strict `RESERVED` gate, mandatory reason/note (`NFR-12`), commercial immutability, and RBAC (`NFR-01`). | PASS |
| **V. Security, Observability & Simplicity** | Centralized `require_role([UserRole.DSP.value])` on mutations, `logging` with zero `print()`, and zero `BR-18` exposure on `PUB-04`. | PASS |
| **VI. Precision UI Design System** | Extends `src/templates/rentals/detail.html` with strict `0px` border radius, `thead class="table-light"`, red `*` mandatory labels (`reason`, `customer_communication_note`), HTTP `409` conflict table, form state retention, Bootstrap confirmation modal for release, and `DSP`-only actions. | PASS |

## Project Structure

### Documentation (this feature)

```text
specs/023-rental-reservation-modification/
├── spec.md                                     # RNT-02 business requirements
├── checklists/requirements.md                  # 16/16 validated quality checklist
├── research.md                                 # Atomic replacement & concurrency architecture
├── data-model.md                               # RentalAuditLog.customer_communication_note & RNT-02 DTOs
├── contracts/
│   └── rental-modification-contract.yaml       # OpenAPI 3.0 & SSR contract for RNT-02
├── quickstart.md                               # Validation scenarios for RNT-02
├── plan.md                                     # This implementation plan
└── tasks.md                                    # Generated next via /speckit-tasks
```

### Source Code (repository root)

```text
src/
├── main.py                                     # Auto-migrate rental_audit_logs.customer_communication_note
├── models/
│   └── rental_audit.py                         # Add RentalAuditLog.customer_communication_note
├── schemas/
│   └── rental.py                               # Add RentalModifyReservationRequest, RentalReleaseReservationRequest, RentalAuditItem.customer_communication_note, RentalDetail modify/release flags
├── repositories/
│   ├── booking_repo.py                         # Add cancel_bookings_by_reference_inline(...) without auto-commit
│   └── rental_repo.py                          # Add modify_reservation_with_version_lock(...), release_with_version_lock(...)
├── services/
│   └── rental_reservation_service.py           # Extend search_available_trucks(mode=...), add modify_reservation(...), release_reservation(...)
├── api/v1/
│   └── rentals.py                              # Extend /available-trucks?mode=..., add POST /modify-reservation & POST /release-reservation
├── web/
│   └── rentals.py                              # Extend detail GET for modify-mode trucks & add SSR POST /modify-reservation, /release-reservation
└── templates/
    └── rentals/
        └── detail.html                         # RNT-02 Modify / Release cards, release confirm modal, customer_communication_note audit display, 400/409 form retention

tests/
├── unit/
│   └── test_rental_modification_service.py     # NEW: Modify, rollback preservation, release vs SAL-09, BR-07/08/09, concurrency race, RBAC
├── contract/
│   └── test_rental_modification_api.py         # NEW: API contracts, extra-field rejection, 409 conflict & RBAC matrix
└── integration/
    └── test_rental_modification_workflow.py    # NEW: SSR modify/release, /schedule sync, 409 retention, SAL/MGR read-only & PUB-04
```

**Structure Decision**: Extends the existing `RNT-01` vertical slice (`rental_record`, `rental_audit`, `rental`, `rental_repo`, `booking_repo`, `rental_reservation_service`, `rentals` API/Web routers and `rentals/detail.html`) cleanly without code duplication.

## Complexity Tracking

> No Constitution violations; zero complexity justifications needed.
