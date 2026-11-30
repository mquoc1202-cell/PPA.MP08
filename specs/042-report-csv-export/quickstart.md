# Quickstart Validation: Xuất danh sách báo cáo (ADM-06)

1. Đăng nhập `mgr_user` → mở **Xuất Báo Cáo** (`/reports/export`), chọn `ORDERS` / `RECEIVABLES` và nhấn **Tải CSV**.
2. Kiểm tra tệp CSV tải xuống có UTF-8 BOM, thông tin loại báo cáo + điều kiện lọc + thời điểm xuất (`Asia/Ho_Chi_Minh`), tổng đối chiếu khớp danh sách nguồn.
3. Thử xuất `RECEIVABLES` bằng `dsp_user` hoặc `whs_user` → bị `403`.
4. Chạy `pytest tests/unit/test_report_export_service.py tests/contract/test_report_export_api.py tests/integration/test_report_export_workflow.py -v`.
