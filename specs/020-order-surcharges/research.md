# Technical Research: Ghi Nhận và Duyệt Phụ Phí Phát Sinh Trên Đơn (SAL-08)

**Feature**: `020-order-surcharges`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/spec.md)

## 1. Phân Quyền Đề Nghị, Duyệt & Tải Bằng Chứng Theo Loại Đơn (`SAL-08`, `NFR-01`, `NFR-07`)

- **Decision**:
  - Mở rộng `UserRole` trong `src/models/user.py` thêm `WHS = "WHS"` và `FIN = "FIN"` (giữ nguyên toàn bộ `DSP`, `SAL`, `MGR`, `ADM` hiện có).
  - Kiểm tra quyền đề nghị phụ phí (`PENDING`) tại tầng `SurchargeService`:
    - `SAL`: được đề nghị trên mọi loại đơn (`FREIGHT`, `RENTAL`, `WAREHOUSE`).
    - `DSP`: chỉ được đề nghị trên đơn `FREIGHT` hoặc `RENTAL` (bị chặn `403` trên `WAREHOUSE`).
    - `WHS`: chỉ được đề nghị trên đơn `WAREHOUSE` (bị chặn `403` trên `FREIGHT`/`RENTAL`).
    - `MGR`, `FIN`, `ADM`: không có quyền tự đề nghị phụ phí (`403`). Riêng `FIN` cũng không được tự sửa `locked_amount_vnd`.
  - Phê duyệt (`APPROVED` / `REJECTED`): chỉ duy nhất `MGR` (`403` với mọi vai trò khác kể cả `SAL`, `DSP`, `WHS`, `FIN`, `ADM`).
  - Xem danh sách & tải bằng chứng (`NFR-07`): `MGR`, `SAL`, `FIN` xem được tất cả; `DSP` xem phạm vi `FREIGHT`/`RENTAL`; `WHS` xem phạm vi `WAREHOUSE`; `ADM`/chưa đăng nhập bị chặn (`401`/`403`). Tái sử dụng validator `QuoteService._validate_evidence_payload` (chỉ nhận `.pdf`/`.jpg`/`.jpeg`/`.png`, kiểm tra magic bytes, `1..5 MB`, lưu UUID trong `SURCHARGE_EVIDENCE_UPLOAD_DIR` ngoài `/static`, xóa file nếu transaction DB thất bại, tải kèm `X-Content-Type-Options: nosniff`).
- **Rationale**: Tách bạch tuyệt đối thẩm quyền đề nghị, duyệt và tài chính đúng quy định `SAL-08` và `NFR-01`, tái sử dụng tối đa validator `NFR-07` đã được kiểm chứng ở `SAL-05`/`SAL-06`.

## 2. Cập Nhật Công Nợ `BR-13` & Chuyển Trạng Thái `PAID -> PARTIALLY_PAID`

- **Decision**:
  - Bổ sung trường chỉ đọc `ServiceOrder.collected_amount_vnd` (`Integer, NOT NULL, DEFAULT 0`, được liệt kê trong `_FORBIDDEN_UPDATE_KEYS` không cho `SAL` sửa) để phản ánh khoản đã thu cho `FIN` và phục vụ tính công nợ động `BR-13` trong `ServiceOrderService._compute_financial_summary()`:
    - `approved_surcharges_vnd` = tổng `ServiceOrderSurcharge.amount_vnd` nơi `status == 'APPROVED'` (luôn dùng số nguyên VND, không dùng `float`).
    - Với đơn chưa hủy: `total_receivable_vnd = locked_amount_vnd + approved_surcharges_vnd`, `remaining_amount_vnd = max(0, total_receivable_vnd - collected_amount_vnd)`.
    - Nếu trước đó đơn đã thu đủ phần gốc (`collected_amount_vnd == locked_amount_vnd` nên đang là `PAID`), ngay khi `MGR` duyệt `APPROVED` một phụ phí dương, `remaining_amount_vnd > 0` nên `payment_status` tự động chuyển về `PARTIALLY_PAID` đúng quy định `SAL-08` & SRS Mục 4.3.
- **Rationale**: Đảm bảo công nợ luôn đồng bộ theo thời gian thực ngay sau khi `MGR` duyệt mà không cần job đồng bộ nền dễ sai lệch.

## 3. Chống Duyệt Trùng Đồng Thời, Bất Biến Sau Duyệt & Chặn Hoàn Tất Đơn

- **Decision**:
  - **Chống duyệt trùng / bất biến**: Thực hiện chuyển trạng thái qua câu lệnh `UPDATE service_order_surcharges SET status = :decision, ... , version = version + 1 WHERE id = :id AND version = :expected_version AND status = 'PENDING'`. Nếu `rowcount != 1` (do đã duyệt/từ chối trước đó hoặc hai quản lý duyệt đồng thời), rollback và ném `ConcurrencyConflictError` (`409 Conflict`) nếu sai `version` hoặc `BusinessRuleViolationError` (`400`) nếu đã xử lý trước đó; không bao giờ cộng tiền lần hai (`BR-13`). Không cung cấp bất kỳ thao tác sửa/xóa phụ phí nào.
  - **Chặn hoàn tất đơn khi còn `PENDING`**: Tích hợp `SurchargeService.assert_no_pending_surcharges_for_trip(trip_id)` vào `DeliveryService.complete_trip()` (`src/services/delivery_service.py`) và cung cấp `assert_no_pending_surcharges_for_order(order_id)` cho vòng đời thuê/kho, bảo đảm bất kỳ đơn nào còn phụ phí `PENDING` đều bị chặn chuyển `COMPLETED` (`SAL-08`).
- **Rationale**: Bảo chứng nguyên tắc III (ACID/Concurrency) và giữ trọn vẹn tích hợp liên phân hệ (`TRN-04` ↔ `SAL-08`).
