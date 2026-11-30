# API & Web Contracts: Ghi Nhận Trả Xe (RNT-04)

**Feature**: `025-rental-vehicle-return` | **Date**: 2026-11-28

---

## 1. JSON REST API (`/api/v1/rentals`)

Tuân thủ envelope `ApiResponse[T]`, yêu cầu đăng nhập (`401`) và kiểm tra vai trò (`403` theo `NFR-01`).

### 1.1. `POST /api/v1/rentals/{rental_code}/return`
* **Quyền truy cập**: `DSP` only (`SAL`/`MGR`/`WHS`/`FIN`/`ADM` nhận `403 Forbidden`).
* **Content-Type**: `multipart/form-data`
* **Form Fields**:
  * `actual_return_at` (`datetime`, bắt buộc, mặc định `Asia/Ho_Chi_Minh`)
  * `return_person_name` (`str`, `1–200` ký tự, bắt buộc)
  * `return_person_phone` (`Optional[str]`)
  * `return_odometer_km` (`int`, bắt buộc, `>= 0` và `>= handover_odometer_km`)
  * `return_body_condition` (`str`, bắt buộc, `1–2000` ký tự)
  * `return_fuel_level` (`str`, bắt buộc, `1–500` ký tự)
  * `return_accessories` (`str`, bắt buộc, `1–2000` ký tự)
  * `needs_maintenance` (`bool = false`)
  * `maintenance_note` (`Optional[str]`, `<= 500` ký tự)
  * `idempotency_key` (`Optional[str]`)
  * `version` (`int`, bắt buộc, `>= 1`)
  * `files` (`List[UploadFile]`, bắt buộc ít nhất `1` tệp `PDF`/`JPG`/`PNG <= 5 MB` theo `NFR-07`)
* **Responses**:
  * `200 OK`: `ApiResponse[RentalDetail]` với `status == 'RETURNED'`, `order_status == 'IN_PROGRESS'`, `distance_traveled_km`, `late_minutes`, `late_duration_display`, `return_evidences`, `maintenance_applied`, `maintenance_block_reason`, `maintenance_conflicting_bookings`, và `meta.idempotent_replay` (`true`/`false`).
  * `400 Bad Request` / `422 Unprocessable Entity`: `return_odometer_km < handover_odometer_km`, `actual_return_at < actual_handover_at`, `actual_return_at > now`, thiếu tệp hoặc sai định dạng/kích thước `NFR-07`, hoặc trạng thái khác `HANDED_OVER`.
  * `409 Conflict`: Xung đột `version` khi cập nhật đồng thời.

### 1.2. `POST /api/v1/rentals/{rental_code}/return-notes`
* **Quyền truy cập**: `DSP` only.
* **Content-Type**: `application/json`
* **Request Body** (`RentalReturnNoteCreateRequest`, `extra="forbid"`): `{"note": "..."}` (`5–2000` ký tự, chống XSS `NFR-12`).
* **Responses**:
  * `200 OK`: `ApiResponse[RentalDetail]` (cập nhật `return_notes` nối tiếp có `author_username` và `created_at_display`).
  * `400 Bad Request`: Trạng thái chưa `RETURNED` hoặc đã chốt `COMPLETED`/`CANCELLED`, hoặc ghi chú không hợp lệ.

### 1.3. Endpoint tải bằng chứng kế thừa (`GET /api/v1/rentals/{rental_code}/evidence/{evidence_id}/download`)
* Phục vụ chung cho cả bằng chứng `stage='HANDOVER'` và `stage='RETURN'` với đúng quyền `DSP`, `SAL`, `MGR`.

---

## 2. Server-Side Rendered Web Routes (`src/web/rentals.py`)

* `POST /rentals/{rental_code}/return`: Xử lý `multipart/form-data`, thành công redirect `303` tới `/rentals/{rental_code}?returned=1` (thêm `&replay=1` nếu lặp `idempotency_key`, `&maint_blocked=1` nếu `needs_maintenance=True` nhưng vướng lịch tương lai `TRN-01`). Khi lỗi `400`/`409`, render lại `rentals/detail.html` giữ nguyên input `return_form_data`.
* `POST /rentals/{rental_code}/return-notes`: Thêm ghi chú bổ sung giai đoạn trả (`DSP` only), thành công redirect `303` `?return_note_added=1`; lỗi `400` giữ `return_note_form_data`.
* Tương tác danh sách & chi tiết:
  * `/rentals` (`src/templates/rentals/list.html`): Hiển thị badge đỏ `QUÁ HẠN` + số giờ/phút vượt khi `item.is_overdue == True`.
  * `/rentals/{rental_code}` (`src/templates/rentals/detail.html`): Hiển thị bảng đối chiếu Giao vs Nhận, cảnh báo quá hạn + danh sách lịch tương lai xung đột (`BR-09`), link tạo/xem phụ phí `SAL-08` (`/sales/orders/{order_code}#surchargeSection`), trạng thái bảo dưỡng `TRN-01`.
