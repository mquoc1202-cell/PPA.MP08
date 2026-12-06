# Research: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Feature**: `050-oka04-context-assistant` | **Date**: 2026-12-03

## 1. Đọc trạng thái thực tế từ hệ thống & Chống stale context

- **Decision**: `OKA04ContextService` không tin cậy trạng thái do client gửi làm nguồn sự thật; luôn truy vấn trực tiếp từ DB (`ServiceOrder`, `Trip`, `WarehouseLot`, hoặc `RECEIVABLE` trên `ServiceOrder`). Nếu client truyền `expected_status` hoặc `expected_version` và giá trị thực tế trong DB khác biệt, hệ thống trả về `stale_context = True` và yêu cầu người dùng tải lại màn hình thay vì dùng context cũ.
- **Rationale**: Đáp ứng điều kiện nghiệm thu `01_AI_Requirements.pdf` trang 4 ("Khi dữ liệu đã thay đổi sau lúc mở màn hình, trợ lý yêu cầu tải lại thay vì dùng context cũ").

## 2. Phân tách Rule cứng SRS vs Hướng dẫn vận hành (tài liệu `ACTIVE`)

- **Decision**: Xây dựng bảng quy tắc chuyển trạng thái xác định (`SRS_TRANSITION_RULES`) cho cả 4 đối tượng (`ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`) bao gồm trạng thái chính và ngoại lệ (thiếu POD ở `TRIP`, đơn đã thực hiện bị chặn hủy theo `BR-15`, khoản thu đã tất toán/còn dư nợ), kết hợp truy xuất tài liệu `ACTIVE` từ `KnowledgeDocument` (`POL-ORD-001`, `POL-TRN-001`, `SOP-WHS-002`, `POL-FIN-001`, ...).
- **Rationale**: Đảm bảo 100% checklist không bao giờ đề xuất chuyển trạng thái trái SRS, mọi đề xuất đều có căn cứ tài liệu `ACTIVE`.

## 3. Lọc liên kết thao tác theo vai trò & Read-only A0

- **Decision**: Mỗi bước checklist hợp lệ gắn `allowed_roles` và `action_url` (chỉ là liên kết GET/chuyển trang, không tự gọi POST/PUT/DELETE thay đổi dữ liệu). Trước khi trả response, lọc `action_url = None` và `can_execute = False` nếu `current_user.role` không nằm trong `allowed_roles`.
- **Rationale**: Tuân thủ tuyệt đối mức tự động hóa `A0` và kiểm soát phân quyền.
