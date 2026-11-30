# Data Model: Ghi Nhận Trả Xe (RNT-04)

**Feature**: `025-rental-vehicle-return` | **Date**: 2026-11-28

## 1. Mở rộng Bảng `rental_records` ([src/models/rental_record.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_record.py))

Bổ sung các cột nullable phần nhận lại xe (`RNT-04`), không chạm vào các cột bàn giao `RNT-03` và kèm auto-migration (`ALTER TABLE`) tại [src/main.py](file:///d:/PPA.MP08_GROUP3/src/main.py):

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `actual_return_at` | `DateTime` | `NULLABLE` | Thời điểm trả xe thực tế (UTC naive; hiển thị `Asia/Ho_Chi_Minh`) |
| `return_recorded_at` | `DateTime` | `NULLABLE` | Thời điểm hệ thống ghi nhận trả xe (hỗ trợ ghi nhận muộn) |
| `return_by_user_id` | `Integer` | `FK users.id (ON DELETE SET NULL), NULLABLE` | ID tài khoản `DSP` xác nhận nhận lại xe |
| `return_by_username` | `String(50)` | `NULLABLE` | Tên đăng nhập `DSP` nhận lại xe |
| `return_person_name` | `String(200)` | `NULLABLE` | Họ tên / người đại diện trả xe (`1–200` ký tự) |
| `return_person_phone` | `String(30)` | `NULLABLE` | Điện thoại người trả xe nếu có |
| `return_odometer_km` | `Integer` | `NULLABLE`, `>= 0` | Số kilomet đồng hồ công-tơ-mét lúc trả (kiểm tra `>= handover_odometer_km`) |
| `return_body_condition` | `String(2000)` | `NULLABLE` | Mô tả tình trạng thân xe khi nhận lại |
| `return_fuel_level` | `String(500)` | `NULLABLE` | Mô tả mức nhiên liệu khi nhận lại |
| `return_accessories` | `String(2000)` | `NULLABLE` | Mô tả tình trạng phụ kiện khi nhận lại |
| `return_needs_maintenance` | `Boolean` | `NOT NULL, DEFAULT False` | Cờ `DSP` đánh dấu xe cần kiểm tra/sửa chữa (`TRN-01 MAINTENANCE`) |
| `return_maintenance_note` | `String(500)` | `NULLABLE` | Lý do/ghi chú kiểm tra bảo dưỡng nếu có |
| `late_minutes` | `Integer` | `NOT NULL, DEFAULT 0`, `>= 0` | Số phút trả muộn so với `reserved_end_time` (`0` nếu đúng/sớm hạn; không tự phạt tiền) |
| `return_idempotency_key` | `String(80)` | `NULLABLE, INDEX` | Khóa chống gửi lặp thao tác ghi nhận trả (`NFR-05`) |

## 2. Tái sử dụng Model con hiện có

* **`RentalEvidence`** ([src/models/rental_evidence.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_evidence.py)): Dùng `stage = 'RETURN'` (`CHECK IN ('HANDOVER', 'RETURN', 'IDENTITY_VERIFICATION')`, `0 < file_size_bytes <= 5242880`). Toàn bộ tệp bàn giao `stage='HANDOVER'` giữ nguyên bất biến.
* **`RentalHandoverNote`** ([src/models/rental_handover_note.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_handover_note.py)): Dùng `stage = 'RETURN'` (`RentalNoteStage.RETURN.value`) cho ghi chú bổ sung nối tiếp của biên bản nhận lại (`note: String(2000)`, `author_user_id`, `author_username`, `created_at`).
* **`RentalAuditLog`** ([src/models/rental_audit.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_audit.py)): Dùng `action = 'RETURNED'` (đã tồn tại trong `RentalAuditAction` và `CHECK` constraint) với `previous_status='HANDED_OVER'`, `new_status='RETURNED'`.

---

## 3. State Machine & Giải phóng Lịch

```text
[RentalRecord]    HANDED_OVER ──(RNT-04 confirm_return, DSP, ODO trả >= giao, in [handover, now], NFR-07)──> RETURNED
[ResourceBooking] IN_PROGRESS (RENTAL) ─────────────────────────────────────────────────────────────────────> COMPLETED (end_time = actual_return_at)
[ServiceOrder]    IN_PROGRESS (operational=HANDED_OVER) ────────────────────────────────────────────────────> IN_PROGRESS (operational=RETURNED)
[Truck]           ACTIVE ──(optional needs_maintenance=True & no future CONFIRMED/IN_PROGRESS bookings TRN-01)─> MAINTENANCE
```

---

## 4. Pydantic V2 Schemas ([src/schemas/rental.py](file:///d:/PPA.MP08_GROUP3/src/schemas/rental.py))

* **`RentalReturnRequest`** (`model_config = ConfigDict(extra="forbid")`):
  * `actual_return_at: datetime`
  * `return_person_name: str` (`min_length=1`, `max_length=200`, `_clean_safe_text`)
  * `return_person_phone: Optional[str]` (tùy chọn, chuẩn hóa SĐT 8–15 chữ số)
  * `return_odometer_km: int` (`ge=0`; service kiểm tra thêm `>= rental.handover_odometer_km`)
  * `return_body_condition: str` (`min_length=1`, `max_length=2000`, `_clean_safe_text`)
  * `return_fuel_level: str` (`min_length=1`, `max_length=500`, `_clean_safe_text`)
  * `return_accessories: str` (`min_length=1`, `max_length=2000`, `_clean_safe_text`)
  * `needs_maintenance: bool = False`
  * `maintenance_note: Optional[str]` (`max_length=500`, `_clean_safe_text` nếu có)
  * `idempotency_key: Optional[str]` (`max_length=80`)
  * `version: int` (`ge=1`)
* **`RentalReturnNoteCreateRequest`** (`model_config = ConfigDict(extra="forbid")`):
  * `note: str` (`min_length=5`, `max_length=2000`, `_clean_safe_text`)
* **`RentalSummaryItem`** mở rộng thêm:
  * `is_overdue: bool = False`
  * `overdue_minutes: int = 0`
  * `overdue_duration_display: Optional[str] = None`
* **`RentalDetail`** mở rộng thêm:
  * Các trường biên bản trả: `actual_return_at_display`, `actual_return_at_iso`, `return_recorded_at_display`, `return_by_username`, `return_person_name`, `return_person_phone`, `return_odometer_km`, `distance_traveled_km`, `return_body_condition`, `return_fuel_level`, `return_accessories`, `return_needs_maintenance`, `return_maintenance_note`, `late_minutes`, `late_duration_display`
  * Tình trạng quá hạn & xung đột tương lai khi đang `HANDED_OVER`: `overdue_future_conflicts: List[dict] = []`
  * Tích hợp bảo dưỡng `TRN-01`: `maintenance_applied: bool = False`, `maintenance_block_reason: Optional[str] = None`, `maintenance_conflicting_bookings: List[dict] = []`
  * Cờ thao tác & bằng chứng tách biệt: `can_return: bool = False`, `return_block_reason: Optional[str] = None`, `can_add_return_note: bool = False`, `return_evidences: List[RentalEvidenceItem] = []`, `return_notes: List[RentalHandoverNoteItem] = []`, `surcharge_count: int = 0`, `pending_surcharge_count: int = 0`
