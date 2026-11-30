# Implementation Plan: WHS-03 — Lập và xác nhận phiếu xuất từng phần (Warehouse Partial Outbound Release)

**Branch**: `029-warehouse-outbound-release` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/spec.md)

**Input**: Feature specification from `/specs/029-warehouse-outbound-release/spec.md`

## Summary

Triển khai module **WHS-03 — Lập và xác nhận phiếu xuất từng phần** nối tiếp `WHS-01` & `WHS-02`:
1. Tạo 2 bảng mới `WarehouseOutboundReceipt` (`warehouse_outbound_receipts`, `GIN-YYYYMMDD-XXXXXX`) & `WarehouseOutboundReceiptLine` (`warehouse_outbound_receipt_lines`), mở rộng `WarehouseLotLine.total_issued_quantity` (`Integer DEFAULT 0 CHECK >= 0`), bổ sung 4 action kiểm toán xuất vào `WarehouseAuditAction` (`RELEASE_DRAFT_CREATED`, `RELEASE_DRAFT_UPDATED`, `RELEASE_CANCELLED`, `RELEASE_POSTED`), kèm auto-migration SQLite an toàn trong `src/main.py`.
2. Xây dựng `WarehouseOutboundRepository` & `WarehouseOutboundService` tách lớp sạch: `DRAFT` không trừ và không giữ trước tồn (hiển thị tồn hiện tại kèm cảnh báo kiểm tra lại lúc xác nhận); kiểm tra chặt chẽ quan hệ lô–dòng–đơn (`BR-10`); kiểm soát đơn vận tải liên kết tùy chọn (`FREIGHT`, cùng khách hàng, chưa `CANCELLED`, điểm lấy tại kho, tối đa 1 đơn/phiếu, không tự tạo/đổi trạng thái chuyến); giữ lô `IN_STORAGE` và đơn `IN_PROGRESS` ngay cả khi tồn về `0` cho tới `WHS-06`.
3. Xác nhận `POSTED` nguyên tử bằng shared `_WAREHOUSE_LOCK` + Conditional Receipt Lock (`status='DRAFT' AND version=:v`) + Atomic Per-Line Stock Guard (`current_stock_quantity >= issued_quantity`): nếu bất kỳ dòng nào thiếu tồn hoặc cạnh tranh thua -> `db.rollback()`, giữ nguyên phiếu ở `DRAFT`, trả `409 Conflict` kèm tồn kho mới nhất của từng dòng; xác nhận lặp trả idempotent an toàn (`NFR-05`).
4. Cung cấp API REST `/api/v1/warehouse/*` (`/docs`), giao diện SSR `/warehouse-lots/{lot_code}/outbound-receipts/*` và khu vực phiếu xuất trên `src/templates/warehouse/detail.html` tuân thủ chuẩn `0px` (`rounded-0`), phân quyền `WHS` vs `DSP/SAL/MGR` chỉ đọc (`NFR-01`) và cô lập `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.13 / 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12 (`src/static/css/theme.css`)

**Storage**: SQLite (`freight_dev.db` dev / in-memory SQLite test, auto-migration tại `src/main.py`)

**Testing**: `pytest` + FastAPI `TestClient` (`httpx`) — unit (`ThreadPoolExecutor`), contract API, integration SSR + `PUB-04`

**Target Platform**: Linux / Windows Web Server (Uvicorn)

**Project Type**: Layered Full-Stack Web Application (REST JSON API `/api/v1/*` + SSR Jinja2 Web Routers)

**Performance Goals**: `< 2s` cho thao tác lập `DRAFT`, xác nhận `POSTED` cạnh tranh, sửa/hủy nháp và tra cứu danh sách/chi tiết phiếu xuất

**Constraints**: Tuân thủ Hiến pháp v1.2.1 & `AGENTS.md`: dùng chung `_WAREHOUSE_LOCK`, không trừ/giữ tồn trên `DRAFT`, không bao giờ âm tồn (`current_stock_quantity >= 0`), không tự hoàn tất lô/đơn khi tồn về `0`, không đặt route dưới `/warehouse` công khai, zero `print()`, tuyệt đối `0px` border-radius (`rounded-0`), cô lập `BR-18` trên `PUB-04`

**Scale/Scope**: 1 model module mới (`src/models/warehouse_outbound.py`), cập nhật `warehouse_lot.py`/`warehouse_lot_audit.py`/`models/__init__.py`/`main.py`, 1 schema module mới (`src/schemas/warehouse_outbound.py`) + mở rộng `src/schemas/warehouse.py`, 1 repository mới (`src/repositories/warehouse_outbound_repo.py`), 1 service mới (`src/services/warehouse_outbound_service.py`) + cập nhật `warehouse_service.py`, 2 router mới (`src/api/v1/warehouse_outbound.py`, `src/web/warehouse_outbound.py`), 2 template mới (`src/templates/warehouse/outbound_form.html`, `outbound_detail.html`) + cập nhật `detail.html`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture**: **PASS** — Router (`api/v1/warehouse_outbound.py`, `web/warehouse_outbound.py`) chỉ parse Pydantic/Form và gọi `WarehouseOutboundService`; toàn bộ SQLAlchemy query/update nằm trong `WarehouseOutboundRepository`; không SQL hay nghiệp vụ trong Router hoặc Template.
- **II. State Machine Integrity & Immutable Audit Trail**: **PASS** — Phiếu xuất tuân theo `DRAFT -> POSTED` / `DRAFT -> CANCELLED`; `POSTED` khóa sửa/hủy/sửa liên kết (`WHS-05`); xuất về `0` giữ nguyên `IN_STORAGE`/`IN_PROGRESS`; ghi `WarehouseLotAuditLog` cho mọi hành động (`BR-17`).
- **III. Strict Concurrency & ACID Booking / Locking**: **PASS** — Dùng chung `_WAREHOUSE_LOCK` với `WHS-01`/`WHS-02` + Conditional Receipt Lock + Per-line Atomic Stock Check `current_stock_quantity >= issued_quantity`; cạnh tranh thua rollback hoàn toàn, giữ `DRAFT` kèm tồn mới (`NFR-05`); re-confirm `POSTED` lũy đẳng.
- **IV. Test-Driven Verification (TDD)**: **PASS** — Viết trước unit (`ThreadPoolExecutor` competing releases, zero-stock open lot, cross-lot forgery rejection), contract API (`409` insufficient stock, transport validation, RBAC matrix), và SSR + `PUB-04` `BR-18` tests trước khi cài đặt từng story.
- **V. Security, Observability & Simplicity**: **PASS** — Dùng `get_logger(...)` (0 `print()`), `ServiceRequestService.sanitize_plain_text()` (`NFR-12`), transport summary allowlist không rò rỉ dữ liệu khách hàng cho `WHS`.
- **VI. Unified Precision UI/UX Design System**: **PASS** — Kế thừa `base.html`, `theme.css`, `0px` (`rounded-0`), Bootstrap Icons 1.11+, `thead class="table-light"`, `bi-inbox` empty states, modal xác nhận `POSTED`/`CANCELLED`, giữ nguyên input form khi `400/409`, ẩn nút thao tác với `DSP`/`SAL`/`MGR`.

*(Re-check Post-Phase 1 Design: Toàn bộ thiết kế tại [research.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md) và [contracts/warehouse-outbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/contracts/warehouse-outbound-api.md) đạt 6/6 cổng Hiến pháp.)*

## Project Structure

### Documentation (this feature)

```text
specs/029-warehouse-outbound-release/
├── spec.md                                   # Đặc tả WHS-03
├── checklists/requirements.md                # Checklist chất lượng (16/16)
├── plan.md                                   # Tài liệu này (/speckit-plan)
├── research.md                               # Phase 0 research & technical decisions
├── data-model.md                             # Phase 1 entities, state machine & DTOs
├── quickstart.md                             # Phase 1 end-to-end validation guide
└── contracts/
    └── warehouse-outbound-api.md             # Phase 1 API, SSR & RBAC/BR-18 contracts
```

### Source Code (repository root)

```text
src/
├── main.py                                   # Auto-migrate total_issued_quantity, ck_warehouse_lot_audit_action_valid + mount web_warehouse_outbound_router
├── models/
│   ├── __init__.py                           # Export OutboundReceiptStatus, WarehouseOutboundReceipt, WarehouseOutboundReceiptLine
│   ├── warehouse_lot.py                      # Thêm total_issued_quantity, relationship outbound_receipts
│   ├── warehouse_lot_audit.py                # Mở rộng WarehouseAuditAction thêm RELEASE_DRAFT_CREATED/UPDATED, RELEASE_CANCELLED, RELEASE_POSTED
│   └── warehouse_outbound.py                 # [NEW] WarehouseOutboundReceipt & WarehouseOutboundReceiptLine
├── schemas/
│   ├── warehouse.py                          # Mở rộng LotLine/UnitTotal/LotDetail với total_issued_quantity, open_draft_outbound_count, can_create_outbound, outbound_receipts
│   └── warehouse_outbound.py                 # [NEW] OutboundReceiptDraftRequest, Confirm/Cancel, Detail, Summary & OutboundTransportSummary
├── repositories/
│   ├── warehouse_repo.py                     # Eager load outbound_receipts trên detail query
│   └── warehouse_outbound_repo.py            # [NEW] Data access + atomic stock decrement guard (current_stock >= qty) + audit helpers
├── services/
│   ├── warehouse_service.py                  # Tích hợp outbound_receipts & total_issued_quantity vào LotDetail
│   └── warehouse_outbound_service.py         # [NEW] Nghiệp vụ WHS-03 (DRAFT CRUD, BR-10, transport link check, atomic POSTED & idempotency)
├── api/v1/
│   ├── api_router.py                         # Mount warehouse_outbound_router
│   └── warehouse_outbound.py                 # [NEW] JSON API /api/v1/warehouse/* cho outbound-receipts & transport-candidates
├── web/
│   └── warehouse_outbound.py                 # [NEW] SSR /warehouse-lots/{lot_code}/outbound-receipts/*
└── templates/
    └── warehouse/
        ├── detail.html                       # Bổ sung bảng Phiếu Xuất Kho (WHS-03), cột Đã Xuất, badge DRAFT xuất mở (WHS-06)
        ├── outbound_form.html                # [NEW] Biểu mẫu TPL-WHS-001 lập/sửa phiếu xuất DRAFT (0px UI, cảnh báo không giữ tồn)
        └── outbound_detail.html              # [NEW] Chi tiết phiếu xuất, tồn kho hiện tại từng dòng, nút/modal Xác nhận POSTED & Hủy DRAFT

tests/
├── unit/test_warehouse_outbound_service.py          # [NEW] US1/US2/US3 unit + ThreadPoolExecutor competing release concurrency
├── contract/test_warehouse_outbound_api.py          # [NEW] API contracts, 409 stock conflict, transport order validation, RBAC matrix
└── integration/test_warehouse_outbound_workflow.py  # [NEW] SSR workflows, form retention, 409 refreshed stock display, PUB-04 BR-18
```

**Structure Decision**: Bổ sung module `warehouse_outbound*` song song với `warehouse*` (`WHS-01`) và `warehouse_inbound*` (`WHS-02`), chia sẻ `_WAREHOUSE_LOCK` và bảng `warehouse_lots`/`warehouse_lot_lines`/`warehouse_lot_audits` để bảo đảm tính đồng bộ tuyệt đối giữa nhập – xuất – kiểm đếm – khóa dòng hàng.

## Complexity Tracking

Không có vi phạm Hiến pháp dự án nào cần ngoại lệ.
