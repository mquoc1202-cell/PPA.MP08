# Data Model: 008-public-website-info (PUB-01)

**Feature**: Website Công Khai — Thông Tin Công Ty và Dịch Vụ (`PUB-01`)  
**Date**: 2026-11-27

## 1. Database Entity: `PublicContent` (`public_contents`)

Đại diện cho một trang hoặc mục nội dung công khai trên website doanh nghiệp, tách biệt khỏi template hiển thị (`GUIDE-PUB-001`) và sẵn sàng cho màn hình quản trị CMS ở `PUB-05`.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | `Integer` | PK, Auto-increment | Định danh nội bộ bản ghi |
| `slug` | `String(120)` | NOT NULL, UNIQUE, INDEX | Định danh đường dẫn thân thiện (ví dụ: `home`, `about`, `van-tai-noi-dia`, `thue-xe-tu-lai`, `kho-luu-ngan-han`, `fleet`, `warehouse`, `process`, `faq`, `contact`) |
| `page_type` | `String(30)` | NOT NULL, CHECK IN (`HOME`, `ABOUT`, `SERVICE`, `FLEET_REF`, `WAREHOUSE_REF`, `PROCESS`, `FAQ`, `CONTACT`, `CUSTOM`) | Phân nhóm trang/mục nội dung công khai |
| `service_code` | `String(20)` | NULLABLE, CHECK IN (`FREIGHT`, `RENTAL`, `WAREHOUSE`) | Mã dịch vụ liên kết (chỉ dùng cho trang `SERVICE` hoặc nội dung gắn với 1 trong 3 dịch vụ) |
| `title` | `String(200)` | NOT NULL | Tiêu đề hiển thị (1–200 ký tự) |
| `summary` | `String(500)` | NULLABLE | Mô tả ngắn hiển thị trên thẻ dịch vụ / trang chủ |
| `body_html` | `Text` | NOT NULL | Nội dung chính đã được làm sạch qua `sanitize_html()` (`NFR-12`) |
| `reference_price_note` | `String(500)` | NULLABLE | Ghi chú mức giá tham khảo (nếu có); luôn hiển thị kèm nhãn không phải báo giá cam kết (`FR-004`) |
| `metadata_json` | `Text` | NULLABLE | Chuỗi JSON cấu trúc phụ trợ công khai (thông số xe/tải trọng tham khảo, thông số kho, các bước quy trình, danh sách câu hỏi FAQ, kênh hotline/email/địa chỉ liên hệ). Tuyệt đối không chứa dữ liệu nội bộ (`BR-18`). |
| `status` | `String(20)` | NOT NULL, DEFAULT `'DRAFT'`, CHECK IN (`DRAFT`, `PUBLISHED`, `HIDDEN`) | Trạng thái xuất bản (`PUB-01`, `PUB-05`) |
| `sort_order` | `Integer` | NOT NULL, DEFAULT `0` | Thứ tự sắp xếp hiển thị |
| `updated_by` | `String(50)` | NULLABLE | Tài khoản nội bộ cập nhật gần nhất (chỉ dùng nội bộ/audit, không trả về cho khách `GST`) |
| `created_at` | `DateTime` | NOT NULL, UTC | Thời điểm tạo |
| `updated_at` | `DateTime` | NOT NULL, UTC | Thời điểm cập nhật gần nhất |

### Validation & Business Rules

1. **Publish Gate (`FR-003`)**: Mọi truy vấn phục vụ người dùng công khai (`GST`) bắt buộc lọc `PublicContent.status == PublishStatus.PUBLISHED.value`. Các bản ghi `DRAFT` và `HIDDEN` không bao giờ được trả về trên các route công khai, kể cả khi truy cập trực tiếp bằng `slug`.
2. **XSS Sanitization (`NFR-12`)**: Mọi nội dung `body_html` trước khi hiển thị ra giao diện phải đi qua bộ lọc `PublicContentService.sanitize_html()` để loại bỏ thẻ/thuộc tính thực thi script.
3. **Reference Pricing Disclaimer (`FR-004`)**: Nếu `reference_price_note` có giá trị, tầng Service tự động gắn nhãn chuẩn `"Giá tham khảo — không phải báo giá cam kết"` vào ViewModel để template hiển thị nhất quán.
4. **Operational Data Isolation (`BR-18`, `ORG-COM-001`)**: `PublicContent` hoàn toàn độc lập với `Truck`, `Driver`, `ResourceBooking`, `Trip`, `User`.

---

## 2. State Transitions (`PublishStatus`)

Trong phạm vi `PUB-01` (chỉ đọc công khai):
- `PUBLISHED`: Hiển thị công khai trên các danh mục và đường dẫn trực tiếp.
- `DRAFT`: Bản nháp — ẩn hoàn toàn với khách truy cập; truy cập trực tiếp trả `404`.
- `HIDDEN`: Đã ẩn — ẩn hoàn toàn với khách truy cập; truy cập trực tiếp trả `404`.

*(Luồng chuyển trạng thái `DRAFT` ↔ `PUBLISHED` ↔ `HIDDEN` bởi vai trò `ADM` sẽ được hoàn thiện giao diện quản trị ở `PUB-05`, nhưng ràng buộc hiển thị ở tầng đọc đã thực thi đầy đủ từ `PUB-01`.)*

---

## 3. Public Read-Only DTOs (`src/schemas/public_content.py`)

Đảm bảo tách biệt hoàn toàn dữ liệu trả về UI khỏi ORM model và tuân thủ `BR-18` (loại bỏ `updated_by`, trạng thái nháp/ẩn):

- **`PublicContentView`**:
  - `slug: str`
  - `page_type: str`
  - `service_code: Optional[str]`
  - `title: str`
  - `summary: Optional[str]`
  - `body_html: str` *(đã sanitize)*
  - `reference_price_note: Optional[str]`
  - `price_disclaimer: Optional[str]` *(tự động điền khi có `reference_price_note`)*
  - `metadata: Dict[str, Any]` *(parsed JSON an toàn)*
- **`PublicHomeContext`**:
  - `hero: Optional[PublicContentView]`
  - `about_summary: Optional[PublicContentView]`
  - `services: List[PublicContentView]` *(tối đa 3 dịch vụ `PUBLISHED`)*
  - `process_preview: Optional[PublicContentView]`
  - `contact: Optional[PublicContentView]`
- **`ServiceRequestEntryView`**:
  - `selected_service: Optional[str]` (`FREIGHT` | `RENTAL` | `WAREHOUSE` | `None`)
  - `service_label: Optional[str]`
  - `contact: Optional[PublicContentView]`
