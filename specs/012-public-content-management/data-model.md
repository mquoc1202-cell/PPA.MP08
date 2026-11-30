# Data Model: Public Website Content Management (PUB-05)

**Feature**: `012-public-content-management` (`PUB-05`)  
**Date**: 2026-11-27

## 1. Entity Relationship Overview

```text
User (existing — extended for ADM role)
 └── role CHECK IN ('DSP', 'SAL', 'MGR', 'ADM')   <-- EXTENDED (FR-001)

PublicContent (existing PUB-01)
 ├── id (PK)
 ├── slug (UNIQUE, String(120))
 ├── page_type ('HOME'|'ABOUT'|'SERVICE'|'FLEET_REF'|'WAREHOUSE_REF'|'PROCESS'|'FAQ'|'CONTACT'|'CUSTOM')
 ├── service_code (NULLABLE, 'FREIGHT'|'RENTAL'|'WAREHOUSE')
 ├── title, summary, body_html, reference_price_note, metadata_json
 ├── status ('DRAFT'|'PUBLISHED'|'HIDDEN')
 ├── sort_order, updated_by, created_at, updated_at
 │
 └── 1:N ──> PublicContentAuditLog (NEW — BR-17)
               ├── id (PK)
               ├── public_content_id (FK -> public_contents.id ON DELETE CASCADE)
               ├── action ('CREATED'|'UPDATED'|'PUBLISHED'|'HIDDEN'|'SET_DRAFT')
               ├── previous_status (NULLABLE)
               ├── new_status (NOT NULL)
               ├── actor_user_id (FK -> users.id ON DELETE SET NULL)
               ├── actor_username (NOT NULL)
               ├── change_summary (NULLABLE, max 500)
               └── created_at (UTC)
```

---

## 2. Database Entities & Extensions

### 2.1 `User` (Mở rộng `src/models/user.py`)

| Field / Constraint | Specification | Notes |
|--------------------|---------------|-------|
| `UserRole.ADM` | `"ADM"` | Vai trò Quản trị hệ thống / Nội dung website (`00_Overall_SRS.pdf`). |
| `User.role` | `String(20)`, `NOT NULL`, `DEFAULT 'DSP'`, `CHECK role IN ('DSP', 'SAL', 'MGR', 'ADM')` | Bổ sung `'ADM'` vào enum và ràng buộc CHECK `ck_user_role_valid` (kèm auto-migration SQLite bảng `users` trong `src/main.py` nếu cần). |

### 2.2 `PublicContent` (Tái sử dụng `src/models/public_content.py`)

Giữ nguyên toàn bộ các cột hiện có theo `008-public-website-info/data-model.md`:
- `PublicContent.id` (`Integer`, PK)
- `PublicContent.slug` (`String(120)`, `NOT NULL`, `UNIQUE`, `INDEX`, chuẩn lowercase `[a-z0-9-]`)
- `PublicContent.page_type` (`String(30)`, `NOT NULL`, `INDEX`)
- `PublicContent.service_code` (`String(20)`, `NULLABLE`, `INDEX`, bắt buộc thuộc `('FREIGHT', 'RENTAL', 'WAREHOUSE')` khi khác null)
- `PublicContent.title` (`String(200)`, `NOT NULL`, `length 1..200`)
- `PublicContent.summary` (`String(500)`, `NULLABLE`)
- `PublicContent.body_html` (`Text`, `NOT NULL`, bắt buộc qua `sanitize_html` `NFR-12`)
- `PublicContent.reference_price_note` (`String(500)`, `NULLABLE`)
- `PublicContent.metadata_json` (`Text`, `NULLABLE`, JSON dict hợp lệ cho thông tin liên hệ / FAQ / thông số tham khảo)
- `PublicContent.status` (`String(20)`, `NOT NULL`, `DEFAULT 'DRAFT'`, `CHECK IN ('DRAFT', 'PUBLISHED', 'HIDDEN')`)
- `PublicContent.sort_order` (`Integer`, `NOT NULL`, `DEFAULT 0`)
- `PublicContent.updated_by` (`String(50)`, `NULLABLE` — nội bộ `BR-17`, cấm lộ ra `PublicContentView`)
- `PublicContent.created_at`, `PublicContent.updated_at` (`DateTime`, `NOT NULL`, UTC)

### 2.3 `PublicContentAuditLog` (Bảng mới trong `src/models/public_content_audit.py`)

| Column | Type / Constraints | Description |
|--------|--------------------|-------------|
| `id` | `Integer`, PK, Auto-increment | Khóa chính tự tăng. |
| `public_content_id` | `Integer`, `ForeignKey("public_contents.id", ondelete="CASCADE")`, `NOT NULL`, `INDEX` | Khóa ngoại trỏ tới trang nội dung tương ứng. |
| `action` | `String(20)`, `NOT NULL`, `CHECK IN ('CREATED', 'UPDATED', 'PUBLISHED', 'HIDDEN', 'SET_DRAFT')` | Hành động CMS đã thực hiện (`BR-17`). |
| `previous_status` | `String(20)`, `NULLABLE`, `CHECK IN ('DRAFT', 'PUBLISHED', 'HIDDEN')` | Trạng thái trước thao tác (null khi tạo mới). |
| `new_status` | `String(20)`, `NOT NULL`, `CHECK IN ('DRAFT', 'PUBLISHED', 'HIDDEN')` | Trạng thái sau thao tác. |
| `actor_user_id` | `Integer`, `ForeignKey("users.id", ondelete="SET NULL")`, `NULLABLE` | ID tài khoản `ADM` thực hiện thao tác. |
| `actor_username` | `String(50)`, `NOT NULL`, `length 1..50` | Tên tài khoản thực hiện (`BR-17` audit trail). |
| `change_summary` | `String(500)`, `NULLABLE` | Mô tả tóm tắt thay đổi (ví dụ cập nhật tiêu đề/liên hệ/trạng thái). |
| `created_at` | `DateTime`, `NOT NULL`, UTC, `INDEX` | Thời điểm ghi nhận thay đổi (hiển thị theo `Asia/Ho_Chi_Minh`). |

---

## 3. Pydantic Input & Output Schemas (`src/schemas/cms_content.py`)

### 3.1 Input Schemas
- **`CmsContentCreateRequest`**:
  - `slug: str` (`min_length=2`, `max_length=120`, chuẩn hóa `strip().lower()`, regex `^[a-z0-9]+(?:-[a-z0-9]+)*$`)
  - `page_type: Literal["HOME", "ABOUT", "SERVICE", "FLEET_REF", "WAREHOUSE_REF", "PROCESS", "FAQ", "CONTACT", "CUSTOM"]`
  - `service_code: Optional[Literal["FREIGHT", "RENTAL", "WAREHOUSE"]] = None`
  - `title: str` (`min_length=1`, `max_length=200`, cấm ký tự script/HTML thô `NFR-12`)
  - `summary: Optional[str] = Field(default=None, max_length=500)`
  - `body_html: str` (`min_length=1`, qua bộ lọc allowlist XSS `NFR-12`)
  - `reference_price_note: Optional[str] = Field(default=None, max_length=500)`
  - `metadata_json: Optional[str] = None` (khi `page_type == "CONTACT"`, có thể cập nhật kèm hoặc ghi đè bằng các trường có cấu trúc `hotline`, `hotline_display`, `email`, `address`, `working_hours`; kiểm tra JSON dict hợp lệ và khử script `NFR-12`)
  - `status: Literal["DRAFT", "PUBLISHED", "HIDDEN"] = "DRAFT"`
  - `sort_order: int = Field(default=0, ge=0, le=9999)`
- **`CmsContentUpdateRequest`**: cùng tập trường ràng buộc (hỗ trợ cập nhật slug nếu chưa trùng hoặc giữ nguyên slug cũ).
- **`CmsContentStatusRequest`**:
  - `status: Literal["DRAFT", "PUBLISHED", "HIDDEN"]`
  - `reason: Optional[str] = Field(default=None, max_length=300)`

### 3.2 Output Schemas (`ADM` CMS Only — `NFR-01`)
- **`CmsContentAuditItem`**: `id`, `action`, `previous_status`, `new_status`, `actor_username`, `change_summary`, `created_at_display` (`DD/MM/YYYY HH:MM (Asia/Ho_Chi_Minh)`).
- **`CmsContentSummary`**: `id`, `slug`, `page_type`, `service_code`, `title`, `status`, `sort_order`, `updated_by`, `updated_at_display`.
- **`CmsContentDetail`** (kế thừa/mở rộng `CmsContentSummary`): bổ sung `summary`, `body_html`, `reference_price_note`, `metadata_json`, `metadata`, `created_at_display`, `audit_logs: List[CmsContentAuditItem]`.
- **`CmsContentPreview`**: `id`, `status`, `is_published: bool`, `public_view: PublicContentView`, `preview_notice: str`.
