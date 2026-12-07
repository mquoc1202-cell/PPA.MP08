# API & UI Contracts: SRI-02

## 1. REST API (`/api/v1/ai/sri-02/...`)

### 1.1 Chạy kiểm tra yêu cầu trùng hoặc liên quan
- **Endpoint**: `POST /api/v1/ai/sri-02/requests/{request_code}/check`
- **Auth / RBAC**: Chỉ `SAL` (`401` nếu chưa đăng nhập, `403` nếu sai vai trò).
- **Response `200 OK`**: Trả về `DuplicateCheckResponse` gồm `request_code`, `interaction_code`, `model_name`, `used_fallback`, `latency_ms`, `candidates` (tối đa **5** `DuplicateCandidateItem`: `id`, `candidate_request_code`, `candidate_status`, `candidate_service_type`, `candidate_customer_name`, `similarity_score`, `match_reasons`, `decision_status`, `version`).

### 1.2 Ghi nhận quyết định xử lý cảnh báo trùng (`SAL`)
- **Endpoint**: `POST /api/v1/ai/sri-02/candidates/{candidate_id}/decision`
- **Auth / RBAC**: Chỉ `SAL`.
- **Request Body**:
  ```json
  {
    "decision": "CONFIRMED_DUPLICATE",
    "decision_note": "Khách gửi lặp từ form website và gọi điện",
    "version": 1
  }
  ```
  (`decision` thuộc `CONFIRMED_DUPLICATE`, `LINKED_FOLLOWUP`, `NOT_DUPLICATE`).
- **Response `200 OK`**: Trả về `DuplicateCandidateItem` đã cập nhật `decision_status` và đồng bộ `feedback_status` vào `AIInteractionLog`.
- **Errors**: `400` nếu đã chốt trước đó; `409` nếu sai `version`.

### 1.3 Thống kê tỷ lệ cảnh báo bị bỏ qua (`MGR` / `ADM`)
- **Endpoint**: `GET /api/v1/ai/sri-02/metrics`
- **Auth / RBAC**: Chỉ `MGR` hoặc `ADM`.
- **Response `200 OK`**: `DuplicateMetricsResponse` gồm `total_checks`, `total_candidates`, `pending_ignored_count`, `confirmed_duplicate_count`, `linked_followup_count`, `not_duplicate_count`, `ignored_rate`.

## 2. SSR Web Integration (`/sales/requests/{request_code}`)

- Trên trang chi tiết yêu cầu của `SAL`, bổ sung thẻ **Phát hiện yêu cầu trùng / liên quan (AI SRI-02)** với nút **Kiểm tra trùng (AI)**, bảng tối đa 5 ứng viên kèm điểm tương đồng, lý do khớp, và 3 nút thao tác (`Xác nhận trùng`, `Liên kết bổ sung`, `Không trùng`).
