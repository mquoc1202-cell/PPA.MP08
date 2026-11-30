# Data Model: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Feature**: `024-rental-vehicle-handover` | **Date**: 2026-11-28

## 1. Mở rộng Database Models

### 1.1. Bảng `rental_records` ([src/models/rental_record.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_record.py))

Bổ sung các cột nullable phục vụ biên bản bàn giao (`RNT-03`), giữ nguyên toàn bộ cột hiện có của `RNT-01`/`RNT-02` và kèm auto-migration (`ALTER TABLE`) tại [src/main.py](file:///d:/PPA.MP08_GROUP3/src/main.py):

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `actual_handover_at` | `DateTime` | `NULLABLE` | Thời điểm bàn giao xe thực tế (UTC naive; hiển thị `Asia/Ho_Chi_Minh`) |
| `handover_recorded_at` | `DateTime` | `NULLABLE` | Thời điểm hệ thống ghi nhận biên bản bàn giao (hỗ trợ ghi nhận muộn) |
| `handover_by_user_id` | `Integer` | `FK users.id (ON DELETE SET NULL), NULLABLE` | ID tài khoản `DSP` xác nhận bàn giao |
| `handover_by_username` | `String(50)` | `NULLABLE` | Tên đăng nhập `DSP` xác nhận bàn giao |
| `handover_receiver_name` | `String(200)` | `NULLABLE` | Họ tên / đại diện nhận xe tại hiện trường (`1–200` ký tự) |
| `handover_receiver_phone` | `String(30)` | `NULLABLE` | Số điện thoại liên hệ người nhận nếu có bổ sung tại bãi |
| `handover_odometer_km` | `Integer` | `NULLABLE`, `>= 0` | Số kilomet đồng hồ công-tơ-mét lúc giao xe |
| `handover_body_condition` | `String(2000)` | `NULLABLE` | Mô tả tình trạng thân xe, kính, lốp lúc bàn giao |
| `handover_fuel_level` | `String(500)` | `NULLABLE` | Mô tả mức nhiên liệu lúc bàn giao (vd: `3/4 bình`, `Đầy bình`) |
| `handover_accessories` | `String(2000)` | `NULLABLE` | Danh sách phụ kiện, giấy tờ xe, dụng cụ kèm theo lúc bàn giao |
| `handover_idempotency_key` | `String(80)` | `NULLABLE, INDEX` | Khóa chống gửi lặp thao tác bàn giao (`NFR-05`) |
| `identity_verification_required` | `Boolean` | `NOT NULL, DEFAULT False` | Cờ hợp đồng/quy trình có yêu cầu xác minh định danh hay không |
| `identity_verification_note` | `String(500)` | `NULLABLE` | Ghi chú đối chiếu/xác minh định danh (nếu có) |
| `identity_doc_retention_until` | `DateTime` | `NULLABLE` | Hạn lưu trữ được phê duyệt nếu lưu tài liệu xác minh định danh |

Relationships mới trên `RentalRecord`:
* `evidences`: `1-N` tới `RentalEvidence` (`order_by="RentalEvidence.created_at.asc(), RentalEvidence.id.asc()"`, `cascade="all, delete-orphan"`)
* `handover_notes`: `1-N` tới `RentalHandoverNote` (`order_by="RentalHandoverNote.created_at.asc(), RentalHandoverNote.id.asc()"`, `cascade="all, delete-orphan"`)

### 1.2. Bảng mới `rental_evidences` ([src/models/rental_evidence.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_evidence.py))

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | `PK, AUTOINCREMENT` | Mã định danh tệp |
| `rental_record_id` | `Integer` | `FK rental_records.id (CASCADE), NOT NULL, INDEX` | Hồ sơ thuê cha |
| `stage` | `String(30)` | `NOT NULL, CHECK IN ('HANDOVER', 'RETURN', 'IDENTITY_VERIFICATION')` | Giai đoạn phát sinh chứng từ (`RNT-03` dùng `'HANDOVER'` hoặc `'IDENTITY_VERIFICATION'`) |
| `file_path` | `String(500)` | `NOT NULL` | Đường dẫn tương đối an toàn dưới `src/static/` |
| `file_name` | `String(255)` | `NOT NULL` | Tên tệp gốc đã làm sạch |
| `file_size_bytes` | `Integer` | `NOT NULL` | Kích thước tệp (`<= 5 * 1024 * 1024` bytes) |
| `mime_type` | `String(100)` | `NOT NULL` | `application/pdf`, `image/jpeg`, `image/png` |
| `is_identity_copy` | `Boolean` | `NOT NULL, DEFAULT False` | Đánh dấu tệp bản sao giấy tờ định danh (chặn mặc định nếu cờ yêu cầu = False) |
| `retention_expires_at` | `DateTime` | `NULLABLE` | Hạn lưu trữ bắt buộc khi `is_identity_copy=True` |
| `uploaded_by_user_id` | `Integer` | `FK users.id (SET NULL), NULLABLE` | Người tải lên |
| `uploaded_by_username` | `String(50)` | `NULLABLE` | Tên đăng nhập người tải |
| `created_at` | `DateTime` | `NOT NULL` | Thời điểm lưu UTC naive |

### 1.3. Bảng mới `rental_handover_notes` ([src/models/rental_handover_note.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_handover_note.py))

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | `PK, AUTOINCREMENT` | Mã ghi chú bổ sung |
| `rental_record_id` | `Integer` | `FK rental_records.id (CASCADE), NOT NULL, INDEX` | Hồ sơ thuê cha |
| `stage` | `String(20)` | `NOT NULL, DEFAULT 'HANDOVER'` | Giai đoạn biên bản (`HANDOVER` cho RNT-03) |
| `note` | `String(2000)` | `NOT NULL` | Nội dung ghi chú bổ sung đã trim & chuẩn hóa (`NFR-12`) |
| `author_user_id` | `Integer` | `FK users.id (SET NULL), NULLABLE` | ID nhân viên `DSP` tạo ghi chú |
| `author_username` | `String(50)` | `NOT NULL` | Tên đăng nhập tác giả |
| `created_at` | `DateTime` | `NOT NULL` | Thời điểm tạo ghi chú (UTC naive) |

---

## 2. State Machine & Đồng bộ trạng thái

```text
[RentalRecord]  RESERVED  ──(RNT-03 confirm_handover, DSP, BR-08/BR-09, in window, NFR-07)──>  HANDED_OVER
[ServiceOrder]  CONFIRMED (operational_status=RESERVED)  ──────────────────────────────────>  IN_PROGRESS (operational_status=HANDED_OVER)
[ResourceBooking] CONFIRMED (RENTAL)  ─────────────────────────────────────────────────────>  IN_PROGRESS (RENTAL)
```

* Sau khi chuyển `HANDED_OVER`:
  * `can_reserve = False`
  * `can_modify_reservation = False`
  * `can_release_reservation = False`
  * `can_handover = False` (nếu đã bàn giao -> hiển thị biên bản gốc chỉ đọc)
  * `can_add_handover_note = (actor_role == 'DSP' and rental.status in {'HANDED_OVER', 'RETURNED'})`
  * `ServiceOrder.can_cancel_order` tự động chuyển `False` theo `BR-15` (do `order.status == IN_PROGRESS` và `rental.status == HANDED_OVER`).

---

## 3. Pydantic V2 Schemas ([src/schemas/rental.py](file:///d:/PPA.MP08_GROUP3/src/schemas/rental.py))

* **`RentalHandoverRequest`** (`model_config = ConfigDict(extra="forbid")`):
  * `actual_handover_at: datetime`
  * `receiver_name: str` (`min_length=1`, `max_length=200`, stripped, từ chối script tags `NFR-12`)
  * `receiver_phone: Optional[str]` (tùy chọn, chuẩn hóa điện thoại nếu nhập)
  * `odometer_km: int` (`ge=0`)
  * `body_condition: str` (`min_length=1`, `max_length=2000`)
  * `fuel_level: str` (`min_length=1`, `max_length=500`)
  * `accessories: str` (`min_length=1`, `max_length=2000`)
  * `idempotency_key: Optional[str]` (`max_length=80`)
  * `identity_verification_required: bool = False`
  * `identity_verification_note: Optional[str]` (`max_length=500`)
  * `identity_doc_retention_days: Optional[int]` (`ge=1`, `le=365`, mặc định `90` chỉ khi lưu tài liệu xác minh)
  * `version: int` (`ge=1`)
* **`RentalHandoverNoteCreateRequest`** (`model_config = ConfigDict(extra="forbid")`):
  * `note: str` (`min_length=5`, `max_length=2000`, stripped, chống XSS `NFR-12`)
* **`RentalEvidenceItem`**: `id`, `stage`, `file_name`, `file_size_bytes`, `mime_type`, `is_identity_copy`, `retention_expires_at`, `uploaded_by_username`, `created_at`, `download_url`
* **`RentalHandoverNoteItem`**: `id`, `stage`, `note`, `author_username`, `created_at`
* **`RentalDetail`** mở rộng thêm:
  * Các trường biên bản giao xe (`actual_handover_at`, `handover_recorded_at`, `handover_by_username`, `handover_receiver_name`, `handover_receiver_phone`, `handover_odometer_km`, `handover_body_condition`, `handover_fuel_level`, `handover_accessories`, `identity_verification_required`, `identity_verification_note`, `identity_doc_retention_until`)
  * `handover_evidences: List[RentalEvidenceItem] = []`
  * `handover_notes: List[RentalHandoverNoteItem] = []`
  * `can_handover: bool = False`
  * `handover_block_reason: Optional[str] = None`
  * `can_add_handover_note: bool = False`
  * `idempotent_replay: bool = False`
