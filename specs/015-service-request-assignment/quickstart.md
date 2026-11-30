# Quickstart Validation Guide: Phân Công Phụ Trách và Nhật Ký Trao Đổi (SAL-03)

**Feature**: `015-service-request-assignment`  
**Prerequisites**: Python 3.11+, virtualenv đã cài đặt phụ thuộc (`pytest`, `fastapi`, `sqlalchemy`, `httpx`), module `SAL-01` và `SAL-02` đang hoạt động.

## 1. Khởi Chạy Kiểm Thử Tự Động

Chạy các bộ test đơn vị, hợp đồng API và tích hợp end-to-end cho `SAL-03`:

```powershell
pytest tests/unit/test_sales_assignment_service.py tests/contract/test_sales_assignment_api.py tests/integration/test_sales_assignment_workflow.py -v
```

Chạy kiểm tra hồi quy toàn hệ thống sau khi hoàn tất:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh Thủ Công / Integration

1. **Lọc yêu cầu chưa phân công & Gán nhân sự `SAL` (`US1`)**:
   - Tạo 1 yêu cầu từ cổng công khai `/requests/new` (mặc định `assigned_user_id = None`).
   - Đăng nhập tài khoản `SAL` -> mở `/sales/requests`, chọn checkbox **Chưa có người phụ trách** (`unassigned=true`) -> thấy yêu cầu vừa tạo.
   - Mở chi tiết `/sales/requests/{request_code}` -> chọn nhân sự `SAL` `ACTIVE` -> nhấn **Gán Phụ Trách** -> kiểm tra cột phụ trách và bảng lịch sử phân công `ASSIGNED`.
   - Điều chuyển sang một nhân sự `SAL` `ACTIVE` khác -> bắt buộc nhập lý do (`>= 3` ký tự) -> lịch sử hiển thị `REASSIGNED` kèm tên người cũ → người mới và lý do (`BR-17`).
   - Gửi yêu cầu gán tới user `DSP` hoặc user `INACTIVE` qua `/api/v1/sales/intake/requests/{request_code}/assignee` -> hệ thống trả HTTP `400`.

2. **Nhật ký trao đổi đa kênh & Kiểm soát thời gian thực tế (`US2`)**:
   - Trên chi tiết `/sales/requests/{request_code}`, gửi bản ghi trao đổi với kênh `PHONE`, nội dung trao đổi, thời gian thực tế 2 giờ trước (ghi nhận muộn), và việc cần tiếp theo -> lưu thành công và hiển thị tách biệt **Thời gian thực tế** vs **Ghi nhận lúc** (`Asia/Ho_Chi_Minh`).
   - Thử gửi thời gian thực tế tương lai (`+2 giờ`) -> nhận HTTP `400`, dữ liệu đã nhập trong form được giữ nguyên.

3. **Bất biến & Bổ sung bản đính chính (`US3`)**:
   - Kiểm tra không có nút Sửa/Xóa và không có endpoint `PUT`/`PATCH`/`DELETE` cho bản ghi trao đổi đã lưu.
   - Chọn **Đính chính** gắn với bản ghi trao đổi gốc, nhập lý do và nội dung đính chính -> bản ghi gốc giữ nguyên nội dung cũ, bản ghi mới hiển thị nhãn `Đính chính bản #<id>` kèm lý do.

4. **Kiểm tra RBAC (`NFR-01`) & Cách ly `PUB-04` (`BR-18`)**:
   - Đăng nhập `MGR`: xem danh sách lọc và nhật ký trao đổi trả `200`, các nút ghi bị ẩn trên UI và gửi `POST` trực tiếp trả `403`.
   - Đăng nhập `DSP`/`ADM`: mọi truy cập `/api/v1/sales/intake/assignees` hoặc `/communications` trả `403`.
   - Tra cứu lại yêu cầu qua cổng `PUB-04` (`POST /lookup` với mã yêu cầu + token hợp lệ): HTML trả về `200` nhưng không chứa tên nhân viên `SAL` phụ trách, nội dung trao đổi, việc cần tiếp theo hay bản đính chính.
