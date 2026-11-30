# Data Model: RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)

**Feature Branch**: `026-rental-record-completion` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/spec.md)

---

## 1. Extended Existing Entities

### 1.1 `RentalRecord` (`src/models/rental_record.py` — Bảng `rental_records`)

Mở rộng thực thể gốc `RentalRecord` (giữ nguyên toàn bộ cột `RNT-01`..`RNT-04` bất biến) với 5 cột giai đoạn Hoàn tất (`RNT-05`):

| Field Name | SQL Type | Null | Default | Constraints / Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `completed_at` | `DateTime` | Y | `NULL` | Thời điểm chốt hoàn tất `COMPLETED` (UTC naive) |
| `completed_by_user_id` | `Integer` FK -> `users.id` | Y | `NULL` | `ON DELETE SET NULL`; ID nhân viên `DSP` chốt hồ sơ |
| `completed_by_username` | `String(50)` | Y | `NULL` | Username người chốt hoàn tất |
| `completion_note` | `String(1000)` | Y | `NULL` | Ghi chú kết thúc hồ sơ tùy chọn lúc chốt (đã lọc NFR-12) |
| `completion_idempotency_key` | `String(80)` | Y | `NULL` | `INDEX`; Khóa chống gửi lặp khi chốt `COMPLETED` (`NFR-05`) |

- **Relationship**:
  - `completion_exceptions`: `relationship("RentalCompletionException", back_populates="rental_record", cascade="all, delete-orphan", order_by="RentalCompletionException.requested_at.desc(), RentalCompletionException.id.desc()")`
- **SQLite Startup Auto-Migration (`src/main.py`)**: Bổ sung 5 cặp `(col_name, col_type)` vào danh sách auto-migrate của `rental_records`.

---

## 2. New Entities

### 2.1 `RentalCompletionException` (`src/models/rental_completion_exception.py` — Bảng `rental_completion_exceptions`)

Lưu chứng từ bổ sung xử lý ngoại lệ phát hiện sau khi hồ sơ đã `COMPLETED`:

| Field Name | SQL Type | Null | Default | Constraints / Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `id` | `Integer` PK | N | Auto | Khóa chính |
| `exception_code` | `String(30)` | N | — | `UNIQUE`, `INDEX`, định dạng `RCE-YYYYMMDD-XXXXXX` |
| `rental_record_id` | `Integer` FK -> `rental_records.id` | N | — | `ON DELETE CASCADE`, `INDEX` |
| `category` | `String(40)` | N | — | `CHECK IN ('ODO_ERROR', 'CONDITION_MISMATCH', 'BILLING_DISCREPANCY', 'MISSING_DOCUMENT', 'OTHER')` |
| `title` | `String(200)` | N | — | Tiêu đề ngắn mô tả sai sót |
| `description` | `String(2000)` | N | — | Diễn giải chi tiết sai sót phát hiện hậu kiểm |
| `proposed_resolution` | `String(1000)` | N | — | Đề xuất phương án xử lý ngoại lệ cho `MGR` xem xét |
| `reference_amount_vnd` | `Integer` | Y | `NULL` | `CHECK (reference_amount_vnd IS NULL OR reference_amount_vnd >= 0)` (chỉ tham khảo, không tự đổi công nợ) |
| `evidence_original_name` | `String(255)` | Y | `NULL` | Tên file gốc (tùy chọn, `NFR-07`) |
| `evidence_stored_name` | `String(200)` | Y | `NULL` | Đường dẫn/tên file lưu trữ an toàn dưới `RENTAL_EVIDENCE_UPLOAD_DIR` |
| `evidence_content_type` | `String(100)` | Y | `NULL` | MIME type hợp lệ (`application/pdf`, `image/jpeg`, `image/png`) |
| `evidence_size_bytes` | `Integer` | Y | `NULL` | `CHECK (evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880))` |
| `status` | `String(20)` | N | `'PENDING'` | `CHECK IN ('PENDING', 'APPROVED', 'REJECTED')`, `INDEX` |
| `requested_by_user_id` | `Integer` FK -> `users.id` | Y | `NULL` | `ON DELETE SET NULL` |
| `requested_by_username` | `String(50)` | N | — | Username người lập (`DSP` hoặc `SAL`) |
| `requested_by_role` | `String(20)` | N | — | Vai trò người lập (`CHECK IN ('DSP', 'SAL')`) |
| `requested_at` | `DateTime` | N | UTC now | `INDEX` |
| `reviewed_by_user_id` | `Integer` FK -> `users.id` | Y | `NULL` | `ON DELETE SET NULL`; ID `MGR` phê duyệt/từ chối |
| `reviewed_by_username` | `String(50)` | Y | `NULL` | Username `MGR` quyết định |
| `review_notes` | `String(1000)` | Y | `NULL` | Ghi chú chỉ đạo cách xử lý ngoại lệ của `MGR` |
| `reviewed_at` | `DateTime` | Y | `NULL` | Thời điểm `MGR` quyết định |
| `idempotency_key` | `String(80)` | Y | `NULL` | `INDEX`; chống gửi lặp khi tạo chứng từ |
| `version` | `Integer` | N | `1` | Kiểm soát đồng thời khóa lạc quan khi `MGR` duyệt |

### 2.2 `RentalCompletionExceptionAuditLog` (`src/models/rental_completion_exception.py` — Bảng `rental_completion_exception_audits`)

Nhật ký kiểm toán bất biến (`BR-17`) riêng cho vòng đời chứng từ bổ sung ngoại lệ:

| Field Name | SQL Type | Null | Purpose |
| :--- | :--- | :---: | :--- |
| `id` | `Integer` PK | N | Khóa chính |
| `exception_id` | `Integer` FK -> `rental_completion_exceptions.id` | N | `ON DELETE CASCADE`, `INDEX` |
| `rental_record_id` | `Integer` FK -> `rental_records.id` | N | `ON DELETE CASCADE`, `INDEX` |
| `action` | `String(40)` | N | `CHECK IN ('EXCEPTION_CREATED', 'EXCEPTION_APPROVED', 'EXCEPTION_REJECTED')` |
| `previous_status` | `String(20)` | Y | Trạng thái cũ |
| `new_status` | `String(20)` | N | Trạng thái mới |
| `actor_user_id` | `Integer` FK -> `users.id` | Y | `ON DELETE SET NULL` |
| `actor_username` | `String(50)` | N | Username thực hiện |
| `actor_role` | `String(20)` | N | Vai trò thực hiện |
| `notes` | `String(1000)` | Y | Tóm tắt hành động / ghi chú quyết định |
| `created_at` | `DateTime` | N | `INDEX`, UTC naive |

---

## 3. Pydantic Validation & View DTOs (`src/schemas/rental.py`)

### 3.1 Input DTOs (`extra="forbid"`, NFR-12 XSS-sanitized)

- **`RentalCompleteRequest`**:
  - `completion_note: Optional[str] = None` (tối đa `1000` ký tự, lọc XSS)
  - `idempotency_key: Optional[str] = None` (tối đa `80` ký tự)
  - `version: int = Field(..., ge=1)`
- **`RentalCompletionExceptionCreateRequest`**:
  - `category: Literal["ODO_ERROR", "CONDITION_MISMATCH", "BILLING_DISCREPANCY", "MISSING_DOCUMENT", "OTHER"]`
  - `title: str` (`5..200` ký tự, lọc XSS)
  - `description: str` (`10..2000` ký tự, lọc XSS)
  - `proposed_resolution: str` (`10..1000` ký tự, lọc XSS)
  - `reference_amount_vnd: Optional[int] = Field(default=None, ge=0)`
  - `idempotency_key: Optional[str] = Field(default=None, max_length=80)`
- **`RentalCompletionExceptionReviewRequest`**:
  - `decision: Literal["APPROVED", "REJECTED"]`
  - `review_notes: str` (`5..1000` ký tự, lọc XSS)
  - `version: int = Field(..., ge=1)`

### 3.2 Read / Response Projections

- **`RentalSurchargeViewItem`**: Chi tiết read-only một khoản phụ phí `SAL-08` trên hồ sơ thuê (`surcharge_code`, `reason`, `amount_vnd`, `status`, `notes`, `requested_by_username`, `requested_by_role`, `requested_at_display`, `reviewed_by_username`, `review_notes`, `reviewed_at_display`, `evidence_original_name`, `can_download_evidence`, `download_url`).
- **`RentalPaymentReadOnlySummary`**: Khối tổng hợp thanh toán read-only (`base_locked_amount_vnd`, `approved_surcharge_vnd`, `rejected_surcharge_vnd`, `total_receivable_vnd`, `collected_amount_vnd`, `remaining_amount_vnd`, `payment_status`, `payment_due_date_display`, `is_payment_overdue`, `approved_surcharge_count`, `rejected_surcharge_count`, `pending_surcharge_count`).
- **`RentalCompletionExceptionItem`**: Chi tiết chứng từ bổ sung ngoại lệ (`id`, `exception_code`, `category`, `title`, `description`, `proposed_resolution`, `reference_amount_vnd`, `status`, `evidence_original_name`, `evidence_size_bytes`, `download_url`, `requested_by_username`, `requested_by_role`, `requested_at_display`, `reviewed_by_username`, `review_notes`, `reviewed_at_display`, `version`, `can_review`).
- **`RentalDetail` extensions**:
  - `completed_at_display: Optional[str] = None`
  - `completed_by_username: Optional[str] = None`
  - `completion_note: Optional[str] = None`
  - `can_complete: bool = False`
  - `complete_block_reason: Optional[str] = None`
  - `can_create_completion_exception: bool = False`
  - `surcharges: List[RentalSurchargeViewItem] = []`
  - `payment_summary: Optional[RentalPaymentReadOnlySummary] = None`
  - `completion_exceptions: List[RentalCompletionExceptionItem] = []`

---

## 4. State Transition Invariants

```text
RentalStatus:
  RETURNED ──(DSP complete: đủ 2 biên bản giao/nhận + 0 PENDING SAL-08)──▶ COMPLETED [TERMINAL, LOCKED]

ServiceOrder (linked):
  status:           IN_PROGRESS ──▶ COMPLETED
  operational_status: RETURNED  ──▶ COMPLETED
  collected_amount_vnd & payment_status: UNCHANGED (UNPAID / PARTIALLY_PAID / PAID preserved)

RentalCompletionException:
  PENDING ──(MGR approve)──▶ APPROVED [IMMUTABLE]
  PENDING ──(MGR reject)───▶ REJECTED [IMMUTABLE]
```
