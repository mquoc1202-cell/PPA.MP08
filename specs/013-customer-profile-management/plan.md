# Implementation Plan: Customer Profile Management (SAL-01)

**Branch**: `013-customer-profile-management` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/spec.md)  
**Input**: Feature specification from `specs/013-customer-profile-management/spec.md`

## Summary

Xây dựng module **SAL-01 — Quản lý hồ sơ khách hàng** phục vụ bộ phận Kinh doanh (`SAL` thao tác) và Quản lý (`MGR` chỉ đọc):
1. Tạo thực thể `Customer` (mã `CUS-...` bất biến `BR-01`, loại `INDIVIDUAL`/`BUSINESS`, SĐT chuẩn hóa, email/địa chỉ/ghi chú, trạng thái `ACTIVE`/`INACTIVE`, bộ đếm `version` cho Optimistic Locking), `CustomerAuditLog` (`BR-17`), và `OrderCustomerSnapshot` (`BR-16` bảo toàn snapshot đơn đã chốt + chặn `INACTIVE` tạo đơn mới), kèm mở rộng `ServiceRequest.customer_id` (và SQLite migration an toàn trong `src/main.py`).
2. Xây dựng `CustomerRepository`, `CustomerAuditRepository` và `CustomerService` thực thi đầy đủ: validation chuẩn mục 5 SRS & làm sạch `NFR-12`, phát hiện trùng SĐT chuẩn hóa (tương đương `0`/`+84`) hoặc email không tự gộp (`409 DUPLICATE_CUSTOMER_DETECTED` yêu cầu lý do tạo riêng khi xác nhận), kiểm soát xung đột phiên bản (`409 CONCURRENCY_CONFLICT`), ngừng hoạt động bảo toàn lịch sử (`BR-16`), tra cứu yêu cầu & đơn liên quan, và bảo vệ snapshot đơn đã chốt.
3. Cung cấp bộ giao diện web SSR `/sales/customers*` (kế thừa `base.html`, `0px` BMW Design DNA, responsive `1366×768` `NFR-06`, cảnh báo trùng lặp với lựa chọn hồ sơ cũ hoặc tạo riêng, ẩn nút ghi cho `MGR`), REST API `/api/v1/sales/customers*` với phân quyền `SAL`/`MGR` (`NFR-01`), cập nhật thanh điều hướng `base.html` và demo seed trong `src/core/seed.py`.

## Technical Context

**Language/Version**: Python 3.11+ (tested on Python 3.13.15)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x ORM, Pydantic v2, Jinja2 Templates, Bootstrap 5 + Bootstrap Icons 1.11+  
**Storage**: SQLite (`SessionLocal`, parameterized ORM queries, atomic transaction audit logging, optimistic version check)  
**Testing**: pytest + FastAPI `TestClient` (`httpx`)  
**Target Platform**: Web application (Internal Sales Desktop `1366×768`, timezone `Asia/Ho_Chi_Minh`)  
**Project Type**: Layered monolithic web application (`src/` + `tests/`)  
**Performance Goals**: Danh sách lọc/tìm kiếm/chi tiết khách hàng < 2 giây (`NFR-04`, `NFR-06`)  
**Constraints**: `BR-01`, `BR-16`, `BR-17`, `BR-18`, `NFR-01` (`SAL` write / `MGR` read-only / `DSP` & `ADM` blocked), `NFR-06`, `NFR-08`, `NFR-12`  
**Scale/Scope**: Hỗ trợ khách hàng cá nhân & doanh nghiệp, liên kết yêu cầu `ServiceRequest` & `OrderCustomerSnapshot`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Compliance Strategy | Gate Status |
|-----------|---------------------|-------------|
| **I. Layered Architecture & Separation of Concerns** | Routers (`src/web/sales_customers.py`, `src/api/v1/sales_customers.py`) chỉ validate input và gọi `CustomerService`; toàn bộ SQL/ORM query nằm trong `CustomerRepository`, `CustomerAuditRepository`; zero logic nghiệp vụ trong router hoặc Jinja2. | **PASS** (Pre & Post Design) |
| **II. State Machine Integrity & Immutable Audit Trail** | Không xóa cứng (`BR-16`), dùng `ACTIVE`/`INACTIVE` kèm lý do; mọi thay đổi và xác nhận tạo riêng ghi đồng thời vào `CustomerAuditLog` (`BR-17`); bảo toàn `OrderCustomerSnapshot`. | **PASS** (Pre & Post Design) |
| **III. Strict Concurrency & ACID Booking** | Thực thi kiểm soát xung đột cập nhật đồng thời qua `version` (`WHERE id=:id AND version=:expected_version` -> `409 CONCURRENCY_CONFLICT` không âm thầm ghi đè theo Mục 5 SRS). | **PASS** (Pre & Post Design) |
| **IV. Test-Driven Verification (TDD)** | Viết unit, contract và integration test bao phủ tạo/sửa, trùng SĐT (`0` vs `+84`) & email không tự gộp, optimistic version conflict, `INACTIVE` preserve history + block new orders, snapshot immutability, RBAC (`SAL` vs `MGR` read-only vs `DSP`/`ADM`), và `BR-17`/`BR-18`. | **PASS** (Pre & Post Design) |
| **V. Security, Observability & Simplicity** | Không `print()`, dùng `logging`; kiểm tra `require_role` tại backend (`SAL` vs `SAL+MGR`); `Cache-Control: no-store` tự động cho `/sales*` & `/api/v1/sales*`; làm sạch XSS `NFR-12`. | **PASS** (Pre & Post Design) |
| **VI. Unified Precision UI/UX Design System** | Templates `src/templates/sales/customers/*` kế thừa `base.html` (`0px` border-radius, `theme.css`, Bootstrap Icons 1.11+, `thead.table-light`, empty state `bi-inbox`, modal xác nhận ngừng hoạt động, hiển thị read-only với `MGR`). | **PASS** (Pre & Post Design) |

## Project Structure

### Documentation (this feature)

```text
specs/013-customer-profile-management/
├── spec.md                                # Feature specification (US1-US4, FR-001..FR-012, SC-001..SC-006)
├── checklists/requirements.md             # Quality checklist (16/16 pass)
├── plan.md                                # This file
├── research.md                            # Phase 0 architectural decisions
├── data-model.md                          # Customer, CustomerAuditLog, OrderCustomerSnapshot & DTOs
├── quickstart.md                          # E2E validation scenarios
└── contracts/
    └── customer-management-contract.yaml  # SSR & JSON API contract (SAL write / MGR read)
```

### Source Code (repository root)

```text
src/
├── core/
│   ├── exceptions.py                      # Add ConcurrencyConflictError & DuplicateCustomerError if needed
│   └── seed.py                            # Seed 2 representative demo customers in seed_initial_data
├── models/
│   ├── __init__.py                        # Export Customer, CustomerType, CustomerStatus, CustomerAuditLog, OrderCustomerSnapshot
│   ├── customer.py                        # Customer SQLAlchemy model (BR-01, version locking)
│   ├── customer_audit.py                  # CustomerAuditLog immutable audit trail (BR-17)
│   ├── order_snapshot.py                  # OrderCustomerSnapshot immutable order snapshot model
│   └── service_request.py                 # Add nullable indexed customer_id FK -> customers.id
├── schemas/
│   └── customer.py                        # Pydantic v2 Customer create/update/status/duplicate/detail schemas
├── repositories/
│   ├── customer_repo.py                   # Filter/paginate, duplicate phone/email query, optimistic version update
│   └── customer_audit_repo.py             # Append & list CustomerAuditLog entries
├── services/
│   └── customer_service.py                # CustomerService: validation, phone canonicalization, anti-merge, snapshot guard, audit
├── api/v1/
│   ├── api_router.py                      # Register sales_customers_router
│   └── sales_customers.py                 # REST /api/v1/sales/customers* (SAL write, SAL+MGR read)
├── web/
│   └── sales_customers.py                 # SSR /sales/customers* (SAL write, SAL+MGR read)
├── main.py                                # SQLite column auto-migration for service_requests.customer_id + mount router
└── templates/
    ├── base.html                          # Add "Khách Hàng" nav link for SAL & MGR
    └── sales/
        └── customers/
            ├── list.html                  # Paginated filterable customer directory
            ├── form.html                  # Create form with duplicate warning + override reason support
            └── detail.html                # Detail view: profile, edit/status forms (SAL only), related requests/orders, BR-17 audit

tests/
├── conftest.py                            # Mount web_sales_customers_router
├── unit/
│   └── test_customer_service.py           # Unit tests: validation, duplicate anti-merge, version conflict, INACTIVE guard, snapshot immutability
├── contract/
│   └── test_sales_customer_api.py         # Contract tests: SAL vs MGR read-only vs DSP/ADM/401, 409 duplicate/conflict, CRUD
└── integration/
    └── test_sales_customer_management.py  # E2E tests: SSR workflow, duplicate warning recovery, BR-16/17, BR-18 public isolation
```

**Structure Decision**: Duy trì kiến trúc phân tầng chuẩn của toàn dự án (`models` -> `repositories` -> `services` -> `web`/`api`), tái sử dụng chuẩn hóa SĐT & khử script `NFR-12` của `ServiceRequestService` và áp dụng `no-store` sẵn có của tuyến `/sales`.

## Complexity Tracking

*Không có ngoại lệ hay vi phạm Hiến pháp — toàn bộ Gate đạt PASS.*
