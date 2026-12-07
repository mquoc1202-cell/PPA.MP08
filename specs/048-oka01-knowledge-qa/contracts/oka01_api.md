# API & SSR Contracts: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ

**Feature**: `048-oka01-knowledge-qa` | **Date**: 2026-12-02

## 1. REST API (`/api/v1/ai/oka-01`)

Tất cả response dùng envelope `ApiResponse` (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

### 1.1 Hỏi đáp tri thức theo vai trò

- **Endpoint**: `POST /api/v1/ai/oka-01/ask`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM` (401 nếu chưa đăng nhập)
- **Request Body** (`KnowledgeAskInput`):
  ```json
  {
    "question": "Điều kiện hủy đơn trước khi thực hiện và cần dùng biểu mẫu nào?",
    "top_k": 5
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "success": true,
    "data": {
      "turn_id": 15,
      "question": "Điều kiện hủy đơn trước khi thực hiện và cần dùng biểu mẫu nào?",
      "insufficient_evidence": false,
      "policy_rule": "Theo POL-ORD-001 (v1.0): Chỉ được hủy khi đơn chưa bàn giao thực hiện...",
      "sop_steps": "Theo SOP-ORD-002 (v1.0): SAL kiểm tra trạng thái, ghi lý do hủy và trình duyệt...",
      "templates": ["TPL-ORD-CAN-001"],
      "missing_info": [],
      "conflict_notice": null,
      "citations": [
        {
          "chunk_id": 4,
          "doc_code": "POL-ORD-001",
          "title": "Chính sách hủy đơn trước thực hiện",
          "doc_type": "POLICY",
          "version": "1.0",
          "section_path": "1. Điều kiện áp dụng",
          "excerpt": "..."
        }
      ],
      "feedback_status": null,
      "provider_source": "FALLBACK"
    },
    "error": null,
    "meta": {}
  }
  ```

### 1.2 Mở xem đúng đoạn nguồn (Citation)

- **Endpoint**: `GET /api/v1/ai/oka-01/chunks/{chunk_id}`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Guard**: Kiểm tra `current_user.role` có nằm trong `document.allowed_roles` hay không. Nếu không -> trả `403 Forbidden` (không lộ nội dung).

### 1.3 Gửi phản hồi Đúng / Sai / Thiếu

- **Endpoint**: `POST /api/v1/ai/oka-01/turns/{turn_id}/feedback`
- **Role**: Chủ sở hữu lượt hỏi hoặc `MGR`/`ADM`
- **Request Body** (`KnowledgeFeedbackInput`):
  ```json
  {
    "feedback_status": "CORRECT",
    "feedback_note": "Trích dẫn đúng policy hiện hành"
  }
  ```
- **Validation**: `feedback_status` thuộc `CORRECT | INCORRECT | INCOMPLETE`.

### 1.4 Nạp tài liệu tri thức (Ingestion)

- **Endpoint**: `POST /api/v1/ai/oka-01/documents`
- **Role**: `MGR`, `ADM` (403 với các vai trò khác)
- **Request Body** (`KnowledgeDocumentCreateInput`): `doc_code`, `title`, `doc_type`, `version`, `status`, `effective_date`, `subsystem`, `allowed_roles`, `srs_refs`, `content_markdown`.

### 1.5 Thống kê chất lượng OKA-01

- **Endpoint**: `GET /api/v1/ai/oka-01/metrics`
- **Role**: `MGR`, `ADM` (403 với `SAL`, `DSP`, `WHS`, `FIN`)
- **Response `200 OK`**: `total_turns`, `insufficient_evidence_count`, `correct_count`, `incorrect_count`, `incomplete_count`, `unrated_count`, `accuracy_rate`, `active_document_count`.

## 2. SSR Routes (`src/web/knowledge.py`)

- `GET /knowledge`: Hiển thị giao diện hỏi đáp tri thức (lịch sử câu hỏi gần đây của user + form hỏi đáp + cấu trúc Policy/SOP/Template + modal xem đoạn nguồn).
- `POST /knowledge/ask`: Xử lý câu hỏi và render lại kết quả kèm citation.
- `POST /knowledge/turns/{turn_id}/feedback`: Lưu phản hồi `CORRECT`/`INCORRECT`/`INCOMPLETE` và redirect `303`.
