# Implementation Plan: Module RNT-01 — Tra cứu và giữ xe

**Branch**: `022-rental-vehicle-reservation` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/spec.md)

**Input**: Feature specification from `/specs/022-rental-vehicle-reservation/spec.md`

## Summary

Triển khai module **RNT-01 — Tra cứu và giữ xe** cho phép điều phối viên (`DSP`) từ đơn dịch vụ thuê xe không kèm tài xế (`ServiceOrder.service_type == 'RENTAL'`, `status == 'CONFIRMED'`) có hồ sơ thuê `RentalRecord` ở trạng thái `UNASSIGNED` lọc danh sách xe tải khả dụng (`ACTIVE`, đủ tải trọng, trống lịch trên nguồn giữ chỗ dùng chung `ResourceBooking` của cả `FREIGHT` và `RENTAL` theo `BR-07`/`BR-08`/`BR-09`), sau đó giữ một xe duy nhất trong một giao dịch nguyên tử có khóa đồng thời (`NFR-05`), chuyển `RentalRecord` từ `UNASSIGNED` → `RESERVED`, đồng bộ `ServiceOrder.operational_status = 'RESERVED'`, hiển thị thống nhất trên `/schedule`, và ghi nhận nhật ký kiểm toán `RentalAuditLog` (`BR-17`).

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + `src/static/css/theme.css` + Bootstrap Icons 1.11+, Starlette SessionMiddleware  
**Storage**: SQLite (`Base.metadata.create_all` + idempotent `PRAGMA table_info(rental_records)` auto-migration in `src/main.py`)  
**Testing**: `pytest` + `fastapi.testclient.TestClient` + `concurrent.futures.ThreadPoolExecutor` concurrency verification  
**Target Platform**: Linux / Windows web server (Uvicorn) + Desktop `1366x768` (`NFR-06`)  
**Project Type**: Monolithic Layered SSR + REST API Web Application  
**Performance Goals**: `< 2s` p95 cho tra cứu danh sách đơn thuê & lọc xe khả dụng; `< 3s` p95 cho thao tác giữ xe (`NFR-04`)  
**Constraints**:
- Single shared `ResourceBooking` table for both `FREIGHT` and `RENTAL` (`BR-07`, `BR-08`, `BR-09`).
- Process-serialized + SQL optimistic-locked (`version` + `status == 'UNASSIGNED'`) atomic reservation preventing race double-bookings and supporting idempotent replay (`NFR-05`).
- Strict `DSP`-only write/availability RBAC vs `SAL`/`MGR` read-only (`NFR-01`).
- Strict `0px` border radius UI tokens matching `frontend/DESIGN.md` and Constitution Principle VI.
**Scale/Scope**: Full vertical slice across Models, Schemas, Repositories, Services, API `/api/v1/rentals/...`, SSR `/rentals/...`, Templates, App Mounts, and Automated Unit/Contract/Integration/Concurrency Tests.

## Constitution Check

*GATE: Evaluated before Phase 0 and re-checked post Phase 1 design — ALL GATES PASS.*

| Principle | Compliance Strategy for RNT-01 | Status |
| --- | --- | --- |
| **I. Layered Architecture** | Routers (`src/api/v1/rentals.py`, `src/web/rentals.py`) handle HTTP/Pydantic only -> `RentalReservationService` (`src/services/rental_reservation_service.py`) handles all BR-05..BR-09/NFR-05 rules -> `RentalRepository` & `ResourceBookingRepository` execute SQLAlchemy ORM queries; zero SQL/business logic in routers or Jinja2. | PASS |
| **II. State Machine & Audit Trail** | Enforces strict `UNASSIGNED -> RESERVED` on `RentalRecord` only from `CONFIRMED` orders; rejects overwrite when already `RESERVED` (pointing to `RNT-02`); appends immutable `RentalAuditLog` (`BR-17`). | PASS |
| **III. Concurrency & ACID Booking** | Combines `threading.RLock()` + conditional SQL `UPDATE` (`version` & `status == 'UNASSIGNED'`) + single commit/rollback across `RentalRecord`, `ResourceBooking`, `ServiceOrder.operational_status`, and `RentalAuditLog`; handles idempotent retries cleanly (`NFR-05`). | PASS |
| **IV. Test-Driven Verification** | Dedicated TDD test files covering `unit` (filtering, `BR-05`/`BR-07`/`BR-08`/`BR-09`, idempotency, concurrency race), `contract` (OpenAPI schemas, RBAC matrix, `409 Conflict`), and `integration` (SSR workflow across `/rentals`, `/rentals/{code}`, `/schedule`, `/sales/orders`). | PASS |
| **V. Security, Observability & Simplicity** | Session Cookie auth + `require_role` on every endpoint (`NFR-01`); standard `logging` with zero `print()` and zero sensitive leakage (`BR-18` preserved on `PUB-04`). | PASS |
| **VI. Precision UI Design System** | Templates `src/templates/rentals/list.html` and `detail.html` extend `base.html`, use `0px` radius, `#1c69d4` / `#dc2626` / `#f59e0b` tokens, `thead class="table-light"`, `bi-inbox` empty states, red `*` required labels, and role-gated action forms (`DSP` only). | PASS |

## Project Structure

### Documentation (this feature)

```text
specs/022-rental-vehicle-reservation/
├── spec.md                                 # RNT-01 business requirements specification
├── checklists/requirements.md              # 16/16 validated spec quality checklist
├── research.md                             # Phase 0 architecture & concurrency decisions
├── data-model.md                           # Phase 1 entity extensions, RentalAuditLog & DTOs
├── contracts/
│   └── rental-reservation-contract.yaml    # OpenAPI 3.0 & SSR route contract
├── quickstart.md                           # End-to-end verification scenarios
├── plan.md                                 # This implementation plan
└── tasks.md                                # Generated next via /speckit-tasks
```

### Source Code (repository root)

```text
src/
├── main.py                                 # Auto-migrate rental_records columns & mount web rentals router
├── models/
│   ├── __init__.py                         # Export RentalAuditLog & RentalAuditAction
│   ├── rental_record.py                    # Extend RentalRecord (version, reserved_* columns)
│   └── rental_audit.py                     # NEW: RentalAuditLog & RentalAuditAction (BR-17)
├── schemas/
│   └── rental.py                           # NEW: RentalAvailabilityQuery, AvailableTruckItem, RentalReserveRequest, RentalDetail...
├── repositories/
│   ├── booking_repo.py                     # Extend unreleased/in-progress check for BR-09 safety
│   └── rental_repo.py                      # NEW: RentalRepository (list/search/get, optimistic reserve, audit insert)
├── services/
│   └── rental_reservation_service.py       # NEW: RentalReservationService (search_available_trucks, reserve_vehicle, get/list)
├── api/v1/
│   ├── api_router.py                       # Mount rentals API router
│   └── rentals.py                          # NEW: GET /rentals, /rentals/{code}, /available-trucks, POST /reserve
├── web/
│   └── rentals.py                          # NEW: SSR /rentals, /rentals/{code}, POST /rentals/{code}/reserve
└── templates/
    ├── base.html                           # Add "Thuê Xe" nav item for DSP, SAL, MGR
    └── rentals/
        ├── list.html                       # NEW: Paginated/searchable rental orders list (NFR-06)
        └── detail.html                     # NEW: Rental detail, DSP vehicle filter + reserve UI, 409 conflict display, audit trail

tests/
├── conftest.py                             # Mount web_rentals_router in test_app + rental_reservation_factory fixture
├── unit/
│   └── test_rental_reservation_service.py  # NEW: Unit & concurrency tests (BR-05, BR-07, BR-08, BR-09, BR-17, NFR-05)
├── contract/
│   └── test_rentals_api.py                 # NEW: Contract & RBAC matrix tests matching rental-reservation-contract.yaml
└── integration/
    └── test_rental_reservation_workflow.py # NEW: SSR workflow + /schedule integration + form preservation tests
```

**Structure Decision**: Extends the existing monolithic modular layered layout (`src/models`, `src/schemas`, `src/repositories`, `src/services`, `src/api/v1`, `src/web`, `src/templates`, `tests/{unit,contract,integration}`) without introducing any cross-layer coupling or separate service.

## Complexity Tracking

> No Constitution violations; zero complexity justifications needed.
