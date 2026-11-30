# Data Model: 009-public-service-request (PUB-02)

**Feature**: Website Công Khai — Gửi Yêu Cầu Dịch Vụ (`PUB-02`)  
**Date**: 2026-11-27

## 1. Database Entity: `ServiceRequest` (`service_requests`)

Đại diện cho hồ sơ tiếp nhận nhu cầu dịch vụ từ khách hàng (`GST`) trên website công khai (hoặc tạo nội bộ về sau). Trong phạm vi `PUB-02`, mỗi lần gửi hợp lệ tạo một bản ghi `ServiceRequest` ở trạng thái `NEW` và nguồn `WEBSITE`, chưa tạo `Customer`, `Quote`, `ServiceOrder` hay `ResourceBooking`.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | `Integer` | PK, Auto-increment | Định danh nội bộ bản ghi |
| `request_code` | `String(30)` | NOT NULL, UNIQUE, INDEX | Mã yêu cầu duy nhất do hệ thống cấp (`REQ-YYYYMMDD-XXXXXX`), bất biến (`BR-01`) |
| `service_type` | `String(20)` | NOT NULL, CHECK IN (`FREIGHT`, `RENTAL`, `WAREHOUSE`) | Loại dịch vụ chính của yêu cầu (`BR-02`) |
| `source` | `String(20)` | NOT NULL, DEFAULT `'WEBSITE'`, CHECK IN (`WEBSITE`, `INTERNAL`) | Nguồn tiếp nhận yêu cầu (`WEBSITE` cho PUB-02) |
| `status` | `String(20)` | NOT NULL, DEFAULT `'NEW'`, CHECK IN (`NEW`, `CLARIFYING`, `QUOTING`, `CONFIRMED`, `CLOSED_LOST`) | Trạng thái xử lý yêu cầu (`00_Overall_SRS.pdf` mục 4.1) |
| `customer_name` | `String(200)` | NOT NULL, CHECK length 1..200 | Tên khách hàng hoặc tên tổ chức (đã trim & sanitize) |
| `contact_name` | `String(200)` | NOT NULL, CHECK length 1..200 | Họ tên người liên hệ (đã trim & sanitize) |
| `phone_raw` | `String(30)` | NOT NULL | Số điện thoại gốc khách nhập (đã trim) |
| `phone_normalized` | `String(20)` | NOT NULL, INDEX | Số điện thoại đã chuẩn hóa (`^\+?[0-9]{8,15}$`); không dùng để tự gộp khách hàng |
| `email` | `String(200)` | NULLABLE | Email liên hệ tùy chọn (đúng định dạng nếu cung cấp) |
| `notes` | `String(2000)` | NULLABLE | Ghi chú bổ sung (tối đa 2.000 ký tự, đã sanitize) |
| `consent_accepted` | `Boolean` | NOT NULL, CHECK `consent_accepted = 1` | Xác nhận khách đã đọc thông tin sử dụng dữ liệu liên hệ (`POL-COM-001`) |
| `consent_at` | `DateTime` | NOT NULL, UTC | Thời điểm khách xác nhận đồng ý thông tin sử dụng dữ liệu |
| `submission_key` | `String(64)` | NOT NULL, UNIQUE, INDEX | Khóa chống gửi trùng theo phiên điền biểu mẫu (`PUB-02` AC #3) |
| `client_ip` | `String(64)` | NULLABLE, INDEX | Địa chỉ IP gửi yêu cầu (chỉ phục vụ kiểm soát rate limit 5 yêu cầu/IP/10 phút theo `NFR-12`, không trả ra DTO công khai) |
| `service_details_json` | `Text` | NOT NULL | JSON lưu các trường riêng theo dịch vụ (`FREIGHT` / `RENTAL` / `WAREHOUSE`) |
| `created_at` | `DateTime` | NOT NULL, UTC, INDEX | Thời điểm tiếp nhận |
| `updated_at` | `DateTime` | NOT NULL, UTC | Thời điểm cập nhật gần nhất |

---

## 2. Database Entity: `RequestLotLine` (`request_lot_lines`)

Chi tiết các dòng hàng dự kiến đối với yêu cầu dịch vụ `WAREHOUSE`, tuân thủ `BR-10` (mỗi dòng dùng một đơn vị đếm cố định và số lượng nguyên dương; không cộng gộp hoặc quy đổi đơn vị khác nhau).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | `Integer` | PK, Auto-increment | Định danh nội bộ dòng hàng |
| `service_request_id` | `Integer` | FK → `service_requests.id` (ON DELETE CASCADE), NOT NULL, INDEX | Liên kết tới yêu cầu dịch vụ `WAREHOUSE` |
| `item_description` | `String(200)` | NULLABLE | Tên/quy cách chi tiết của dòng hàng (nếu có) |
| `counting_unit` | `String(30)` | NOT NULL, CHECK length 1..30 | Đơn vị đếm cố định (ví dụ: `KIỆN`, `THÙNG`, `PALLET`) |
| `quantity` | `Integer` | NOT NULL, CHECK `quantity > 0` | Số lượng nguyên dương (`BR-10`) |

---

## 3. Service-Specific Details Schema (`service_details_json`)

Phụ thuộc `ServiceRequest.service_type` (`BR-02`):

1. **`FREIGHT` (Vận tải nội địa)**:
   - `pickup_location`: `str` (bắt buộc, 1–200 ký tự)
   - `dropoff_location`: `str` (bắt buộc, 1–200 ký tự)
   - `cargo_description`: `str` (bắt buộc, 1–500 ký tự)
   - `estimated_weight_kg`: `float` (bắt buộc, `> 0`)
   - `expected_pickup_time`: ISO datetime string (bắt buộc, hiện tại/tương lai theo `Asia/Ho_Chi_Minh`)
   - `estimated_volume`: `Optional[str]` (tùy chọn, tối đa 100 ký tự)
   - `preservation_notes`: `Optional[str]` (tùy chọn, tối đa 500 ký tự)
2. **`RENTAL` (Thuê xe không kèm tài xế)**:
   - `desired_vehicle_type`: `str` (bắt buộc, 1–200 ký tự)
   - `expected_start_time`: ISO datetime string (bắt buộc, hiện tại/tương lai theo `Asia/Ho_Chi_Minh`)
   - `expected_end_time`: ISO datetime string (bắt buộc, `expected_end_time > expected_start_time` theo `BR-07`)
   - `rental_purpose`: `str` (bắt buộc, 1–500 ký tự)
3. **`WAREHOUSE` (Kho lưu ngắn hạn)**:
   - `cargo_description`: `str` (bắt buộc, 1–500 ký tự)
   - `expected_inbound_time`: ISO datetime string (bắt buộc, hiện tại/tương lai theo `Asia/Ho_Chi_Minh`)
   - `expected_outbound_time`: ISO datetime string (bắt buộc, `expected_outbound_time >= expected_inbound_time`)
   - `estimated_weight_kg`: `Optional[float]` (tùy chọn, `> 0` nếu có)
   - *(Các dòng hàng `lot_lines` được lưu trực tiếp trong `request_lot_lines`, bắt buộc có ít nhất 1 dòng `quantity > 0` và `counting_unit` không rỗng theo `BR-10`.)*

---

## 4. Public Read-Only Receipt DTO (`PublicServiceRequestReceipt`)

Trả về cho khách sau khi gửi thành công (`BR-18` — loại bỏ `client_ip`, `id` nội bộ, và dữ liệu vận hành/khách khác):

- `request_code: str` (`REQ-...`)
- `service_type: str` (`FREIGHT` | `RENTAL` | `WAREHOUSE`)
- `service_label: str`
- `status: str` (`NEW`)
- `status_label: str` (`"Đã tiếp nhận — Chờ tư vấn"`)
- `submitted_at_display: str` (định dạng theo múi giờ `Asia/Ho_Chi_Minh`)
- `customer_name: str`
- `contact_name: str`
- `phone_normalized: str`
- `email: Optional[str]`
- `notes: Optional[str]`
- `service_details: Dict[str, Any]`
- `lot_lines: List[RequestLotLineOutput]`
- `distinction_notice: str` (`"Yêu cầu đã được tiếp nhận để tư vấn. Đây chưa phải xác nhận cung cấp dịch vụ, chưa giữ xe và chưa chốt báo giá."`)
