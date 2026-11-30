# Implementation Plan: WHS-01 — Tạo lô hàng từ đơn kho (Warehouse Lot Creation & Preparation)

**Branch**: `027-warehouse-lot-creation` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/spec.md)

**Input**: Feature specification from `/specs/027-warehouse-lot-creation/spec.md`

## Summary

Triển khai module nền tảng **WHS-01 — Tạo lô hàng từ đơn kho** cho phân hệ Kho bãi trung chuyển:
1. Mở rộng `WarehouseLot` (yêu cầu bảo quản `storage_requirements`, ghi chú tiếp nhận `handling_notes`, thông tin người chuẩn bị `prepared_*`, `preparation_idempotency_key`, `version`) và `WarehouseLotLine` (`item_code`, `has_transactions`), đồng thời tạo bảng nhật ký kiểm toán bất biến `WarehouseLotAuditLog` (`BR-17`) tương thích ngược hoàn toàn với bước khởi tạo lô của `SAL-06`.
2. Xây dựng tầng `WarehouseRepository` & `WarehouseService` bảo đảm quan hệ `1-1` đơn kho `CONFIRMED` -> `WarehouseLot` (chống tạo trùng/đồng thời bằng `_WAREHOUSE_LOCK` + `idempotency_key`), khóa cố định khách hàng theo đơn, khởi tạo tồn thực tế ban đầu bằng `0`, cho phép chỉnh sửa tự do dòng hàng trước khi phát sinh giao dịch và khóa `item_code`/`counting_unit` sau khi dòng đã có giao dịch (chỉ cho thêm dòng mới), đồng thời tách tổng số lượng theo từng đơn vị đếm riêng (`Kiện` vs `Pallet`).
3. Cung cấp bộ API REST `/api/v1/warehouse/*` (Swagger UI `/docs`), giao diện SSR `/warehouse-lots` & `/warehouse-lots/{lot_code}` theo chuẩn `0px` Design System (giữ nguyên route public `/warehouse`), menu điều hướng trên `base.html`, phân quyền `WHS` thao tác vs `SAL`/`MGR`/`DSP` chỉ đọc (`NFR-01`) và bảo toàn cô lập `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.13 / 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12 (`src/static/css/theme.css`)

**Storage**: SQLite (`freight.db` dev / in-memory SQLite test, SQLite auto-migration tại `src/main.py`)

**Testing**: `pytest` + FastAPI `TestClient` (`httpx`) — unit (`tests/unit/`), contract (`tests/contract/`), integration SSR + E2E (`tests/integration/`)

**Target Platform**: Linux / Windows Web Server (Uvicorn)

**Project Type**: Layered Full-Stack Web Application (REST JSON API `/api/v1/*` + SSR Jinja2 Web Routers)

**Performance Goals**: `< 2s` cho lượt tìm kiếm/phân trang danh sách lô và thao tác chuẩn bị/cập nhật lô (`NFR-04`, `NFR-06`)

**Constraints**: Tuân thủ Hiến pháp dự án v1.2.1 & `AGENTS.md`: không đặt route đè `/warehouse` công khai, zero `print()`, tuyệt đối `0px` border-radius trên UI, tách tầng Router -> Service -> Repository -> DB, tồn ban đầu luôn bằng `0`, không gộp số lượng khác đơn vị, cô lập `BR-18` trên `PUB-04`

**Scale/Scope**: Mở rộng 2 model hiện hữu + 1 bảng audit mới (`warehouse_lot_audits`), 1 Schema module mới (`src/schemas/warehouse.py`), 1 Repository mới (`src/repositories/warehouse_repo.py`), 1 Service mới (`src/services/warehouse_service.py`), 2 Router mới (`src/api/v1/warehouse.py`, `src/web/warehouse.py`), 2 Template mới (`src/templates/warehouse/list.html`, `detail.html`) và cập nhật `base.html`/`main.py`/`api_router.py`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture**: **PASS** — Router (`api/v1/warehouse.py`, `web/warehouse.py`) chỉ parse Pydantic/Form và gọi `WarehouseService`; mọi SQLAlchemy query/update nằm trong `WarehouseRepository`; không SQL hay logic nghiệp vụ trong Router hoặc Template.
- **II. State Machine Integrity & Immutable Audit Trail**: **PASS** — Lô tuân theo `WAITING_RECEIPT` (`current_stock_quantity = 0`), khóa `item_code`/`counting_unit` sau khi `has_transactions=True`, khóa toàn bộ trên `COMPLETED`/`CANCELLED`, và ghi `WarehouseLotAuditLog` bất biến cho mọi thay đổi `BR-17`.
- **III. Strict Concurrency & ACID Booking / Locking**: **PASS** — Dùng `_WAREHOUSE_LOCK` + transaction nguyên tử khi tạo 1-1 từ đơn kho (`idempotency_key`) và khóa lạc quan `version` khi sửa lô/dòng hàng.
- **IV. Test-Driven Verification (TDD)**: **PASS** — Viết đầy đủ unit (`ThreadPoolExecutor`, pre/post-transaction line lock, customer lock), contract API (400/409/401/403 RBAC matrix), và integration SSR + `PUB-04` `BR-18` tests trước khi cài đặt từng story.
- **V. Security, Observability & Simplicity**: **PASS** — Dùng `get_logger(...)` (0 `print()`), `NFR-12` XSS sanitization, tái sử dụng `ServiceOrder` & `WarehouseLot` hiện có không tạo tầng thừa.
- **VI. Unified Precision UI/UX Design System**: **PASS** — Kế thừa `base.html`, `theme.css`, `0px` (`rounded-0`), Bootstrap Icons 1.11+, `thead class="table-light"`, `bi-inbox` empty states, phân quyền UI chuẩn `WHS` vs read-only.

*(Re-check Post-Phase 1 Design: Thiết kế `data-model.md`, `contracts/warehouse-lots-api.md` và `quickstart.md` hoàn toàn khớp 6/6 nguyên tắc Hiến pháp.)*

## Project Structure

### Documentation (this feature)

```text
specs/027-warehouse-lot-creation/
├── spec.md                              # Đặc tả WHS-01
├── checklists/requirements.md           # Checklist chất lượng (16/16)
├── plan.md                              # Tài liệu này (/speckit-plan)
├── research.md                          # Phase 0 research & decisions
├── data-model.md                        # Phase 1 entities, DTOs & constraints
├── quickstart.md                        # Phase 1 end-to-end validation guide
├── contracts/
│   └── warehouse-lots-api.md            # Phase 1 API, SSR & PUB-04 contracts
└── tasks.md                             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/
├── main.py                              # Auto-migrate cột mới warehouse_lots & warehouse_lot_lines + mount web_warehouse_router
├── models/
│   ├── __init__.py                      # Export WarehouseLotAuditLog & WarehouseAuditAction
│   ├── warehouse_lot.py                 # Mở rộng WarehouseLot & WarehouseLotLine (item_code, has_transactions, storage_requirements...)
│   └── warehouse_lot_audit.py           # [NEW] Immutable BR-17 audit trail model
├── schemas/
│   └── warehouse.py                     # [NEW] Pydantic DTOs (WHS-01 inputs, unit totals, detail/summary views)
├── repositories/
│   └── warehouse_repo.py                # [NEW] Data access layer (1-1 order lookup, paginated search, optimistic lock, audit)
├── services/
│   └── warehouse_service.py             # [NEW] Nghiệp vụ WHS-01 (1-1 creation/idempotency, customer lock, pre/post tx line rules)
├── api/v1/
│   ├── api_router.py                    # Mount warehouse_router
│   └── warehouse.py                     # [NEW] JSON endpoints /api/v1/warehouse/*
├── web/
│   └── warehouse.py                     # [NEW] SSR endpoints /warehouse-lots/*
└── templates/
    ├── base.html                        # Thêm nav item Kho Trung Chuyển (/warehouse-lots) cho WHS/SAL/MGR/DSP
    └── warehouse/
        ├── list.html                    # [NEW] Đơn kho chờ nhận + Danh sách hồ sơ lô (NFR-06, 0px UI)
        └── detail.html                  # [NEW] Chi tiết lô, bảo quản/ghi chú trước nhận, dòng hàng & nhật ký BR-17

tests/
├── unit/test_warehouse_lot_service.py           # [NEW] US1/US2/US3 unit + ThreadPoolExecutor concurrency
├── contract/test_warehouse_lot_api.py           # [NEW] API contracts, 400/409, RBAC matrix
└── integration/test_warehouse_lot_workflow.py   # [NEW] SSR workflows, form retention, PUB-04 BR-18 isolation
```

**Structure Decision**: Tái sử dụng trực tiếp hai model `WarehouseLot` & `WarehouseLotLine` đã khởi tạo từ `SAL-06`, mở rộng tách mô-đun `warehouse_repo.py` / `warehouse_service.py` / `api/v1/warehouse.py` / `web/warehouse.py` để làm nền sạch cho toàn chuỗi `WHS-01`..`WHS-06` và giữ tuyệt đối an toàn cho route công khai `/warehouse`.

## Complexity Tracking

Không có vi phạm Hiến pháp dự án nào cần ngoại lệ.
