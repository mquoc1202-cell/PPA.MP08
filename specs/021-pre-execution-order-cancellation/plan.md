# Implementation Plan: Hủy Đơn Trước Thực Hiện Có Kiểm Soát (SAL-09)

**Branch**: `021-pre-execution-order-cancellation` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/spec.md)  
**Input**: Feature specification from `/specs/021-pre-execution-order-cancellation/spec.md`

## Summary

Triển khai module **SAL-09: Hủy đơn trước thực hiện có kiểm soát** hoàn tất toàn bộ phân hệ Kinh doanh & Đơn dịch vụ (`SAL-01`..`SAL-09`):
1. Mở rộng `ServiceOrder` (`src/models/service_order.py`) với `cancelled_by_user_id`, `cancelled_by_username`, `cancelled_at`, `cancellation_reason` (cùng auto-migration SQLite trong `src/main.py`), audit actions `CANCELLATION_REQUESTED` / `CANCELLATION_REQUEST_REJECTED`, và tạo bảng `service_order_cancellations` (`ServiceOrderCancellationRequest`, `CancellationRequestStatus` trong `src/models/order_cancellation.py`).
2. Xây dựng `OrderCancellationRepository` & `OrderCancellationService`: hỗ trợ `SAL` gửi đề nghị hủy (`TPL-SAL-002` `PENDING_REVIEW`), `MGR` từ chối đề nghị hủy, và `MGR` chốt hủy nguyên tử (`NFR-05`): kiểm tra đủ mọi điều kiện `BR-15` (trạng thái `CONFIRMED`, vận hành chưa `PICKED_UP`/`HANDED_OVER`/`IN_STORAGE`, chưa thu tiền `0 VND`, không còn phụ phí `PENDING`/`APPROVED`, có lý do hủy), đồng bộ `ServiceOrder`/`Trip`/`RentalRecord`/`WarehouseLot`/`OrderCustomerSnapshot.order_status` sang `CANCELLED`, giải phóng toàn bộ `ResourceBooking` **inline không commit trung gian**, giữ `ServiceRequest.status = 'CONFIRMED'` (`BR-05`), và khóa phiên bản lạc quan (`409 Conflict`).
3. Nâng cấp `ServiceOrderService` đánh giá `can_request_cancellation`, `can_cancel_order`, `cancellation_block_reason`, gắn API `/api/v1/sales/orders/{code}/cancel-requests`, `/cancel`, `/api/v1/sales/cancellations/{code}/reject`, SSR routes & UI khu vực **Hủy Đơn Trước Thực Hiện** trong `sales/orders/detail.html`, và mở rộng nhẹ `ProgressLookupService` để `PUB-04` hiển thị đơn `CANCELLED` trên cả `RENTAL`/`WAREHOUSE` mà không lộ lý do nội bộ (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (thực tế Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+  
**Storage**: SQLite (`Base.metadata.create_all()` tạo bảng `service_order_cancellations`; auto-migration cột hủy trên `service_orders` ở `src/main.py`)  
**Testing**: pytest + FastAPI `TestClient` (unit `BR-15` 3 dịch vụ & giải phóng lịch, contract API & concurrency `409`, integration SSR `SAL`->`MGR`->`TRN-02` tái phân công xe & `PUB-04` `BR-18`)  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Đáp ứng `NFR-04` & `NFR-06` (`1366×768` không tràn ngang)  
**Constraints**: Hiến pháp dự án v1.2.1 (`0px` border-radius, giao dịch nguyên tử `NFR-05`, cấm `print()`, không xóa cứng `BR-16`, không hạ `ServiceRequest CONFIRMED`, RBAC backend `NFR-01`, làm sạch `NFR-12`, cách ly `BR-18`)  
**Scale/Scope**: Bổ sung `order_cancellation.py`, `order_cancellation_repo.py`, `order_cancellation_service.py`, API/Web routers `sales_cancellations.py`, cập nhật `service_order_service.py`, `progress_lookup_service.py`, `sales/orders/detail.html`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Kiểm tra điều kiện `BR-15`, khóa phiên bản và giải phóng `ResourceBooking` thực thi hoàn toàn tại `OrderCancellationService` & Repositories; Router chỉ parse schema và trả response. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Chuyển trạng thái chuẩn `CONFIRMED -> CANCELLED` đồng bộ đơn và bản ghi vận hành, bảo toàn lịch sử giá/báo giá/yêu cầu `CONFIRMED` (`BR-16`), ghi `ServiceOrderAuditLog` (`BR-17`) kèm lý do hủy. |
| III. Strict Concurrency & ACID | PASS | Toàn bộ thao tác hủy (đơn + vận hành + booking + đề nghị + snapshot status + audit) chạy trong 1 transaction; chống hủy đồng thời qua `WHERE id = :id AND version = :ver AND status = 'CONFIRMED'` (`409`). |
| IV. Test-Driven Verification (TDD) | PASS | Đầy đủ unit (`test_order_cancellation_service.py`), contract API (`test_sales_cancellation_api.py`), và integration SSR + tái điều phối `TRN-02` + `PUB-04` (`test_sales_cancellation_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | RBAC `MGR` chốt hủy vs `SAL` đề nghị hủy (`NFR-01`), chuẩn `logging`, làm sạch `NFR-12`, không lộ `cancellation_reason` ra `PUB-04` (`BR-18`). |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Kế thừa `base.html`, `0px` border-radius, `thead.table-light`, xác nhận modal/cảnh báo rõ điều kiện `BR-15`, giữ input khi `400`/`409`, ẩn nút chốt hủy với `SAL` và các vai trò khác. |

## Project Structure

### Documentation (this feature)

```text
specs/021-pre-execution-order-cancellation/
├── plan.md                                     # Kế hoạch triển khai này
├── research.md                                 # Thiết kế giao dịch nguyên tử BR-15, giải phóng inline & PUB-04
├── data-model.md                               # Bảng service_order_cancellations, cột hủy ServiceOrder & DTOs
├── quickstart.md                               # Kịch bản xác minh E2E
└── contracts/
    └── sales-cancellation-contract.yaml        # Hợp đồng OpenAPI cho SAL-09
```

### Source Code (repository root)

```text
src/
├── main.py                                     # Auto-migrate cột cancelled_* cho service_orders + mount web_sales_cancellations_router
├── models/
│   ├── __init__.py                             # Export ServiceOrderCancellationRequest, CancellationRequestStatus
│   ├── service_order.py                        # Bổ sung cancelled_by_user_id/username, cancelled_at, cancellation_reason, cancellation_requests rel & audit actions
│   └── order_cancellation.py                   # [NEW] ServiceOrderCancellationRequest & CancellationRequestStatus
├── schemas/
│   ├── order_cancellation.py                   # [NEW] OrderCancellationProposalRequest, OrderCancellationConfirmRequest, OrderCancellationRejectRequest, OrderCancellationRequestItem
│   └── service_order.py                        # Mở rộng ServiceOrderDetail với thông tin hủy, cancellation_requests, can_request_cancellation, can_cancel_order, cancellation_block_reason
├── repositories/
│   ├── order_cancellation_repo.py              # [NEW] Truy vấn đề nghị hủy, version lock hủy ServiceOrder & giải phóng ResourceBooking inline không tự commit
│   └── service_order_repo.py                   # Eager-load ServiceOrder.cancellation_requests
├── services/
│   ├── order_cancellation_service.py           # [NEW] Đánh giá BR-15, propose_cancellation (SAL), reject_cancellation_request (MGR), cancel_order nguyên tử (MGR)
│   ├── service_order_service.py                # Đưa cancellation_requests, can_request_cancellation, can_cancel_order, cancellation_block_reason vào _to_detail()
│   └── progress_lookup_service.py              # Hỗ trợ PUB-04 hiển thị đơn CANCELLED trên RENTAL/WAREHOUSE không lộ lý do nội bộ (BR-18)
├── api/v1/
│   ├── api_router.py                           # Mount sales_cancellations_router
│   └── sales_cancellations.py                  # [NEW] POST cancel-requests, POST cancel, POST cancellations/{code}/reject
├── web/
│   ├── sales_orders.py                         # Hỗ trợ query banners cancelled / cancel_proposed / cancel_rejected
│   └── sales_cancellations.py                  # [NEW] SSR POST cancel-requests, POST cancel, POST reject
└── templates/sales/orders/
    └── detail.html                             # Thẻ Hủy Đơn Trước Thực Hiện (SAL gửi đề nghị, MGR xác nhận hủy/từ chối, cảnh báo lý do vướng BR-15)

tests/
├── conftest.py                                 # Mount web_sales_cancellations_router trong test_app
├── unit/test_order_cancellation_service.py     # [NEW] 3 dịch vụ, giải phóng ResourceBooking inline, chặn BR-15/surcharges/thu tiền, khóa CONFIRMED, rollback NFR-05
├── contract/test_sales_cancellation_api.py     # [NEW] OpenAPI contract, RBAC MGR vs SAL/DSP/WHS/FIN/ADM, 400 BR-15, 409 concurrency
└── integration/test_sales_cancellation_workflow.py # [NEW] SSR SAL đề nghị -> MGR hủy -> TRN-02 tái gán xe -> khóa tạo đơn mới -> PUB-04 isolation BR-18
```

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án.
