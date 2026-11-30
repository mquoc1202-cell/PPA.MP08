# Implementation Plan: Theo Dõi và Cập Nhật Đơn Dịch Vụ (SAL-07)

**Branch**: `019-order-tracking-updates` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/spec.md)  
**Input**: Feature specification from `/specs/019-order-tracking-updates/spec.md`

## Summary

Triển khai module **SAL-07: Theo dõi và cập nhật đơn dịch vụ** trên nền kiến trúc phân tầng hiện hữu (`SAL-06`):
1. Mở rộng `ServiceOrder` (`src/models/service_order.py`) với `contact_notes`, `contact_updated_by_username`, `contact_updated_at` (và auto-migration trong `src/main.py`), bổ sung bảng bất biến `ServiceOrderContactNote` (`service_order_contact_notes` per `TPL-SAL-002` & `BR-17`) và audit action `CONTACT_NOTE_UPDATED`.
2. Nâng cấp `ServiceOrderRepository` + `ServiceOrderService` để khi đọc chi tiết/danh sách tự động tổng hợp từ các thực thể liên kết (`Trip` kèm `Truck`, `Driver`, `TripEvent`, `TripIssue`; `RentalRecord` kèm `Truck`; `WarehouseLot` kèm `WarehouseLotLine`): trạng thái chung sống tách biệt trạng thái vận hành, phân công xe/tài xế, mốc thực tế theo thứ tự thời gian, bảng công nợ `BR-13` / SRS Mục 4.3 (`UNPAID`/`PARTIALLY_PAID`/`PAID`/`NOT_APPLICABLE` + cờ quá hạn), và mở rộng lọc theo trạng thái thanh toán/quá hạn.
3. Triển khai `update_contact_notes` (`SAL` only, `NFR-01`, `NFR-12`) với khóa phiên bản lạc quan (`409 Conflict` không ghi đè âm thầm), rà soát chặn tuyệt đối mọi tham số sửa giá chốt/trạng thái vận hành/phân công/khoản thu (`400 Bad Request`), giao diện `detail.html` theo dõi toàn diện + hướng dẫn thay đổi `POL-SAL-002`, và bảo đảm 0 rò rỉ trên `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (cài đặt thực tế Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2 (`extra="forbid"`), Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+  
**Storage**: SQLite (`Base.metadata.create_all()` tạo bảng `service_order_contact_notes`; auto-migration thêm cột trên `service_orders` ở `src/main.py`)  
**Testing**: pytest + FastAPI `TestClient` (unit `BR-13`/concurrency/forbidden fields, API contract `PUT contact-notes` + RBAC, integration SSR + `TRN` live sync + `PUB-04` `BR-18`)  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Đáp ứng `NFR-04` & `NFR-06` (`1366×768` không tràn ngang, eager-load tránh N+1 query)  
**Constraints**: Hiến pháp dự án v1.2.1 (`0px` border-radius, không dùng `float` tính tiền `BR-13`, cấm `print()`, RBAC tầng backend `NFR-01`, làm sạch văn bản `NFR-12`, cách ly `BR-18`)  
**Scale/Scope**: Mở rộng `service_order.py`, `service_order_repo.py`, `service_order_service.py`, `api/v1/sales_orders.py`, `web/sales_orders.py`, `templates/sales/orders/list.html`, `templates/sales/orders/detail.html` và bộ test `SAL-07`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Tổng hợp phân công, mốc thực tế, công nợ `BR-13` và chặn trường cấm xử lý 100% tại `ServiceOrderService`; truy vấn eager-load đặt tại `ServiceOrderRepository`. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Trạng thái chung đơn, trạng thái vận hành, giá chốt và bảng `ServiceOrderContactNote` / `ServiceOrderAuditLog` bất biến; không cho `SAL` hạ/sửa trạng thái vận hành hay giá chốt. |
| III. Strict Concurrency & ACID | PASS | `update_contact_notes` dùng khóa lạc quan `WHERE id = :id AND version = :expected_version` (`409 Conflict` khi xung đột); ghi đồng bộ ghi chú + lịch sử `ServiceOrderContactNote` + `ServiceOrderAuditLog` trong 1 transaction. |
| IV. Test-Driven Verification (TDD) | PASS | Đầy đủ unit (`test_order_tracking_service.py`), contract API (`test_sales_order_tracking_api.py`) và integration SSR + `PUB-04` (`test_sales_order_tracking_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | Chặn `extra="forbid"` + kiểm tra field cấm ở backend, RBAC `SAL`/`MGR` (`NFR-01`), chuẩn `logging`, làm sạch `NFR-12`, không rò rỉ `PUB-04` (`BR-18`). |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Kế thừa `base.html`, `0px` border-radius, `thead.table-light`, thẻ công nợ/vận hành chuẩn `1366×768`, giữ input khi `400`/`409`, `MGR` chỉ đọc hoàn toàn. |

## Project Structure

### Documentation (this feature)

```text
specs/019-order-tracking-updates/
├── plan.md                                       # Kế hoạch triển khai này
├── research.md                                   # Thiết kế đọc động SRS 4.2/4.3, công nợ BR-13 & khóa phiên bản
├── data-model.md                                 # Bảng service_order_contact_notes, cột ServiceOrder & DTOs mở rộng
├── quickstart.md                                 # Kịch bản xác minh E2E
└── contracts/
    └── sales-order-tracking-contract.yaml        # Hợp đồng OpenAPI cho SAL-07
```

### Source Code (repository root)

```text
src/
├── main.py                                       # Auto-migrate cột contact_notes/contact_updated_* cho bảng service_orders
├── models/
│   ├── __init__.py                               # Export ServiceOrderContactNote
│   └── service_order.py                          # Mở rộng ServiceOrder + thêm ServiceOrderContactNote & CONTACT_NOTE_UPDATED
├── schemas/
│   └── service_order.py                          # ServiceOrderContactNoteUpdateRequest (extra='forbid'), OrderAssignmentSummary, OrderMilestoneItem, OrderFinancialSummary, mở rộng Summary/Detail
├── repositories/
│   └── service_order_repo.py                     # Eager-load Truck/Driver/TripEvents/TripIssues + update_contact_with_version_lock
├── services/
│   └── service_order_service.py                  # Tổng hợp live state/assignment/milestones/BR-13 financials + update_contact_notes (concurrency + forbidden fields guard)
├── api/v1/
│   └── sales_orders.py                           # Lọc payment_status/OVERDUE trên GET /orders & thêm PUT /sales/orders/{order_code}/contact-notes
├── web/
│   └── sales_orders.py                           # Lọc payment_status trên GET /sales/orders & POST /sales/orders/{order_code}/contact-notes (giữ input khi 400/409)
└── templates/sales/orders/
    ├── list.html                                 # Cột xe/tài xế, trạng thái thanh toán/quá hạn + bộ lọc payment_status
    └── detail.html                               # Dashboard theo dõi 4 khối: Trạng thái & Phân công, Công nợ BR-13, Mốc thực tế, Liên hệ TPL-SAL-002 & Chính sách POL-SAL-002

tests/
├── unit/test_order_tracking_service.py           # [NEW] Live status/assignment/milestones, BR-13 & OVERDUE, CANCELLED=NOT_APPLICABLE, 409 version lock, 400 forbidden fields
├── contract/test_sales_order_tracking_api.py     # [NEW] PUT /contact-notes contract, 400 extra/forbidden fields, 409 conflict, filter OVERDUE, RBAC
└── integration/test_sales_order_tracking_workflow.py # [NEW] TRN dispatch -> pickup -> issue đồng bộ lên /sales/orders/{code}, SAL note workflow + MGR read-only + PUB-04 isolation BR-18
```

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án.
