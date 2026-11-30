# Implementation Plan: WHS-04 — Tra cứu tồn và liên kết vận tải (Warehouse Inventory & Transport Linkage Lookup)

**Branch**: `030-warehouse-inventory-transport-lookup` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/spec.md)

**Input**: Feature specification from `/specs/030-warehouse-inventory-transport-lookup/spec.md`

## Summary

Triển khai module **WHS-04 — Tra cứu tồn và liên kết vận tải** dựa trên dữ liệu thời gian thực của `WHS-01..WHS-03`:
1. Xây dựng `WarehouseInventoryRepository` & `WarehouseInventoryService` cung cấp bộ lọc đa tiêu chí (mã lô, từ khóa khách hàng, khoảng ngày nhập đầu `Asia/Ho_Chi_Minh`, trạng thái lô, mã đơn/chuyến vận tải liên kết qua `EXISTS` không nhân bản dòng lô), phân trang chuẩn `NFR-06` và chống XSS `NFR-12`.
2. Tính chuẩn xác **ngày nhập đầu** và **tuổi lưu kho theo ngày lịch** (`lot_age_days >= 0` theo múi giờ Việt Nam chỉ cho lô có tồn thực tế `> 0`), luôn đi kèm chú thích bắt buộc rằng đây là tuổi lô, không phải tuổi từng kiện và không dùng làm cơ sở tính phí `FIFO` (`POL-WHS-001`, `FAQ-WHS-001`).
3. Cung cấp góc nhìn đối chiếu từng dòng hàng (`dự kiến / tổng nhập / tổng xuất / tồn hiện tại` không gộp khác đơn vị), **Nhật ký chứng từ hợp nhất** (`GRN-` nhập & `GIN-` xuất + kiểm toán `BR-17`) và **Bảng đối chiếu liên kết vận tải** hỗ trợ quan hệ `1 đơn vận tải <- nhiều phiếu xuất cùng lô` với kiểm tra độc lập `WHS` vs `DSP`, khóa bất biến liên kết sau `POSTED` và giới hạn dữ liệu giao nhận tối thiểu cho `WHS` (không mở quyền xem danh mục khách hàng toàn hệ thống theo `NFR-01`).
4. Cung cấp REST API `/api/v1/warehouse/inventory*` (`/docs`) và SSR `/warehouse-inventory*` theo chuẩn BMW `0px` (`rounded-0`), bổ sung liên kết điều hướng trên `base.html` & `detail.html`/`list.html`, đồng thời giữ cô lập tuyệt đối khỏi `PUB-04` (`BR-18`) và `/warehouse` công khai (`PUB-01`).

## Technical Context

**Language/Version**: Python 3.13 / 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12 (`src/static/css/theme.css`)

**Storage**: SQLite (`freight_dev.db` dev / in-memory SQLite test) — truy vấn hợp nhất trên schema hiện hữu `warehouse_lots`, `warehouse_lot_lines`, `warehouse_inbound_receipts`, `warehouse_outbound_receipts`, `warehouse_lot_audits`, `service_orders`, `trips`, `customers` (không cần thay đổi DDL)

**Testing**: `pytest` + FastAPI `TestClient` (`httpx`) — unit (timezone lot age, unit separation, non-dedup search, least-privilege projection), contract API, integration SSR + `PUB-04`

**Target Platform**: Linux / Windows Web Server (Uvicorn)

**Project Type**: Layered Full-Stack Web Application (REST JSON API `/api/v1/*` + SSR Jinja2 Web Routers)

**Performance Goals**: `< 2s` cho mọi truy vấn tra cứu đa tiêu chí có phân trang (`NFR-06`) và tải trang đối chiếu chi tiết lô

**Constraints**: Tuân thủ Hiến pháp v1.2.1 & `AGENTS.md`: không đặt route dưới `/warehouse` công khai, không đè `/warehouse-lots/{lot_code}`, không cộng gộp `Kiện` + `Pallet`, không tự phân xe hay thay đổi trạng thái chuyến vận tải, không mở quyền xem danh mục khách hàng cho `WHS`, zero `print()`, tuyệt đối `0px` (`rounded-0`), cô lập `BR-18` trên `PUB-04`

**Scale/Scope**: 1 Schema module mới (`src/schemas/warehouse_inventory.py`), 1 Repository mới (`src/repositories/warehouse_inventory_repo.py`), 1 Service mới (`src/services/warehouse_inventory_service.py`), 2 Router mới (`src/api/v1/warehouse_inventory.py`, `src/web/warehouse_inventory.py`), 2 Template mới (`src/templates/warehouse/inventory_list.html`, `inventory_detail.html`) + cập nhật liên kết điều hướng tại `base.html`, `list.html`, `detail.html`, `main.py`, `api_router.py`, `tests/conftest.py`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture**: **PASS** — Router (`api/v1/warehouse_inventory.py`, `web/warehouse_inventory.py`) chỉ parse query/path params qua `WarehouseInventoryFilter` và gọi `WarehouseInventoryService`; toàn bộ SQLAlchemy queries nằm trong `WarehouseInventoryRepository`; không SQL hay logic tính tuổi lô trong Router/Template.
- **II. State Machine Integrity & Immutable Audit Trail**: **PASS** — Read-only coordination lookup tôn trọng trạng thái gốc (`WHS-01..03`, `TRN-01..05`); hiển thị khóa bất biến liên kết sau `POSTED` và hợp nhất đầy đủ chứng từ + nhật ký `BR-17`; tuyệt đối không tự đổi trạng thái chuyến.
- **III. Strict Concurrency & ACID Booking / Locking**: **PASS** — Phân hệ đọc không gây lock contention làm nghẽn hoặc sửa sai dữ liệu đang hạch toán; phân trang ổn định (`EXISTS` chống trùng lặp dòng lô).
- **IV. Test-Driven Verification (TDD)**: **PASS** — Viết trước và chạy đầy đủ unit tests (calendar-day timezone edge cases, multi-criteria filtering, no unit mixing, least-privilege DTO), contract tests (`/api/v1/warehouse/inventory*`, RBAC `WHS/DSP/SAL/MGR` vs `FIN/ADM/401`), và integration SSR + `WHS` customer access block + `PUB-04` `BR-18`.
- **V. Security, Observability & Simplicity**: **PASS** — Zero DB schema bloat, dùng `get_logger(...)` (0 `print()`), `ServiceRequestService.sanitize_plain_text()` (`NFR-12`), giới hạn tối thiểu trường vận tải cho `WHS` (`Least Privilege`).
- **VI. Unified Precision UI/UX Design System**: **PASS** — Kế thừa `base.html`, `theme.css`, `0px` (`rounded-0`), Bootstrap Icons 1.11+, `thead class="table-light"`, `bi-inbox` empty states, giữ nguyên giá trị bộ lọc khi `400`.

*(Re-check Post-Phase 1 Design: Toàn bộ thiết kế tại [research.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/data-model.md) và [contracts/warehouse-inventory-api.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/contracts/warehouse-inventory-api.md) đạt 6/6 cổng Hiến pháp.)*

## Project Structure

### Documentation (this feature)

```text
specs/030-warehouse-inventory-transport-lookup/
├── spec.md                                   # Đặc tả WHS-04
├── checklists/requirements.md                # Checklist chất lượng (16/16)
├── plan.md                                   # Tài liệu này (/speckit-plan)
├── research.md                               # Phase 0 research & technical decisions
├── data-model.md                             # Phase 1 read-models & validation contracts
├── quickstart.md                             # Phase 1 end-to-end validation guide
└── contracts/
    └── warehouse-inventory-api.md            # Phase 1 API, SSR & RBAC/BR-18 contracts
```

### Source Code (repository root)

```text
src/
├── main.py                                   # Mount web_warehouse_inventory_router
├── schemas/
│   └── warehouse_inventory.py                # [NEW] WarehouseInventoryFilter, SummaryItem, DocumentLedgerItem, TransportLinkageItem, Detail
├── repositories/
│   └── warehouse_inventory_repo.py           # [NEW] Multi-criteria query (lot/customer/inbound_date/status/transport EXISTS) + eager detail fetch
├── services/
│   └── warehouse_inventory_service.py        # [NEW] Nghiệp vụ WHS-04 (lot age calendar-day Asia/Ho_Chi_Minh, unit grouping, unified ledger, transport coordination view)
├── api/v1/
│   ├── api_router.py                         # Mount warehouse_inventory_router
│   └── warehouse_inventory.py                # [NEW] GET /api/v1/warehouse/inventory & /api/v1/warehouse/inventory/{lot_code}
├── web/
│   └── warehouse_inventory.py                # [NEW] SSR GET /warehouse-inventory & GET /warehouse-inventory/{lot_code}
└── templates/
    ├── base.html                             # Bổ sung/liên kết điều hướng Tra cứu tồn kho (/warehouse-inventory) cho WHS/DSP/SAL/MGR
    └── warehouse/
        ├── list.html                         # Nút chuyển nhanh sang Cổng Tra Cứu Tồn & Vận Tải (WHS-04)
        ├── detail.html                       # Nút xem Đối Chiếu Tồn & Liên Kết Vận Tải (/warehouse-inventory/{lot_code})
        ├── inventory_list.html               # [NEW] Màn hình tra cứu đa tiêu chí, tuổi lô + chú thích FIFO/kiện, phân trang 0px
        └── inventory_detail.html             # [NEW] Màn hình đối chiếu nhập/xuất/tồn, tuổi lô, liên kết vận tải WHS vs DSP & nhật ký chứng từ

tests/
├── conftest.py                               # Mount web_warehouse_inventory_router vào test_app
├── unit/test_warehouse_inventory_service.py         # [NEW] US1/US2/US3 unit tests (lot age timezone, filters, unit separation, least privilege)
├── contract/test_warehouse_inventory_api.py         # [NEW] API contracts, 400 date validation, RBAC matrix
└── integration/test_warehouse_inventory_workflow.py # [NEW] SSR filtering/ledger/transport coordination, WHS customer isolation, PUB-04 BR-18
```

**Structure Decision**: Sử dụng Read Model sạch trên hạ tầng `warehouse*` hiện có, đặt URI `/warehouse-inventory*` tách biệt khỏi `/warehouse` công khai (`PUB-01`) và khỏi `/warehouse-lots/{lot_code}` (`WHS-01`) để không gây xung đột định tuyến.

## Complexity Tracking

Không có vi phạm Hiến pháp dự án nào cần ngoại lệ.
