# Data Model: Quản Lý Phiên Bản và Phản Hồi Báo Giá (SAL-05)

**Feature**: `017-quote-versioning-feedback`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/spec.md)

## 1. Thực Thể Mở Rộng & Thực Thể Mới (SQLAlchemy ORM / SQLite)

### 1.1. `Quote` (`src/models/quote.py` — Bảng `quotes` đã có)
Không thay đổi cột vật lý (đã có sẵn `parent_quote_id` từ `SAL-04`); bổ sung relationships:
- `parent_quote`: `relationship("Quote", remote_side=[id], foreign_keys=[parent_quote_id])`
- `feedback`: `relationship("QuoteFeedback", back_populates="quote", uselist=False, cascade="all, delete-orphan")`

### 1.2. `QuoteFeedback` (Mới — `src/models/quote_feedback.py`, Bảng `quote_feedbacks`)
Lưu bất biến phản hồi của khách hàng đối với một báo giá `SENT` còn hiệu lực (`BR-04`, `NFR-07`, `BR-17`):

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `quote_id` | `Integer`, FK `quotes.id` (`ON DELETE CASCADE`), UNIQUE, NOT NULL, INDEX | Mỗi phiên bản báo giá có tối đa 1 phản hồi |
| `outcome` | `String(20)`, NOT NULL, `CHECK IN ('ACCEPTED', 'REJECTED')` | Kết quả phản hồi của khách hàng |
| `contact_channel` | `String(20)`, NOT NULL, `CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')` | Kênh tiếp nhận phản hồi |
| `actual_feedback_at` | `DateTime`, NOT NULL, UTC naive | Thời điểm khách phản hồi thực tế (không ở tương lai; cho phép ghi muộn) |
| `feedback_content` | `String(2000)`, NULLABLE | Nội dung phản hồi / lý do chấp thuận hoặc từ chối |
| `evidence_original_name` | `String(255)`, NULLABLE | Tên tệp gốc đã làm sạch (chỉ hiển thị) |
| `evidence_stored_name` | `String(120)`, NULLABLE | Tên tệp UUID ngẫu nhiên lưu ngoài thư mục `/static` (ví dụ `<hex>.pdf`) |
| `evidence_content_type` | `String(100)`, NULLABLE | MIME type thực tế (`application/pdf`, `image/jpeg`, `image/png`) |
| `evidence_size_bytes` | `Integer`, NULLABLE, `CHECK evidence_size_bytes IS NULL OR (evidence_size_bytes >= 1 AND evidence_size_bytes <= 5242880)` | Dung lượng byte (`<= 5 MB` theo `NFR-07`) |
| `recorded_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | ID nhân viên `SAL` ghi nhận |
| `recorded_by_username` | `String(50)`, NOT NULL, `length 1..50` | Snapshot tài khoản ghi nhận |
| `created_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm ghi nhận lên hệ thống (SRS Mục 5) |

> Ràng buộc nghiệp vụ tại Service: phải có `feedback_content` (`>= 3` ký tự) HOẶC `evidence_stored_name` (không rỗng).

## 2. Mở Rộng DTOs (`src/schemas/quote.py` & `src/schemas/sales_request.py`)

- **`QuoteFeedbackItem`**:
  - `id: int`
  - `outcome: str` (`ACCEPTED` | `REJECTED`)
  - `contact_channel: str`
  - `actual_feedback_at_display: str`
  - `recorded_at_display: str`
  - `feedback_content: Optional[str] = None`
  - `has_evidence: bool = False`
  - `evidence_original_name: Optional[str] = None`
  - `evidence_size_bytes: Optional[int] = None`
  - `recorded_by_username: str`
- Mở rộng **`QuoteSummaryItem`** (đã có trong `src/schemas/quote.py`):
  - `parent_quote_id: Optional[int] = None`
  - `parent_quote_code: Optional[str] = None`
- Mở rộng **`QuoteDetail`** (kế thừa `QuoteSummaryItem`):
  - `can_revise: bool = False` (true khi `status in {'SENT', 'REJECTED'}` và yêu cầu chưa có bản `ACCEPTED`/đơn)
  - `can_record_feedback: bool = False` (true khi `effective_status == 'SENT'` và yêu cầu chưa có bản `ACCEPTED`/đơn)
  - `feedback: Optional[QuoteFeedbackItem] = None`
  - `version_history: List[QuoteSummaryItem] = Field(default_factory=list)`
- Mở rộng **`SalesRequestDetail`** (`src/schemas/sales_request.py`):
  - `quotes: List[QuoteSummaryItem] = Field(default_factory=list)` (hiển thị lịch sử phiên bản báo giá trực tiếp trên chi tiết yêu cầu).
