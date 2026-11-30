# Implementation Plan: Điều chỉnh chứng từ kho đã xác nhận (WHS-05)

**Branch**: `031-warehouse-document-adjustment` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/spec.md)  
**Input**: Feature specification from `/specs/031-warehouse-document-adjustment/spec.md`

## Summary

Triển khai phân hệ **WHS-05 — Điều chỉnh chứng từ kho đã xác nhận** cho phép nhân viên kho (`WHS`) lập chứng từ đề nghị điều chỉnh `PENDING` (`INBOUND_DECREASE` giảm nhập thừa hoặc `OUTBOUND_RETURN` hoàn nhập xuất thừa) gắn chặt với chứng từ nguồn đã `POSTED` (`GRN-` hoặc `GIN-`) của đơn `IN_PROGRESS` / lô `IN_STORAGE` kèm lý do và bằng chứng tùy chọn (`PDF`/`JPG`/`PNG` ≤ `5 MB`), và cho phép Quản lý (`MGR`) rà soát hàng đợi để Chấp nhận (`POSTED`) hoặc Từ chối (`REJECTED`) với tái kiểm tra nguyên tử `BR-12`/`NEG-13`/`NFR-05`, tích hợp trực tiếp vào sổ chứng từ hợp nhất `WHS-04`, nhật ký kiểm toán `BR-17` và đếm `PENDING` chuẩn bị cho `WHS-06`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI 0.115+, SQLAlchemy 2.0 ORM, Pydantic v2)  
**Primary Dependencies**: FastAPI, SQLAlchemy, Jinja2 Templates, Bootstrap 5.3 + Bootstrap Icons 1.11+, GSAP (bundled local/static)  
**Storage**: SQLite (`Base.metadata.create_all`) + lưu tệp bằng chứng an toàn trên đĩa (`uploads/warehouse_adjustments/`)  
**Testing**: pytest + httpx / FastAPI `TestClient` (in-memory SQLite per-test transaction rollback)  
**Target Platform**: Web Application (SSR HTML + JSON REST API `/api/v1`)  
**Project Type**: Layered monolithic web application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: `< 2s` p95 cho tra cứu/hàng đợi điều chỉnh, `< 3s` p95 cho thao tác lập/phê duyệt nguyên tử (`NFR-04`)  
**Constraints**: Tuân thủ nghiêm ngặt `BR-10`, `BR-11`, `BR-12`, `BR-17`, `BR-18`, `NFR-01`, `NFR-05`, `NFR-07`, `NFR-12`, `NEG-13`, `0px` (`rounded-0`) BMW Design DNA, múi giờ `Asia/Ho_Chi_Minh`.  
**Scale/Scope**: Bổ sung 1 model mới (`WarehouseAdjustmentReceipt`), cập nhật `WarehouseAuditAction` (`BR-17`), mở rộng nhẹ `WHS-04` ledger cho `doc_type="ADJUSTMENT"`, 1 service + repo + schema set + API/Web routers + 3 Jinja2 templates.

## Constitution Check

*GATE: Passed both before Phase 0 research and post-Phase 1 design.*

- **Principle I (Design DNA & Interaction)**: Tất cả trang mới (`/warehouse-adjustments`, `/warehouse-lots/{lot_code}/adjustments/new`, `/warehouse-adjustments/{adjustment_code}`) kế thừa `base.html`, sử dụng `rounded-0` (`0px`), `#1c69d4` / `#1a2129`, Bootstrap Icons 1.11+, bảng `thead class="table-light"`, empty state `bi-inbox`, giữ input khi `400`, hiệu ứng GSAP tôn trọng `prefers-reduced-motion`. **PASS**.
- **Principle II (Domain Integrity & State Machine)**: Thực thi máy trạng thái `PENDING -> POSTED | REJECTED`, bất biến phiếu gốc `GRN-`/`GIN-`, kiểm tra 2 tầng `BR-12` (`remaining_adjustable` + đủ tồn giảm nhập) tại cả lập đề nghị và phê duyệt, chặn đổi đơn vị/chuyển lô/mở lại đơn `COMPLETED`/`CANCELLED`. **PASS**.
- **Principle III (TDD & Coverage)**: Viết test fail trước (`unit`, `contract`, `integration` bao phủ `NEG-13`, concurrency/idempotency, 7-role RBAC, `NFR-07`, `NFR-12`, `PUB-04` `BR-18`) trước khi viết/hoàn thiện implementation. **PASS**.
- **Principle IV (Security & Least Privilege)**: Phân tách `WHS` lập vs `MGR` duyệt (`NFR-01`), `SAL`/`DSP` chỉ đọc đối chiếu, chặn `FIN`/`ADM`/ẩn danh, tải bằng chứng qua RBAC endpoint, lọc XSS (`NFR-12`), không `print()` (dùng `get_logger`). **PASS**.
- **Principle V (Layered Architecture)**: Router chỉ validate/gọi Service/render; Service không nhận HTTP Request trực tiếp; mọi SQL/locking nằm ở Repository; Jinja2 không tính toán nghiệp vụ. **PASS**.
- **Principle VI (Transaction Atomicity & Concurrency)**: Dùng `_WAREHOUSE_LOCK` + DB transaction + CAS `status='PENDING' AND version=:v` + SQL `WHERE current_stock_quantity >= qty` để chống tồn âm và duyệt trùng/cạnh tranh (`NFR-05`). **PASS**.

## Project Structure

### Documentation (this feature)

```text
specs/031-warehouse-document-adjustment/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── warehouse-adjustment-api.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/
├── models/
│   ├── __init__.py                         # Export WarehouseAdjustmentReceipt, AdjustmentType, AdjustmentStatus
│   ├── warehouse_adjustment.py             # [NEW] WarehouseAdjustmentReceipt model & constraints
│   ├── warehouse_lot.py                    # Relationship adjustment_receipts
│   └── warehouse_lot_audit.py              # Add ADJUSTMENT_REQUESTED, ADJUSTMENT_APPROVED, ADJUSTMENT_REJECTED
├── schemas/
│   ├── warehouse_adjustment.py             # [NEW] Request/Response & queue filter Pydantic v2 schemas
│   └── warehouse_inventory.py              # Extend WarehouseDocumentLedgerItem doc_type to include ADJUSTMENT
├── repositories/
│   ├── warehouse_adjustment_repo.py        # [NEW] Queue, lot query, cumulative posted calc, CAS approve/reject, atomic stock update
│   └── warehouse_inventory_repo.py         # Eager-load adjustment_receipts for WHS-04 ledger
├── services/
│   ├── warehouse_inbound_service.py        # Reuse/expose shared NFR-07 evidence validation & storage helpers
│   ├── warehouse_adjustment_service.py     # [NEW] WHS-05 business rules BR-12/NEG-13/NFR-05/BR-17
│   └── warehouse_inventory_service.py      # Include POSTED/historical ADJUSTMENT entries in WHS-04 document_ledger
├── api/v1/
│   ├── api_router.py                       # Mount warehouse_adjustments router
│   └── warehouse_adjustments.py            # [NEW] JSON API endpoints + evidence upload/download
├── web/
│   └── warehouse_adjustments.py            # [NEW] SSR endpoints (/warehouse-adjustments*, /warehouse-lots/{lot_code}/adjustments*)
├── main.py                                 # Mount web_warehouse_adjustments router
└── templates/
    ├── base.html                           # Navbar link Điều Chỉnh Kho (WHS-05)
    └── warehouse/
        ├── detail.html                     # Nút Lập Điều Chỉnh + danh sách điều chỉnh của lô
        ├── inventory_detail.html           # Hiển thị ADJUSTMENT trong Sổ Chứng Từ Hợp Nhất (WHS-04)
        ├── adjustments_list.html           # [NEW] Hàng đợi phê duyệt MGR & tra cứu lịch sử điều chỉnh
        ├── adjustment_form.html            # [NEW] Form lập đề nghị điều chỉnh + tải bằng chứng NFR-07
        └── adjustment_detail.html          # [NEW] Chi tiết đối chiếu nguồn & nút Chấp nhận/Từ chối cho MGR

tests/
├── conftest.py                             # Mount web_warehouse_adjustments_router on test_app
├── unit/
│   └── test_warehouse_adjustment_service.py     # [NEW] BR-12, NEG-13, concurrency/idempotency, evidence NFR-07
├── contract/
│   └── test_warehouse_adjustment_api.py         # [NEW] API contracts, 400/403/404/409, RBAC matrix, evidence download
└── integration/
    └── test_warehouse_adjustment_workflow.py    # [NEW] SSR WHS propose -> MGR approve/reject -> WHS-04 ledger & PUB-04 isolation
```

**Structure Decision**: Kế thừa trọn vẹn cấu trúc phân tầng đơn khối (`src/models`, `src/schemas`, `src/repositories`, `src/services`, `src/api/v1`, `src/web`, `src/templates/warehouse`) đã ổn định ở `WHS-01..WHS-04`, bổ sung một số trường mở rộng tối thiểu vào `WarehouseLotAuditLog` và `WHS-04` ledger để khép kín vòng đời chứng từ kho.

## Complexity Tracking

Không có vi phạm Hiến pháp. Mọi tái sử dụng và mở rộng (như chia sẻ kiểm tra tệp `NFR-07` và bổ sung `ADJUSTMENT` vào `WHS-04` ledger) đều giữ nguyên phạm vi cục bộ, không tạo lớp trừu tượng dư thừa.
