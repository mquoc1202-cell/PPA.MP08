# Research & Technical Decisions: 007-default-login-routing

**Feature**: `007-default-login-routing`  
**Date**: 2026-11-26  
**Status**: Completed  

---

## 1. Tách biệt Route Gốc (`/`) và Tuyến đường Điều khiển (`/dashboard`)

### Vấn đề cần giải quyết
Hiện tại, trong [`src/web/dashboard.py`](file:///d:/PPA.MP08_GROUP3/src/web/dashboard.py), route gốc `/` và `/dashboard` đang dùng chung một hàm xử lý:
```python
@router.get("/dashboard", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def dashboard_view(..., current_user: UserSession = Depends(get_current_user)):
```
Hành vi này dẫn tới hai hệ quả:
1. Khi người dùng chưa đăng nhập: `get_current_user` ném ngoại lệ `AuthenticationRequiredError(next_url="/")`, dẫn đến redirect với tham số query dư thừa: `/login?next=/`.
2. Khi người dùng đã đăng nhập trước đó (do session cookie lưu trong trình duyệt 24 giờ): Truy cập `http://127.0.0.1:8000/` ngay lập tức nạp và render trang Bảng điều khiển điều phối (`dashboard/index.html`), khiến người dùng ngộ nhận hệ thống bỏ qua bước đăng nhập và tự động vào trang điều phối.

### Quyết định kỹ thuật
- Tách riêng hàm xử lý điểm truy cập gốc `root_entry_view` tại `@router.get("/")`:
  ```python
  @router.get("/", response_class=HTMLResponse)
  def root_entry_view(request: Request):
      current_user = get_current_user_optional(request)
      if not current_user:
          return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
      return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
  ```
- **Lý do chọn**: 
  - Đảm bảo tính minh bạch: URL trên thanh địa chỉ luôn phản ánh đúng ngữ cảnh (`/login` cho khách chưa đăng nhập, `/dashboard` cho người dùng đã có phiên).
  - Không sinh tham số thừa `?next=/` khi người dùng chỉ đơn thuần truy cập trang chủ.
  - Tách bạch ranh giới trách nhiệm theo Nguyên tắc I (Kiến trúc phân tầng và phân định trách nhiệm).

---

## 2. Trải nghiệm tại Màn hình Đăng nhập (`/login`) khi Đã Có Phiên

### Vấn đề cần giải quyết
Trước đây, khi người dùng đã có phiên hợp lệ truy cập `/login`, hệ thống âm thầm redirect về `/dashboard`. Nếu người dùng muốn đổi tài khoản (ví dụ chuyển từ `dsp_user` sang `sal_user`), việc gõ `/login` không thể mở được form đăng nhập mà liên tục bị đẩy về trang điều phối.

### Quyết định kỹ thuật
- Khi `current_user` tồn tại mà người dùng truy cập `/login`:
  - Hiển thị banner thông tin phiên trực quan trên trang đăng nhập:
    *"Bạn hiện đang đăng nhập với tài khoản **{username}** (Vai trò: **{role}**). Bạn có thể [Vào Bảng điều khiển] hoặc [Đăng xuất để đổi tài khoản]."*
  - Form đăng nhập vẫn hiển thị sẵn sàng, nếu người dùng nhập tài khoản khác và bấm đăng nhập, hệ thống sẽ tự động ghi đè phiên mới mà không bắt người dùng phải tìm nút đăng xuất trước.
- **Lý do chọn**: Tối ưu trải nghiệm người dùng theo Hiến pháp Nguyên tắc VI, tránh tạo cảm giác "mắc kẹt" trong phiên điều phối cũ.

---

## 3. Chính sách Ngăn ngừa Bộ nhớ đệm Trình duyệt (Cache-Control Headers)

### Vấn đề cần giải quyết
Khi người dùng bấm "Đăng xuất", cookie phiên đã bị xóa trên server. Tuy nhiên, nếu người dùng bấm nút "Back" trên trình duyệt, một số trình duyệt (Chrome/Edge) nạp lại HTML từ Back-Forward Cache (bfcache), làm lộ giao diện điều phối cũ trước khi người dùng thực hiện thao tác tiếp theo.

### Quyết định kỹ thuật
- Bổ sung response headers trên các route quản trị có xác thực (`/dashboard`, `/admin/*`, `/trips/*`):
  ```text
  Cache-Control: no-cache, no-store, must-revalidate, private
  Pragma: no-cache
  Expires: 0
  ```
- Thêm middleware hoặc dependency tự động gán header này cho mọi response SSR yêu cầu xác thực.
- **Lý do chọn**: Bảo vệ toàn diện theo tiêu chuẩn an ninh thông tin OWASP và Hiến pháp Điều V (Security & Simplicity).

---

## 4. Tương thích với Hiến pháp Thiết kế UI/UX (BMW Design DNA)

### Quyết định kỹ thuật
- Mọi thông báo trạng thái phiên tại `/login` và thanh Navbar tại `/dashboard` phải tuân thủ chuẩn 0px border-radius, typography phân tầng chuẩn BMW, sử dụng icon chuẩn Bootstrap Icons 1.11+, và màu sắc tokens từ `frontend/DESIGN.md`.
- Các nút chuyển tiếp đăng nhập / đăng xuất có viền siêu mảnh `#e2e8f0` và hiệu ứng micro-interaction đồng bộ.
