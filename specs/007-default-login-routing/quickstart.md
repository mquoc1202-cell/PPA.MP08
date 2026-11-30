# Quickstart & Verification Guide: 007-default-login-routing

**Feature**: `007-default-login-routing`  
**Date**: 2026-11-26  
**Status**: Ready for Verification  

---

## 1. Yêu cầu Tiền đề (Prerequisites)

- Đảm bảo môi trường ảo Python đã được kích hoạt.
- Server phát triển đang chạy:
  ```powershell
  python -m uvicorn src.main:app --host 127.0.0.1 --port 8000
  ```

---

## 2. Kịch bản Kiểm chứng Tự động (Automated Test Execution)

Chạy bộ kiểm thử tự động với pytest:

```powershell
pytest tests/unit/test_auth.py tests/integration/test_rbac.py -v
```

**Kỳ vọng**: 100% test cases pass, bao gồm các ca kiểm tra mới:
- Kiểm tra `GET /` khi chưa đăng nhập trả về HTTP 303 chuyển hướng đến `/login`.
- Kiểm tra `GET /` khi đã đăng nhập trả về HTTP 303 chuyển hướng đến `/dashboard`.
- Kiểm tra `GET /dashboard` có response header `Cache-Control: no-cache, no-store`.

---

## 3. Kịch bản Kiểm chứng Thủ công trên Trình duyệt (Manual UI Verification)

### Kịch bản 1: Khách vãng lai truy cập đường dẫn gốc (Unauthenticated Root Access)
1. Mở cửa sổ ẩn danh mới (`Ctrl + Shift + N`).
2. Gõ địa chỉ: `http://127.0.0.1:8000/`.
3. **Kết quả kỳ vọng**: Trình duyệt lập tức chuyển hướng sang `http://127.0.0.1:8000/login`. Màn hình đăng nhập hiển thị đầy đủ form đăng nhập và các nút chọn tài khoản mẫu (DSP, SAL, MGR).

### Kịch bản 2: Đăng nhập và kiểm tra nhận diện danh tính (Authenticated Navigation)
1. Tại màn hình đăng nhập, bấm nút "DSP (Điều phối)".
2. Bấm "ĐĂNG NHẬP HỆ THỐNG".
3. **Kết quả kỳ vọng**: Hệ thống chuyển hướng vào `http://127.0.0.1:8000/dashboard`.
   - Trên thanh trạng thái hiển thị rõ: `DSP • DSP User`.
   - Nút **ĐĂNG XUẤT** hiển thị màu nổi bật trên thanh điều hướng.

### Kịch bản 3: Truy cập lại đường dẫn gốc khi đã đăng nhập
1. Giữ nguyên tab đang đăng nhập, nhập lại vào thanh địa chỉ: `http://127.0.0.1:8000/`.
2. Bấm Enter.
3. **Kết quả kỳ vọng**: URL tự động chuyển tiếp tới `http://127.0.0.1:8000/dashboard`, không sinh tham số thừa.

### Kịch bản 4: Đăng xuất và bảo vệ bộ nhớ đệm (Logout & Cache Busting)
1. Bấm nút **ĐĂNG XUẤT** ở góc phải thanh Navbar.
2. **Kết quả kỳ vọng**: Chuyển ngay về `http://127.0.0.1:8000/login?logged_out=true` kèm thông báo "Bạn đã đăng xuất an toàn khỏi hệ thống".
3. Bấm nút **Back** trên trình duyệt.
4. **Kết quả kỳ vọng**: Trình duyệt không hiển thị lại màn hình điều phối cũ mà buộc phải yêu cầu đăng nhập lại.
