# API & UI Contracts: SRI-04

## 1. REST API (`/api/v1/ai/sri-04/...`)

### 1.1 Chạy trích xuất thông tin nghiệp vụ
- **Endpoint**: `POST /api/v1/ai/sri-04/requests/{request_code}/extract`
- **Auth / RBAC**: Chỉ `SAL` (`401` chưa đăng nhập, `403` sai vai trò).
- **Request Body** (JSON, optional `source_text` và `service_type`):
  ```json
  { "source_text": "Chở 1.5 tấn từ Kho Tân Bình đến Cảng Cát Lái lúc 08:30 ngày 05/12, liên hệ Anh Minh 0909123456" }
  ```
- **Response `200 OK`**: `ExtractionResultItem` gồm `id`, `request_code`, `service_type`, `fields` (mỗi trường có `field_name`, `value`, `source_span`, `confidence`, `field_status`, `needs_manual_review`, `validation_warning`), `warnings`, `review_status`, `version`.

### 1.2 Xác nhận / Chỉnh sửa từng trường (`SAL`)
- **Endpoint**: `POST /api/v1/ai/sri-04/extractions/{extraction_id}/review`
- **Auth / RBAC**: Chỉ `SAL`.
- **Request Body**:
  ```json
  {
    "decision": "CORRECTED",
    "field_updates": [
      { "field_name": "estimated_weight_kg", "value": "1600", "status": "CORRECTED" },
      { "field_name": "phone", "value": "0909123456", "status": "CONFIRMED" }
    ],
    "review_note": "Sửa lại khối lượng theo cân thực tế",
    "version": 1
  }
  ```
- **Errors**: `400` nếu đã review; `409` nếu sai `version`.

### 1.3 Thống kê chất lượng trích xuất (`MGR` / `ADM`)
- **Endpoint**: `GET /api/v1/ai/sri-04/metrics`
- **Auth / RBAC**: Chỉ `MGR` hoặc `ADM`.
- **Response `200 OK`**: `ExtractionMetricsResponse` gồm `total_extractions`, `total_fields`, `confirmed_fields`, `corrected_fields`, `extracted_pending_fields`, `low_confidence_fields`, `confirmation_rate`.

## 2. SSR Web Integration (`/sales/requests/{request_code}`)

- Bổ sung thẻ **Trích Xuất Thông Tin Nghiệp Vụ (AI SRI-04)** trên `sales/requests/detail.html` với nút **Trích xuất thông tin (AI)**, bảng hiển thị từng trường (`Tên trường`, `Giá trị chỉnh sửa`, `Span nguồn`, `Độ tin cậy`, `Trạng thái / Cảnh báo Stage 1`), và nút **Xác nhận / Lưu chỉnh sửa** / **Từ chối**.
