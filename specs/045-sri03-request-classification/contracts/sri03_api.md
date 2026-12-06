# API & UI Contracts: SRI-03

## 1. REST API (`/api/v1/ai/sri-03/...`)

### 1.1 Chạy phân loại dịch vụ, ý định và mức ưu tiên
- **Endpoint**: `POST /api/v1/ai/sri-03/requests/{request_code}/classify`
- **Auth / RBAC**: Chỉ `SAL` (`401` chưa đăng nhập, `403` sai vai trò).
- **Request Body** (JSON, optional `source_text`):
  ```json
  { "source_text": "Cần thuê xe 3.5 tấn gấp hôm nay, xin báo giá" }
  ```
- **Response `200 OK`**: Trả về `ClassificationResultItem` gồm `id`, `request_code`, `interaction_code`, `predicted_service_type`, `predicted_intent`, `predicted_priority`, `confidence_score`, `signals`, `review_status`, `model_name`, `used_fallback`, `latency_ms`, `version`.

### 1.2 Xác nhận A1 / Chỉnh sửa / Từ chối nhãn (`SAL`)
- **Endpoint**: `POST /api/v1/ai/sri-03/classifications/{classification_id}/review`
- **Auth / RBAC**: Chỉ `SAL`.
- **Request Body**:
  ```json
  {
    "decision": "EDITED",
    "final_service_type": "RENTAL",
    "final_intent": "QUOTE_REQUEST",
    "final_priority": "HIGH",
    "review_note": "Điều chỉnh ưu tiên từ URGENT xuống HIGH",
    "version": 1
  }
  ```
- **Errors**: `400` nếu thiếu nhãn khi `EDITED` hoặc đã review rồi; `409` nếu sai `version`.

### 1.3 Thống kê chất lượng & False Alarm (`MGR` / `ADM`)
- **Endpoint**: `GET /api/v1/ai/sri-03/metrics`
- **Auth / RBAC**: Chỉ `MGR` hoặc `ADM`.
- **Response `200 OK`**: `ClassificationMetricsResponse` gồm `total_classifications`, `accepted_count`, `edited_count`, `rejected_count`, `pending_count`, `urgent_high_total`, `urgent_high_false_alarm_count`, `false_alarm_rate`, `service_type_distribution`.

## 2. SSR Web Integration (`/sales/requests/{request_code}`)

- Bổ sung thẻ **Phân Loại Dịch Vụ, Ý Định & Ưu Tiên (AI SRI-03)** trên `sales/requests/detail.html` với nút **Phân loại (AI)**, hiển thị badge nhãn + độ tin cậy + dấu hiệu giải thích, và form **Chấp nhận / Sửa nhãn / Từ chối**.
