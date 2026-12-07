# Research: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Feature**: `049-oka02-template-guidance` | **Date**: 2026-12-02

## 1. Tái sử dụng kho `KnowledgeDocument` & mở rộng `TemplateGuidanceProfile`

- **Decision**: Tái sử dụng `knowledge_documents` (kiểm soát phiên bản `ACTIVE`/`SUPERSEDED` và phân quyền `allowed_roles_json`) kết hợp bảng mới `template_guidance_profiles` lưu danh sách trường cần chuẩn bị phân nhóm `SYSTEM` / `USER_INPUT` / `APPROVAL_REQUIRED`.
- **Rationale**: Đảm bảo đồng bộ một nguồn chân lý về phiên bản `ACTIVE`/`SUPERSEDED` giữa `OKA-01` và `OKA-02`, đồng thời lưu cấu trúc trường chuẩn bị rõ ràng để không bao giờ phải để LLM tự bịa tên trường hay điền giả dữ liệu.

## 2. Truy xuất Top-3 ACTIVE & Bộ mẫu tình huống chuẩn

- **Decision**: Truy xuất chỉ trên các hồ sơ có `status == 'ACTIVE'` và `user_role in allowed_roles`, dùng bộ chấm điểm tiếng Việt (tái sử dụng `OKA01KnowledgeService.normalize_vi` / `tokenize_vi`) trên tiêu đề, tóm tắt tình huống, từ khóa và nội dung `KnowledgeChunk` liên kết, trả về tối đa **top-3** biểu mẫu/SOP.
- **Rationale**: Đạt độ chính xác `>= 95%` trong top-3 trên bộ tình huống chuẩn của 6 phân hệ (`SALES`, `FREIGHT`, `RENTAL`, `WAREHOUSE`, `FINANCE`, `ADMIN`) và loại bỏ hoàn toàn nguy cơ đề xuất bản `SUPERSEDED`.

## 3. Không điền giả dữ liệu & Cảnh báo khi mở `SUPERSEDED`

- **Decision**: Mỗi trường trong `fields_json` chỉ mô tả `field_name`, `field_label`, `category` (`SYSTEM` | `USER_INPUT` | `APPROVAL_REQUIRED`), `source_hint` (lấy từ đâu), và `value: null` (không bao giờ điền giá trị giả). Khi mở trực tiếp `get_template_detail(doc_id)`, nếu `doc.status == 'SUPERSEDED'`, trả về `superseded_warning` kèm `active_replacement` trỏ tới phiên bản `ACTIVE` cùng `doc_code` (nếu có).
- **Rationale**: Tuân thủ 100% yêu cầu nghiệp vụ `OKA-02` trong `01_AI_Requirements.pdf`.
