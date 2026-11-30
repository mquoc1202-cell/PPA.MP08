# Research: Xem dashboard vận hành và tài chính cơ bản (ADM-05)

## 1. Phân tách chỉ số theo vai trò (Role-Scoped Projection)
- **Decision**: `DashboardService.get_summary(current_user, from_date, to_date)` trả về `DashboardSummaryPayload` gồm các miền độc lập (`requests`, `orders`, `transport`, `rentals`, `fleet`, `warehouse`, `finance`). Các miền không thuộc quyền của `current_user.effective_roles` được giữ là `None` ngay từ tầng Service/Repository — không truy vấn và không đưa vào JSON API hay HTML context.
- **Mapping vai trò**:
  - `MGR`: Xem toàn bộ 7 miền (`requests`, `orders`, `transport`, `rentals`, `fleet`, `warehouse`, `finance`).
  - `SAL`: `requests`, `orders`, `transport` (count), `rentals` (count), `warehouse` (lot count), `finance` (tổng phải thu & quá hạn).
  - `DSP`: `transport`, `rentals`, `fleet` (tuyệt đối `finance=None`, `orders=None`, `requests=None`, `warehouse=None`).
  - `WHS`: `warehouse` (tuyệt đối `finance=None`, `orders=None`, `fleet=None`).
  - `FIN`: `finance` (tuyệt đối `fleet=None`, `transport=None`, `rentals=None`, `warehouse=None`).
  - `ADM`: Chỉ tổng quan quản trị (`admin` counts), `finance=None` và toàn bộ nghiệp vụ `=None`.
- **Rationale**: Đảm bảo tiêu chí ADM-05 (*"không lộ tổng tài chính qua API không được cấp"*).

## 2. Snapshot hiện tại vs Chỉ số phát sinh theo khoảng ngày
- **Decision**:
  - **Snapshot hiện tại** (`requests`, `orders`, `transport`, `rentals`, `fleet`, `warehouse`, `finance` tồn đọng): tính trên toàn bộ bản ghi hiện hành, không giới hạn ngày tạo đơn, ghi `snapshot_at_vn`.
  - **Chỉ số phát sinh trong kỳ** (`period_metrics` khi có `from_date` / `to_date` hoặc mặc định tháng hiện tại theo `Asia/Ho_Chi_Minh`, `to_date` tính đến `23:59:59.999999+07:00`):
    - Yêu cầu mới: `ServiceRequest.created_at`
    - Đơn mới: `ServiceOrder.confirmed_at`
    - Đơn hoàn tất & Tổng giá trị đơn đã hoàn tất: `ServiceOrderAuditLog.created_at` (`new_status == 'COMPLETED'`, `DISTINCT service_order_id`)
    - Tiền thu ròng phát sinh: `PaymentTransaction` (`POSTED` cộng `RECEIPT` trừ `REVERSAL`, theo `actual_paid_at`)
- **Rationale**: Tuân thủ `POL-ADM-002`, không đếm trùng đơn khi có nhiều dòng phí hoặc nhiều giao dịch thu.

## 3. Tính tương thích với `/dashboard` hiện có
- **Decision**: Giữ nguyên các biến ngữ cảnh cơ bản cho `DSP`/`SAL`/`MGR` trên `/dashboard` (`total_trucks`, `active_trucks`, `maintenance_trucks`, `inactive_trucks`, `total_drivers`, `active_drivers`, `inactive_drivers`, `active_bookings`, `recent_trucks`, `recent_drivers` khi có quyền `fleet`) để không phá vỡ các test hiện có, đồng thời bổ sung các thẻ KPI vận hành & tài chính ADM-05 theo đúng vai trò.
