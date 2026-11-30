# Research: Xuất danh sách báo cáo (ADM-06)

## 1. Chống CSV / Formula Injection
- **Decision**: Mọi giá trị văn bản ghi vào ô CSV đều đi qua hàm `sanitize_csv_cell(val)`. Nếu chuỗi (sau `lstrip()` hoặc ngay ký tự đầu) bắt đầu bằng `=`, `+`, `-`, `@`, `\t`, `\r`, thêm dấu nháy đơn `'` ở đầu (ví dụ `'=CMD|...`), đồng thời chuẩn hóa UTF-8 with BOM (`utf-8-sig`) để Excel hiển thị đúng tiếng Việt.
- **Rationale**: Đáp ứng yêu cầu ADM-06 (*"làm an toàn trường văn bản bắt đầu bằng ký tự có thể bị phần mềm bảng tính coi là công thức"*).

## 2. Phân quyền xuất theo từng loại báo cáo
- **Decision**:
  - `ORDERS`: `["MGR", "SAL"]`
  - `VEHICLE_SCHEDULE`: `["MGR", "SAL", "DSP"]`
  - `INVENTORY`: `["MGR", "SAL", "WHS", "DSP"]`
  - `RECEIVABLES`: `["MGR", "SAL", "FIN"]`
  - Nếu `current_user` không giữ bất kỳ vai trò nào trong tập được phép của loại báo cáo đó → trả `403`.
- **Rationale**: Khớp hoàn toàn ma trận quyền của `00_Overall_SRS.pdf` và `ADM-06`.

## 3. Metadata & Tổng đối chiếu trong tệp CSV
- **Decision**: 3 dòng đầu của tệp CSV chứa metadata (`Loại báo cáo`, `Điều kiện lọc`, `Thời điểm xuất (Asia/Ho_Chi_Minh)`), tiếp theo là header cột rõ nghĩa (`Mã`, `Trạng thái`, `Ngày`, `Đơn vị/Khách hàng`, `Số tiền (VND)`, ...), các dòng dữ liệu theo phạm vi `ALL` (toàn bộ kết quả khớp bộ lọc) hoặc `PAGE` (theo `page`/`page_size`), và dòng cuối là `TỔNG ĐỐI CHIẾU` (tổng số dòng + tổng tiền nếu là báo cáo tài chính/đơn).
- **Rationale**: Đảm bảo đối chiếu chính xác ngoài hệ thống và không bị cắt bởi phân trang khi chọn `ALL`.

## 4. Audit `BR-17`
- **Decision**: Tạo bảng `report_export_audit_logs` (`ReportExportAuditLog`) ghi nhận mỗi lượt xuất thành công (và tích hợp đọc được trong `AuditLookupRepository` của `ADM-04`). Nếu xảy ra lỗi trước khi xuất xong, không ghi hoặc thay đổi dữ liệu nghiệp vụ.
