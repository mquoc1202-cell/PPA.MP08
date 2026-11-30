# Technical Research: Hủy Đơn Trước Thực Hiện Có Kiểm Soát (SAL-09)

**Feature**: `021-pre-execution-order-cancellation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/spec.md)

## 1. Giao Dịch Hủy Nguyên Tử `BR-15` & Giải Phóng Lịch Nguồn Lực (`NFR-05`)

- **Decision**:
  - Thực hiện toàn bộ bước chốt hủy của `MGR` trong **1 transaction SQLAlchemy duy nhất** (`OrderCancellationService.cancel_order()`): kiểm tra toàn bộ điều kiện `BR-15` & `SAL-08`/`SAL-09`, khóa lạc quan `ServiceOrder` (`WHERE id = :id AND version = :ver AND status = 'CONFIRMED'`), chuyển `ServiceOrder` & bản ghi vận hành liên kết (`Trip` / `RentalRecord` / `WarehouseLot`) sang `CANCELLED`, giải phóng toàn bộ `ResourceBooking` đang giữ (`CONFIRMED` / `IN_PROGRESS` -> `CANCELLED`) **inline không commit trung gian**, đồng bộ `OrderCustomerSnapshot.order_status = 'CANCELLED'`, đóng các đề nghị hủy đang chờ (`PENDING_REVIEW` -> `APPROVED_CANCELLED`), và ghi `ServiceOrderAuditLog(CANCELLED)`.
- **Rationale**:
  - `ResourceBookingRepository.cancel_bookings_by_reference()` hiện tại gọi `self.db.commit()` ở dòng 88. Nếu gọi trực tiếp hàm đó giữa giao dịch hủy, khi bước phía sau lỗi hoặc rollback sẽ gây kẹt trạng thái nửa vời vi phạm `NFR-05`. Việc cập nhật `ResourceBooking` inline (hoặc qua helper không tự commit) đảm bảo hoặc tất cả thành công, hoặc tất cả rollback 100%.
- **Alternatives Considered**:
  - Gọi `cancel_bookings_by_reference()` trước rồi cập nhật đơn sau: bị loại vì có nguy cơ mất đồng bộ nếu đơn không khóa được phiên bản (`409 Conflict`).

## 2. Điều Kiện Chặn Hủy Chuẩn (`BR-15` & `SAL-09 AC2`) & Đề Nghị Từ `SAL` (`TPL-SAL-002`)

- **Decision**:
  - Tách rõ hai hành động trong phân quyền `NFR-01`:
    - `SAL` chỉ có quyền gửi `ServiceOrderCancellationRequest` (`PENDING_REVIEW`, `TPL-SAL-002`: lý do `3..500` ký tự, đánh giá ảnh hưởng tùy chọn `<= 500`) — bị chặn `403` nếu gọi endpoint chốt hủy. Khi `SAL` gửi đề nghị, hệ thống cũng kiểm tra sớm `BR-15` + không còn phụ phí `PENDING`/`APPROVED` để chặn đề nghị sai điều kiện.
    - `MGR` có quyền chốt hủy trực tiếp (hoặc từ đề nghị đang `PENDING_REVIEW`) và quyền từ chối đề nghị hủy của `SAL` (`REJECTED` kèm lý do bắt buộc).
  - Bảng kiểm tra điều kiện tiên quyết `BR-15` trước khi chốt hủy:
    1. Trạng thái chung sống == `CONFIRMED`.
    2. Trạng thái vận hành: `FREIGHT` in `{'UNASSIGNED', 'ASSIGNED'}`; `RENTAL` in `{'UNASSIGNED', 'RESERVED'}`; `WAREHOUSE` == `'WAITING_RECEIPT'` (và mọi `WarehouseLotLine.current_stock_quantity == 0`).
    3. `int(order.collected_amount_vnd or 0) == 0`.
    4. `count(ServiceOrderSurcharge where status IN ('PENDING', 'APPROVED')) == 0` (phụ phí `REJECTED` không chặn hủy).
    5. Lý do hủy bắt buộc `3..500` ký tự (`NFR-12`).
- **Rationale**: Đáp ứng đầy đủ từng dòng điều kiện `SAL-09`, `BR-15`, `TPL-SAL-002` và giữ nguyên trạng thái `CONFIRMED` trên `ServiceRequest` (`SAL-09 AC4`) để cấm sinh đơn mới (`BR-05`).

## 3. Đồng Bộ Hiển Thị Đơn Hủy Trên `PUB-04` (`BR-18`) Cho Cả 3 Dịch Vụ

- **Decision**: Mở rộng nhẹ `ProgressLookupService._build_milestones_and_status()` (`src/services/progress_lookup_service.py`): khi `req.order_code` tồn tại và `req.trip` là `None` (tức `RENTAL` / `WAREHOUSE`) hoặc `ServiceOrder.status == 'CANCELLED'`, đọc **chỉ 2 trường phi nhạy cảm** `(ServiceOrder.status, ServiceOrder.cancelled_at)` để hiển thị trạng thái công khai `"CANCELLED"` ("Đã hủy đơn dịch vụ") và mốc `"Đơn dịch vụ đã hủy"` — tuyệt đối không đọc hay trả `cancellation_reason`, giá trị tiền, phụ phí hay ghi chú liên hệ (`BR-18`).
- **Rationale**: Giữ nhất quán `PUB-04` giữa `FREIGHT`, `RENTAL` và `WAREHOUSE` khi hủy đơn ở `SAL-09` mà không rò rỉ bất kỳ dữ liệu nội bộ nào (`BR-18`).
