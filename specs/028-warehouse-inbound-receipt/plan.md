# Implementation Plan: WHS-02 — Lập và xác nhận phiếu nhập kho (Warehouse Inbound Receipt)

**Branch**: `028-warehouse-inbound-receipt` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/spec.md)

**Input**: Feature specification from `/specs/028-warehouse-inbound-receipt/spec.md`

## Summary

Triển khai module **WHS-02 — Lập và xác nhận phiếu nhập kho** nối tiếp nền tảng `WHS-01`, bảo đảm toàn vẹn tồn kho, máy trạng thái lô/đơn và khả năng nhập nhiều đợt (`E2E-03`):
1. Bổ sung 2 bảng chứng từ mới `WarehouseInboundReceipt` (`warehouse_inbound_receipts`) & `WarehouseInboundReceiptLine` (`warehouse_inbound_receipt_lines`), mở rộng `WarehouseLot` (`first_inbound_at`), `WarehouseLotLine` (`total_received_quantity`), và bổ sung 4 action mới vào `WarehouseAuditAction` (`RECEIPT_DRAFT_CREATED`, `RECEIPT_DRAFT_UPDATED`, `RECEIPT_CANCELLED`, `RECEIPT_POSTED`) kèm auto-migration SQLite an toàn tại `src/main.py`.
2. Xây dựng tầng `WarehouseInboundRepository` & `WarehouseInboundService` tách bạch tuyệt đối logic nghiệp vụ: khởi tạo `DRAFT` chỉ từ đơn/lô chưa `COMPLETED`/`CANCELLED` (`CONFIRMED`/`IN_PROGRESS` & `WAITING_RECEIPT`/`IN_STORAGE`), sửa/hủy chỉ trên `DRAFT`, kiểm tra quy tắc chênh lệch (`BR-12`) mà không thay đổi số dự kiến hoặc giá đơn, xác thực tệp bằng chứng `PDF`/`JPG`/`PNG <= 5 MB` bằng magic bytes (`NFR-07`) lưu ngoài `/static/` tại `storage/warehouse_evidence`.
3. Xác nhận `POSTED` trong giao dịch nguyên tử kết hợp `_WAREHOUSE_LOCK` + Conditional Version Update (`NFR-05`): tăng `current_stock_quantity` và `total_received_quantity` đúng 1 lần, khóa `item_code`/`counting_unit` (`has_transactions = True`), tự động chuyển lô `WAITING_RECEIPT -> IN_STORAGE` và đơn `CONFIRMED -> IN_PROGRESS` ở đợt nhập đầu tiên, đồng thời xử lý idempotent khi xác nhận lặp và chặn mọi cập nhật một phần khi dữ liệu lỗi.
4. Cung cấp API REST `/api/v1/warehouse/*` (Swagger UI `/docs`), giao diện SSR `/warehouse-lots/{lot_code}/receipts/*` và khu vực phiếu nhập trên `/warehouse-lots/{lot_code}` tuân thủ tuyệt đối `0px` Design System, phân quyền `WHS` thao tác vs `SAL`/`MGR`/`DSP` chỉ đọc (`NFR-01`) và cô lập hoàn toàn chi tiết chứng từ khỏi `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.13 / 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12 (`src/static/css/theme.css`)

**Storage**: SQLite (`freight_dev.db` dev / in-memory SQLite test, auto-migration tại `src/main.py`) + Local protected filesystem `storage/warehouse_evidence/` cho bằng chứng `NFR-07`

**Testing**: `pytest` + FastAPI `TestClient` (`httpx`) — unit (`tests/unit/`), contract (`tests/contract/`), integration SSR + `PUB-04` (`tests/integration/`)

**Target Platform**: Linux / Windows Web Server (Uvicorn)

**Project Type**: Layered Full-Stack Web Application (REST JSON API `/api/v1/*` + SSR Jinja2 Web Routers)

**Performance Goals**: `< 2s` cho thao tác lập `DRAFT`, xác nhận `POSTED`, tải danh sách/chi tiết phiếu nhập và tải tệp bằng chứng `NFR-07`

**Constraints**: Tuân thủ Hiến pháp dự án v1.2.1 & `AGENTS.md`: dùng chung `_WAREHOUSE_LOCK` với `WHS-01`, không đặt route dưới `/warehouse` công khai, zero `print()`, `0px` border-radius (`rounded-0`), giữ nguyên input form khi lỗi 400, không tự sửa `planned_quantity`/`locked_amount_vnd` (`BR-12`), không trộn đơn vị (`FAQ-WHS-001`), không rò rỉ dữ liệu phiếu nhập ra `PUB-04` (`BR-18`)

**Scale/Scope**: 1 model file mới (`src/models/warehouse_inbound.py`), mở rộng `warehouse_lot.py` & `warehouse_lot_audit.py` & `config.py` & `main.py`, 1 schema module mới (`src/schemas/warehouse_inbound.py`) + cập nhật `src/schemas/warehouse.py`, 1 repository mới (`src/repositories/warehouse_inbound_repo.py`), 1 service mới (`src/services/warehouse_inbound_service.py`) + đồng bộ `warehouse_service.py`, 2 router mới (`src/api/v1/warehouse_inbound.py`, `src/web/warehouse_inbound.py`), 2 template mới (`src/templates/warehouse/receipt_form.html`, `receipt_detail.html`) + cập nhật `detail.html`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture**: **PASS** — Router (`api/v1/warehouse_inbound.py`, `web/warehouse_inbound.py`) chỉ parse Pydantic/Form/`UploadFile` và gọi `WarehouseInboundService`; toàn bộ SQLAlchemy query/update nằm trong `WarehouseInboundRepository`; không SQL hay logic nghiệp vụ trong Router hoặc Template Jinja2.
- **II. State Machine Integrity & Immutable Audit Trail**: **PASS** — Phiếu nhập tuân thủ `DRAFT -> POSTED` / `DRAFT -> CANCELLED`; phiếu `POSTED`/`CANCELLED` bất biến (hướng dẫn sang `WHS-05`); lần nhập đầu đồng bộ lô `WAITING_RECEIPT -> IN_STORAGE` và đơn `CONFIRMED -> IN_PROGRESS`; khóa danh tính dòng (`has_transactions=True`); ghi `WarehouseLotAuditLog` cho toàn bộ vòng đời (`BR-17`).
- **III. Strict Concurrency & ACID Booking / Locking**: **PASS** — Dùng chung `_WAREHOUSE_LOCK` với `WHS-01` + Conditional `UPDATE` (`status='DRAFT' AND version=:v`) + giao dịch nguyên tử; re-confirm `POSTED` trả idempotent không cộng tồn hai lần; hai phiếu khác nhau chạy song song cộng tồn chính xác không mất cập nhật (`NFR-05`).
- **IV. Test-Driven Verification (TDD)**: **PASS** — Viết trước và chạy đầy đủ unit (`ThreadPoolExecutor` concurrency, variance rule `BR-12`, partial failure rollback), contract API (`201/200/400/401/403/404/409`, `NFR-07` magic bytes), và integration SSR + form retention + `PUB-04` `BR-18`.
- **V. Security, Observability & Simplicity**: **PASS** — Dùng `get_logger(...)` (0 `print()`), `ServiceRequestService.sanitize_plain_text()` (`NFR-12`), lưu file bằng chứng ngoài `/static/` và bảo vệ tải xuống qua RBAC, tái sử dụng hạ tầng `WarehouseLot` & `WarehouseLotAuditLog`.
- **VI. Unified Precision UI/UX Design System**: **PASS** — Kế thừa `base.html`, `theme.css`, `0px` (`rounded-0`), Bootstrap Icons 1.11+, `thead class="table-light"`, `bi-inbox` empty states, modal xác nhận `POSTED`/`CANCELLED`, nút thao tác chỉ hiện với `WHS`.

*(Re-check Post-Phase 1 Design: Thiết kế trong [research.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md) và [contracts/warehouse-inbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/contracts/warehouse-inbound-api.md) đạt 6/6 cổng Hiến pháp.)*

## Project Structure

### Documentation (this feature)

```text
specs/028-warehouse-inbound-receipt/
├── spec.md                                   # Đặc tả WHS-02
├── checklists/requirements.md                # Checklist chất lượng (16/16)
├── plan.md                                   # Tài liệu này (/speckit-plan)
├── research.md                               # Phase 0 research & technical decisions
├── data-model.md                             # Phase 1 entities, state machine & DTOs
├── quickstart.md                             # Phase 1 end-to-end validation guide
└── contracts/
    └── warehouse-inbound-api.md              # Phase 1 API, SSR & RBAC/BR-18 contracts
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                             # Thêm WAREHOUSE_EVIDENCE_UPLOAD_DIR (storage/warehouse_evidence)
├── main.py                                   # Auto-migrate first_inbound_at, total_received_quantity, ck_warehouse_lot_audit_action_valid + mount web_warehouse_inbound_router
├── models/
│   ├── __init__.py                           # Export WarehouseInboundReceipt, WarehouseInboundReceiptLine, InboundReceiptStatus
│   ├── warehouse_lot.py                      # Thêm first_inbound_at, total_received_quantity, relationship inbound_receipts
│   ├── warehouse_lot_audit.py                # Mở rộng WarehouseAuditAction thêm RECEIPT_DRAFT_CREATED/UPDATED, RECEIPT_CANCELLED, RECEIPT_POSTED
│   └── warehouse_inbound.py                  # [NEW] WarehouseInboundReceipt & WarehouseInboundReceiptLine
├── schemas/
│   ├── warehouse.py                          # Mở rộng LotLine/UnitTotal/LotDetail với total_received_quantity, variance, open_draft_receipt_count, inbound_receipts
│   └── warehouse_inbound.py                  # [NEW] InboundReceiptDraftRequest, Confirm/Cancel requests, Detail & Summary DTOs
├── repositories/
│   └── warehouse_inbound_repo.py             # [NEW] Data access + conditional confirm lock + atomic stock update + audit helpers
├── services/
│   ├── warehouse_service.py                  # Chia sẻ _WAREHOUSE_LOCK, tích hợp danh sách inbound_receipts & variance vào LotDetail
│   └── warehouse_inbound_service.py          # [NEW] Nghiệp vụ WHS-02 (DRAFT CRUD, NFR-07 evidence, BR-12 variance, atomic POSTED & idempotency)
├── api/v1/
│   ├── api_router.py                         # Mount warehouse_inbound_router
│   └── warehouse_inbound.py                  # [NEW] JSON API /api/v1/warehouse/lots/{lot_code}/inbound-receipts & /inbound-receipts/{receipt_code}/*
├── web/
│   └── warehouse_inbound.py                  # [NEW] SSR /warehouse-lots/{lot_code}/receipts/*
└── templates/
    └── warehouse/
        ├── detail.html                       # Bổ sung bảng Phiếu Nhập Kho (WHS-02), cảnh báo nháp mở (WHS-06), cột Thực Nhận / Chênh Lệch
        ├── receipt_form.html                 # [NEW] Biểu mẫu TPL-WHS-001 lập & sửa phiếu nhập DRAFT (0px UI, giữ dữ liệu khi lỗi)
        └── receipt_detail.html               # [NEW] Chi tiết phiếu nhập, bằng chứng NFR-07, nút/modal Xác nhận POSTED & Hủy DRAFT

tests/
├── unit/test_warehouse_inbound_service.py           # [NEW] US1/US2/US3 unit + ThreadPoolExecutor concurrency + NFR-05/BR-12
├── contract/test_warehouse_inbound_api.py           # [NEW] API contracts, NFR-07 file signatures, 400/409/401/403 RBAC matrix
└── integration/test_warehouse_inbound_workflow.py   # [NEW] SSR multi-batch E2E, form retention, PUB-04 BR-18 isolation
```

**Structure Decision**: Bổ sung module `warehouse_inbound*` song song với `warehouse*` (`WHS-01`) để giữ kích thước file gọn nhẹ, dễ bảo trì (`AGENTS.md` / clean architecture), tái sử dụng nguyên trạng `_WAREHOUSE_LOCK`, `WarehouseLot`, `WarehouseLotLine`, `WarehouseLotAuditLog` và chuẩn `NFR-07` magic-byte file storage của hệ thống.

## Complexity Tracking

Không có vi phạm Hiến pháp dự án nào cần ngoại lệ.
