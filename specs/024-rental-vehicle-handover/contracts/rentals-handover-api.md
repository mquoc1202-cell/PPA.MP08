# API & Web Contracts: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Feature**: `024-rental-vehicle-handover` | **Date**: 2026-11-28

---

## 1. JSON REST API (`/api/v1/rentals`)

Mọi JSON API dùng envelope chuẩn `ApiResponse[T]` (`success`, `data`, `error`, `meta`). Yêu cầu session đăng nhập (`401` nếu chưa đăng nhập) và kiểm tra vai trò (`403` nếu sai quyền theo `NFR-01`).

### 1.1. `POST /api/v1/rentals/{rental_code}/handover`
* **Quyền truy cập**: `DSP` only (`SAL`/`MGR`/`WHS`/`FIN`/`ADM` nhận `403 Forbidden`).
* **Content-Type**: `multipart/form-data`
* **Form Fields**:
  * `actual_handover_at` (`datetime` ISO / `YYYY-MM-DDTHH:MM`, bắt buộc; mặc định múi giờ `Asia/Ho_Chi_Minh`)
  * `receiver_name` (`str`, bắt buộc, `1–200` ký tự)
  * `receiver_phone` (`Optional[str]`)
  * `odometer_km` (`int`, bắt buộc, `>= 0`)
  * `body_condition` (`str`, bắt buộc, `1–2000` ký tự)
  * `fuel_level` (`str`, bắt buộc, `1–500` ký tự)
  * `accessories` (`str`, bắt buộc, `1–2000` ký tự)
  * `idempotency_key` (`Optional[str]`, khuyến nghị gửi UUID để chống double-submit an toàn)
  * `identity_verification_required` (`bool = false`)
  * `identity_verification_note` (`Optional[str]`)
  * `identity_doc_retention_days` (`Optional[int]`)
  * `version` (`int`, bắt buộc, `>= 1`)
  * `files` (`List[UploadFile]`, bắt buộc ít nhất 1 tệp `PDF`/`JPG`/`PNG <= 5 MB`)
  * `identity_files` (`Optional[List[UploadFile]]`, chỉ chấp nhận khi `identity_verification_required=true`, cũng phải tuân thủ `NFR-07`)
* **Responses**:
  * `200 OK`: `ApiResponse[RentalDetail]` — trả về hồ sơ `HANDED_OVER` kèm `handover_evidences`, `audit_logs`, và `meta.idempotent_replay` (`true`/`false`).
  * `400 Bad Request` / `422 Unprocessable Entity`: Thiếu trường/tệp, ODO âm, định dạng tệp hoặc dung lượng sai `NFR-07`, ngoài khung thời gian giữ chỗ `[reserved_start_time, reserved_end_time)` hoặc thời điểm ở tương lai, trạng thái không phải `RESERVED` (`UNASSIGNED`/`COMPLETED`/`CANCELLED`), gửi tệp định danh khi không có yêu cầu hợp đồng.
  * `409 Conflict`: Xung đột `version` (người khác vừa cập nhật), xe đang gắn công việc chưa trả/chưa giải phóng (`BR-09`), hoặc xe đang `HANDED_OVER` ở hồ sơ khác -> trả `data.conflicting_bookings`.

### 1.2. `POST /api/v1/rentals/{rental_code}/handover-notes`
* **Quyền truy cập**: `DSP` only.
* **Content-Type**: `application/json`
* **Request Body** (`RentalHandoverNoteCreateRequest`, `extra="forbid"`):
  ```json
  {
    "note": "Bổ sung xác nhận vết xước nhỏ góc cản trước bên phụ khách đã thống nhất."
  }
  ```
* **Responses**:
  * `200 OK`: `ApiResponse[RentalDetail]` (cập nhật danh sách `handover_notes` nối tiếp có `author_username` và `created_at`).
  * `400 Bad Request`: Hồ sơ chưa xác nhận bàn giao (`UNASSIGNED`/`RESERVED`) hoặc đã chốt `COMPLETED`/`CANCELLED`, hoặc ghi chú `< 5` ký tự / chứa thẻ script.

### 1.3. `GET /api/v1/rentals/{rental_code}/evidence/{evidence_id}/download`
* **Quyền truy cập**: `DSP`, `SAL`, `MGR` (`403` cho các vai trò khác; `401` nếu chưa đăng nhập). Nếu tệp có `is_identity_copy=True`, chỉ `DSP` và `MGR` được tải và từ chối (`410` / `403`) nếu quá `retention_expires_at`.
* **Responses**: `200 OK` (`FileResponse` đúng `mime_type` và `filename`), hoặc `404 Not Found`.

---

## 2. Server-Side Rendered Web Routes (`src/web/rentals.py`)

* `GET /rentals/{rental_code}`: Hiển thị biểu mẫu lập biên bản bàn giao (RNT-03) khi `current_user.role == 'DSP'` và `detail.can_handover`; hiển thị biên bản gốc chỉ đọc, danh sách bằng chứng kèm link tải và form thêm ghi chú bổ sung (cho `DSP`) khi `HANDED_OVER` trở về sau; hiển thị banner chỉ đọc cho `SAL`/`MGR`.
* `POST /rentals/{rental_code}/handover`: Xử lý `multipart/form-data`, thành công redirect `303` tới `/rentals/{rental_code}?handed_over=1` (hoặc `&replay=1`). Khi lỗi `400`/`409`, render lại `rentals/detail.html` với đúng HTTP status `400`/`409`, hộp thông báo lỗi và giữ nguyên toàn bộ input hợp lệ (`handover_form_data`).
* `POST /rentals/{rental_code}/handover-notes`: Xử lý form ghi chú bổ sung (`DSP` only), thành công redirect `303` tới `/rentals/{rental_code}?note_added=1`; khi lỗi `400` giữ nguyên `handover_note_form_data`.
* `GET /rentals/{rental_code}/evidence/{evidence_id}/download`: Tải tệp chứng từ từ giao diện Web theo đúng phân quyền `DSP`/`SAL`/`MGR`.
