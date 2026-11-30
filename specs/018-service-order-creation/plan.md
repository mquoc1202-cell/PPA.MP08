# Implementation Plan: Xác Nhận Báo Giá và Tạo Đơn Dịch Vụ (SAL-06)

**Branch**: `018-service-order-creation` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/spec.md)  
**Input**: Feature specification from `/specs/018-service-order-creation/spec.md`

## Summary

Triển khai module **SAL-06: Xác nhận báo giá và tạo đơn dịch vụ** hoàn tất luồng chuyển đổi từ báo giá thương mại sang đơn hàng chính thức và bản ghi vận hành ban đầu cho cả 3 dịch vụ:
1. Tạo các thực thể `ServiceOrder`, `ServiceOrderLine`, `ServiceOrderAuditLog` (`service_orders`, `service_order_lines`, `service_order_audit_logs`), cùng các thực thể vận hành khởi tạo còn thiếu theo SRS Mục 4.2 & 5 là `RentalRecord` (`UNASSIGNED`) và `WarehouseLot`/`WarehouseLotLine` (`WAITING_RECEIPT`, giữ nguyên kiểm soát `BR-10`/`BR-11`), trong khi luồng `FREIGHT` khởi tạo `Trip` (`UNASSIGNED`) tái sử dụng trực tiếp mô hình từ `TRN-01`/`TRN-04`.
2. Xây dựng `ServiceOrderService` + `ServiceOrderRepository` thực thi giao dịch nguyên tử (`NFR-05`): hỗ trợ xác nhận từ báo giá `SENT` còn hạn (đồng thời ghi `ACCEPTED` + bằng chứng `NFR-07`) hoặc từ báo giá đã `ACCEPTED` (`SAL-05`), khóa bản chụp khách hàng (`OrderCustomerSnapshot`), bản chụp giá/dòng phí/phạm vi, ngày đến hạn thanh toán, chuyển `ServiceRequest` sang `CONFIRMED`, và bảo đảm `BR-05` mỗi yêu cầu tối đa 1 đơn kể cả khi gửi lặp hoặc đồng thời xác nhận (`UNIQUE(service_request_id)` + idempotency + lock).
3. Cung cấp REST API `/api/v1/sales/quotes/{quote_code}/confirm-order` & `/api/v1/sales/orders*`, giao diện SSR `/sales/orders*` (`list.html`, `confirm.html`, `detail.html`), menu `Đơn Dịch Vụ` trong `base.html`, nút `Xác Nhận Tạo Đơn` trên báo giá (`SAL`), thực thi `NFR-01` và giữ an toàn `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (cài đặt thực tế Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, `python-multipart`  
**Storage**: SQLite (`Base.metadata.create_all()` tạo 5 bảng mới: `rental_records`, `warehouse_lots`, `warehouse_lot_lines`, `service_orders`, `service_order_lines`, `service_order_audit_logs`)  
**Testing**: pytest + httpx / FastAPI `TestClient` + đa luồng / giả lập xác nhận cạnh tranh (`BR-05`)  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Tuân thủ `NFR-04` & `NFR-06` (`1366×768` không tràn ngang)  
**Constraints**: Hiến pháp dự án v1.2.1 (`0px` border-radius, giao dịch nguyên tử `NFR-05`, không dùng `float` tính tiền, cấm `print()`, tách trạng thái chung vs chi tiết SRS 4.2, bảo mật `NFR-07`, không lộ giá/hạn thu qua `PUB-04`)  
**Scale/Scope**: Bổ sung models đơn hàng & vận hành thuê/kho, `ServiceOrderRepository`, `ServiceOrderService`, API router `sales_orders.py`, SSR router `sales_orders.py` và 3 template Jinja2.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Logic kiểm tra điều kiện 3 loại dịch vụ, khóa snapshot khách hàng/giá và khởi tạo `Trip`/`RentalRecord`/`WarehouseLot` đặt tại `ServiceOrderService`; truy vấn đặt tại `ServiceOrderRepository`. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Chuyển đúng `Quote → ACCEPTED`, `ServiceRequest → CONFIRMED`, `ServiceOrder → CONFIRMED` + `UNASSIGNED`/`WAITING_RECEIPT`, lưu bản chụp `OrderCustomerSnapshot` & `ServiceOrderLine` bất biến (`BR-16`), ghi `ServiceOrderAuditLog` (`BR-17`). |
| III. Strict Concurrency & ACID | PASS | Toàn bộ bước chốt đơn và khởi tạo vận hành nằm trong 1 DB transaction duy nhất (`flush` đến cuối mới `commit`); chống tạo 2 đơn qua `UNIQUE(service_request_id)` + `update_with_version_lock` (`BR-05`, `NFR-05`). |
| IV. Test-Driven Verification (TDD) | PASS | Bao phủ đủ unit tests (`test_service_order_service.py`), contract API (`test_sales_orders_api.py`), và integration SSR 3 dịch vụ + `PUB-04` `BR-18` (`test_sales_orders_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | Kiểm tra quyền `SAL` / `MGR` ở backend (`NFR-01`), chuẩn `logging`, làm sạch văn bản (`NFR-12`), kiểm tra file bằng chứng (`NFR-07`). |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Kế thừa `base.html`, `0px` border-radius, `thead.table-light`, Bootstrap Icons, form `confirm.html` giữ input khi `400`, ẩn nút xác nhận đơn đối với `MGR`. |

## Project Structure

### Documentation (this feature)

```text
specs/018-service-order-creation/
├── plan.md                                # Kế hoạch triển khai này
├── research.md                            # Thiết kế atomicity BR-05, dual flow SENT/ACCEPTED & vận hành 3 dịch vụ
├── data-model.md                          # Bảng service_orders, service_order_lines, rental_records, warehouse_lots & DTOs
├── quickstart.md                          # Kịch bản xác minh
└── contracts/
    └── sales-orders-contract.yaml         # Hợp đồng OpenAPI cho SAL-06
```

### Source Code (repository root)

```text
src/
├── models/
│   ├── __init__.py               # Export ServiceOrder, ServiceOrderStatus, ServiceOrderLine, ServiceOrderAuditLog, RentalRecord, WarehouseLot, WarehouseLotLine
│   ├── rental_record.py          # [NEW] Bảng rental_records (UNASSIGNED -> ... theo SRS 4.2)
│   ├── warehouse_lot.py          # [NEW] Bảng warehouse_lots & warehouse_lot_lines (WAITING_RECEIPT theo SRS 4.2 & BR-10/11)
│   └── service_order.py          # [NEW] Bảng service_orders, service_order_lines, service_order_audit_logs
├── schemas/
│   ├── service_order.py          # [NEW] ConfirmQuoteOrderRequest, ServiceOrderLineItem, ServiceOrderSummaryItem, ServiceOrderDetail
│   └── quote.py                  # Bổ sung can_confirm_order & order_code trong QuoteDetail
├── repositories/
│   └── service_order_repo.py     # [NEW] Truy vấn danh sách phân trang, chi tiết theo order_code/request_id, tạo bản ghi vận hành
├── services/
│   ├── service_order_service.py  # [NEW] Nghiệp vụ SAL-06 (confirm_quote_and_create_order nguyên tử, 3 dịch vụ, BR-05 idempotency)
│   └── quote_service.py          # Cập nhật can_confirm_order & order_code khi đọc QuoteDetail
├── api/v1/
│   ├── api_router.py             # Mount sales_orders_router
│   └── sales_orders.py           # [NEW] REST API POST /sales/quotes/{code}/confirm-order, GET /sales/orders, GET /sales/orders/{order_code}
├── web/
│   └── sales_orders.py           # [NEW] SSR /sales/orders, /sales/quotes/{code}/confirm-order, /sales/orders/{order_code}
├── main.py                       # Mount web_sales_orders_router
└── templates/
    ├── base.html                 # Bổ sung menu Đơn Dịch Vụ (/sales/orders) cho SAL & MGR
    └── sales/
        ├── orders/
        │   ├── list.html         # [NEW] Danh sách đơn dịch vụ lọc/tìm/phân trang
        │   ├── confirm.html      # [NEW] Màn hình xác nhận báo giá & nhập thông tin chốt đơn
        │   └── detail.html       # [NEW] Chi tiết đơn, trạng thái chung vs chi tiết, bản chụp khách/giá & vận hành ban đầu
        └── quotes/
            └── detail.html       # Nút "Xác Nhận & Tạo Đơn Dịch Vụ" hoặc link tới đơn đã tạo

tests/
├── conftest.py                            # Mount web_sales_orders_router trong test_app
├── unit/test_service_order_service.py     # [NEW] Unit test 3 dịch vụ, rollback NFR-05, chống trùng BR-05, bất biến snapshot
├── contract/test_sales_orders_api.py      # [NEW] Contract API, RBAC, 400 validation, 409 conflict & idempotent replay
└── integration/test_sales_orders_workflow.py  # [NEW] Integration SSR 3 dịch vụ, MGR read-only & PUB-04 tra cứu theo ORD- (BR-18)
```

**Structure Decision**: Kế thừa trọn vẹn kiến trúc `SAL-01..05` và liên kết trực tiếp `Trip` (`TRN-01`/`TRN-04`) cùng `OrderCustomerSnapshot` (`SAL-01`), đảm bảo các module sau (`SAL-07`, `SAL-08`, `SAL-09`, `RNT`, `WHS`, `FIN`) mở rộng trực tiếp trên `ServiceOrder`, `RentalRecord` và `WarehouseLot`.

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án.
