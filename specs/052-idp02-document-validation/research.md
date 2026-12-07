# Research: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán Chứng Từ

**Feature**: `052-idp02-document-validation` | **Date**: 2026-12-03

## 1. Bảng trường bắt buộc theo loại chứng từ & Tolerance xác định

- **Decision**: Định nghĩa `IDP02_REQUIRED_FIELDS` theo 6 loại chứng từ của `IDP-01` (`QUOTE_APPROVAL`, `POD_DELIVERY`, `RENTAL_HANDOVER`, `WAREHOUSE_DOC`, `PAYMENT_RECEIPT`, `INCIDENT_REPORT`) và bảng `TOLERANCE_CONFIG`:
  - `amount_vnd`: sai số cho phép tối đa `max(10_000 VNĐ, 1% giá trị hệ thống)` — vượt ngưỡng -> `BLOCKING`; trong ngưỡng nhưng `> 0` -> `WARNING`; bằng `0` -> `PASSED`.
  - `quantity` / `weight_kg`: sai số cho phép `0` với đơn vị đếm nguyên (hoặc `<= 2%` cho khối lượng cân) — vượt ngưỡng -> `BLOCKING`.
  - `reference_code`: phải khớp chính xác (case-insensitive) với mã hồ sơ đối chiếu; sai mã hoặc không tìm thấy hồ sơ -> `BLOCKING`.
- **Rationale**: Tuân thủ 100% `01_AI_Requirements.pdf` ("Áp dụng tolerance do Process Owner định nghĩa; không để LLM tự quyết sai lệch được phép") và đảm bảo `Recall >= 0.95` cho lỗi chặn, `False-positive <= 0.10`.

## 2. Nguồn dữ liệu đối chiếu (`IDP-01` reviewed/extracted vs DB hồ sơ gốc)

- **Decision**: Ưu tiên lấy `reviewed_fields_json` nếu nhân viên đã rà soát/chỉnh sửa ở `IDP-01`, ngược lại lấy `extracted_fields_json`. Đối chiếu trực tiếp với `ServiceOrder`, `Trip`, hoặc `WarehouseLot` trong DB.
- **Rationale**: Cho phép nhân viên sửa lỗi OCR ở `IDP-01` rồi bấm kiểm tra lại `IDP-02` ngay trên cùng màn hình `/idp`.
