# Implementation Plan: Ghi Nhận và Duyệt Phụ Phí Phát Sinh Trên Đơn (SAL-08)

**Branch**: `020-order-surcharges` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/spec.md)  
**Input**: Feature specification from `/specs/020-order-surcharges/spec.md`

## Summary

Triển khai module **SAL-08: Ghi nhận và duyệt phụ phí phát sinh trên đơn** gắn chặt với đơn dịch vụ (`SAL-06`/`SAL-07`) và quy trình kết thúc vận hành (`TRN-04`):
1. Mở rộng `UserRole` (`WHS`, `FIN`), bổ sung cột `ServiceOrder.collected_amount_vnd` (read-only cache phục vụ `PAID -> PARTIALLY_PAID`), các audit action phụ phí và tạo model `ServiceOrderSurcharge` (`src/models/order_surcharge.py`) lưu bằng chứng `NFR-07` ngoài `/static` (`SURCHARGE_EVIDENCE_UPLOAD_DIR`).
2. Xây dựng `SurchargeRepository` & `SurchargeService`: thực thi phân quyền đề nghị theo phạm vi (`SAL` tất cả, `DSP` `FREIGHT`/`RENTAL`, `WHS` `WAREHOUSE`, chặn `FIN`/`ADM`/`MGR`), khóa đề nghị sau `COMPLETED`/`CANCELLED`, phê duyệt một chiều của `MGR` (`APPROVED`/`REJECTED`) với optimistic version locking chống cộng tiền hai lần (`BR-13`), tải bằng chứng `NFR-07` (`nosniff`), và chặn `DeliveryService.complete_trip` khi đơn liên kết còn phụ phí `PENDING`.
3. Tích hợp tổng phụ phí `APPROVED` vào `ServiceOrderService._compute_financial_summary()` (`BR-13` & `PAID -> PARTIALLY_PAID`), cung cấp REST API `/api/v1/sales/surcharges*` + `/api/v1/sales/orders/{code}/surcharges`, SSR `/sales/surcharges*`, menu **Phụ Phí** trên `base.html`, khu vực phụ phí ngay trong `sales/orders/detail.html`, và giữ sạch `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (thực tế Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, `python-multipart`  
**Storage**: SQLite (`Base.metadata.create_all()` tạo bảng `service_order_surcharges`; auto-migration thêm `collected_amount_vnd` trên `service_orders` ở `src/main.py`)  
**Testing**: pytest + FastAPI `TestClient` (unit role scoping / `BR-13` `PAID -> PARTIALLY_PAID` / double-approve / `NFR-07`, contract API, integration SSR + `TRN-04` pending-surcharge completion block + `PUB-04` `BR-18`)  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Đáp ứng `NFR-04` & `NFR-06` (`1366×768` không tràn ngang)  
**Constraints**: Hiến pháp dự án v1.2.1 (`0px` border-radius, số nguyên VND tuyệt đối, cấm `print()`, RBAC tầng backend `NFR-01`, kiểm tra magic bytes & lưu ngoài `/static` `NFR-07`, làm sạch văn bản `NFR-12`, cách ly `BR-18`)  
**Scale/Scope**: Bổ sung `order_surcharge.py`, `order_surcharge_repo.py`, `surcharge_service.py`, API/Web routers `sales_surcharges.py`, templates `sales/surcharges/list.html`, mở rộng `sales/orders/detail.html` & `delivery_service.py`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Logic kiểm tra phạm vi vai trò, tính `NFR-07`, duyệt `MGR` và tính `BR-13` đặt tại `SurchargeService` & `ServiceOrderService`; truy vấn đặt tại `SurchargeRepository`. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Chuyển trạng thái một chiều `PENDING -> APPROVED | REJECTED`, cấm sửa/xóa sau xử lý, ghi `ServiceOrderAuditLog` (`BR-17`), chặn `TRN-04` hoàn tất khi còn `PENDING`. |
| III. Strict Concurrency & ACID | PASS | Dùng `WHERE id = :id AND version = :ver AND status = 'PENDING'` + rollback xóa tệp bằng chứng khi lỗi DB; chống cộng tiền lần hai khi duyệt lặp/đồng thời. |
| IV. Test-Driven Verification (TDD) | PASS | Bao phủ đầy đủ unit (`test_order_surcharge_service.py`), contract API (`test_sales_surcharges_api.py`), và integration SSR + `TRN-04` block (`test_sales_surcharges_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | Tái sử dụng `QuoteService._validate_evidence_payload` (`NFR-07`), `nosniff`, RBAC từng loại đơn (`NFR-01`), `logging`, làm sạch `NFR-12`, cách ly `PUB-04` (`BR-18`). |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Kế thừa `base.html`, `0px` border-radius, `thead.table-light`, giữ form nhập phụ phí khi `400`/`409`, chỉ hiển thị nút duyệt với `MGR`. |

## Project Structure

### Documentation (this feature)

```text
specs/020-order-surcharges/
├── plan.md                                     # Kế hoạch triển khai này
├── research.md                                 # Thiết kế phân quyền loại đơn, BR-13 & chặn hoàn tất PENDING
├── data-model.md                               # Bảng service_order_surcharges, UserRole WHS/FIN & DTOs
├── quickstart.md                               # Kịch bản xác minh E2E
└── contracts/
    └── sales-surcharges-contract.yaml          # Hợp đồng OpenAPI cho SAL-08
```

### Source Code (repository root)

```text
src/
├── core/config.py                              # Thêm SURCHARGE_EVIDENCE_UPLOAD_DIR (storage/surcharge_evidence)
├── main.py                                     # Auto-migrate service_orders.collected_amount_vnd + mount web_sales_surcharges_router
├── models/
│   ├── __init__.py                             # Export ServiceOrderSurcharge, SurchargeStatus
│   ├── user.py                                 # Bổ sung UserRole.WHS & UserRole.FIN
│   ├── service_order.py                        # Bổ sung collected_amount_vnd, surcharges relationship & SURCHARGE_* audit actions
│   └── order_surcharge.py                      # [NEW] ServiceOrderSurcharge & SurchargeStatus
├── schemas/
│   ├── order_surcharge.py                      # [NEW] SurchargeCreateRequest, SurchargeDecisionRequest, OrderSurchargeItem
│   └── service_order.py                        # Mở rộng ServiceOrderDetail.surcharges, .pending_surcharges_count, .can_request_surcharge
├── repositories/
│   ├── order_surcharge_repo.py                 # [NEW] Truy vấn lọc/phân trang, sum approved, count pending & review version lock
│   └── service_order_repo.py                   # Eager-load ServiceOrder.surcharges
├── services/
│   ├── surcharge_service.py                    # [NEW] Nghiệp vụ đề nghị, duyệt MGR, tải bằng chứng NFR-07, chặn hoàn tất
│   ├── service_order_service.py                # Tích hợp sum APPROVED vào BR-13, PAID -> PARTIALLY_PAID, gắn surcharges trên detail
│   └── delivery_service.py                     # Gọi SurchargeService chặn complete_trip nếu đơn liên kết còn PENDING
├── api/v1/
│   ├── api_router.py                           # Mount sales_surcharges_router
│   └── sales_surcharges.py                     # [NEW] Endpoints đề nghị, danh sách, duyệt MGR & tải bằng chứng
├── web/
│   └── sales_surcharges.py                     # [NEW] SSR /sales/surcharges, đề nghị trên đơn, duyệt/từ chối MGR & tải bằng chứng
└── templates/
    ├── base.html                               # Bổ sung menu Phụ Phí cho MGR/SAL/DSP/WHS/FIN
    └── sales/
        ├── surcharges/
        │   └── list.html                       # [NEW] Trung tâm duyệt & theo dõi phụ phí (MGR duyệt / từ chối, lọc PENDING)
        └── orders/
            └── detail.html                     # Khu vực phụ phí trên đơn (form đề nghị theo quyền & bảng lịch sử/duyệt MGR)

tests/
├── conftest.py                                 # Mount web_sales_surcharges_router & thêm whs/fin users (hoặc fixture tương ứng)
├── unit/test_order_surcharge_service.py        # [NEW] Role scope, NFR-07, BR-13 PAID->PARTIALLY_PAID, chống cộng trùng, chặn COMPLETED
├── contract/test_sales_surcharges_api.py       # [NEW] OpenAPI contract, RBAC 401/403, 400 validation, 409 duyệt đồng thời
└── integration/test_sales_surcharges_workflow.py # [NEW] SSR WHS/DSP/SAL đề nghị -> MGR duyệt -> công nợ BR-13 -> TRN-04 unblock -> PUB-04 isolation
```

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án.
