# API Contract: WHS-06 — Warehouse Lot Completion

**Feature Branch**: `032-warehouse-lot-completion`  
**Prefix**: `/api/v1/warehouse`  
**Auth**: Session cookie (HTTP-Only), role check server-side  
**Content-Type**: `application/json`

---

## Endpoints

### 1. `GET /api/v1/warehouse/lots/{lot_code}/completion-readiness`

**Mô tả**: Kiểm tra sẵn sàng đóng lô. Trả về checklist điều kiện và danh sách tồn đọng.

**Phân quyền**: Yêu cầu đăng nhập; chỉ `WHS`, `MGR`, `SAL`, `DSP` được phép đọc.

**Path Parameters**:

| Tên | Kiểu | Bắt buộc | Mô tả |
|---|---|---|---|
| `lot_code` | string | ✓ | Mã lô kho (vd: `LOT-20261129-ABCDEF`) |

**Response 200 — OK**:

```json
{
  "success": true,
  "data": {
    "lot_code": "LOT-20261129-ABCDEF",
    "lot_status": "IN_STORAGE",
    "order_code": "WHS-20261129-XYZ",
    "order_status": "IN_PROGRESS",
    "can_complete": false,
    "blocker_summary": "Còn 1 phiếu nhập nháp cần xử lý trước khi đóng lô.",
    "lines_with_stock": [],
    "open_draft_inbound_codes": ["GRN-20261129-001"],
    "open_draft_outbound_codes": [],
    "pending_adjustment_codes": [],
    "pending_surcharge_codes": []
  },
  "error": null,
  "meta": {}
}
```

**Response 200 — Đủ điều kiện đóng**:

```json
{
  "success": true,
  "data": {
    "lot_code": "LOT-20261129-ABCDEF",
    "lot_status": "IN_STORAGE",
    "order_code": "WHS-20261129-XYZ",
    "order_status": "IN_PROGRESS",
    "can_complete": true,
    "blocker_summary": null,
    "lines_with_stock": [],
    "open_draft_inbound_codes": [],
    "open_draft_outbound_codes": [],
    "pending_adjustment_codes": [],
    "pending_surcharge_codes": []
  },
  "error": null,
  "meta": {}
}
```

**Response 404 — Lot not found**:

```json
{
  "success": false,
  "data": null,
  "error": "Không tìm thấy lô kho 'LOT-XYZ'.",
  "meta": {}
}
```

**Response 403 — Permission denied**:

```json
{
  "success": false,
  "data": null,
  "error": "Bạn không có quyền xem thông tin kho (NFR-01).",
  "meta": {}
}
```

---

### 2. `POST /api/v1/warehouse/lots/{lot_code}/complete`

**Mô tả**: Thực hiện kết thúc dịch vụ kho. Atomic: lô → `COMPLETED` + đơn → `COMPLETED` + 2 audit logs.

**Phân quyền**: CHỈ `WHS`.

**Path Parameters**:

| Tên | Kiểu | Bắt buộc | Mô tả |
|---|---|---|---|
| `lot_code` | string | ✓ | Mã lô kho |

**Request Body**:

```json
{
  "version": 3,
  "no_more_inbound_confirmed": true,
  "completion_note": "Toàn bộ hàng đã xuất giao. Không còn đợt nhập.",
  "idempotency_key": "uuid-or-custom-key-max-80-chars"
}
```

| Field | Kiểu | Bắt buộc | Validation |
|---|---|---|---|
| `version` | int ≥ 1 | ✓ | CAS: phải khớp `lot.version` hiện tại |
| `no_more_inbound_confirmed` | bool | ✓ | Phải là `true`; `false` → 422 |
| `completion_note` | string | ✗ | Max 1000 ký tự, XSS-sanitized |
| `idempotency_key` | string | ✗ | Max 80 ký tự |

**Response 200 — Success** (trả về `WarehouseLotDetail` cập nhật):

```json
{
  "success": true,
  "data": {
    "id": 42,
    "lot_code": "LOT-20261129-ABCDEF",
    "status": "COMPLETED",
    "completed_at_display": "29/11/2026 15:30",
    "completed_by_username": "nv_kho_01",
    "completion_note": "Toàn bộ hàng đã xuất giao. Không còn đợt nhập.",
    "can_close_lot": false,
    "can_edit_lot": false,
    "can_add_line": false,
    "...": "..."
  },
  "error": null,
  "meta": {
    "idempotent_replay": false
  }
}
```

**Response 200 — Idempotent replay** (cùng `idempotency_key` đã dùng):

```json
{
  "success": true,
  "data": { "...": "..." },
  "error": null,
  "meta": {
    "idempotent_replay": true
  }
}
```

**Response 400 — Business rule violation** (FR-002: điều kiện chưa đủ):

```json
{
  "success": false,
  "data": null,
  "error": "Không thể kết thúc dịch vụ kho: còn 2 dòng hàng có tồn kho lớn hơn 0 cần xử lý trước.",
  "meta": {}
}
```

**Response 400 — Confirmation missing** (FR-003):

```json
{
  "success": false,
  "data": null,
  "error": "Bạn phải xác nhận không còn đợt nhận hàng tiếp theo để kết thúc dịch vụ kho.",
  "meta": {}
}
```

**Response 409 — Version conflict** (NFR-05, concurrent close):

```json
{
  "success": false,
  "data": null,
  "error": "Lô kho đã được cập nhật bởi phiên khác. Vui lòng tải lại trang và thử lại.",
  "meta": {}
}
```

**Response 403 — Permission denied**:

```json
{
  "success": false,
  "data": null,
  "error": "Chỉ nhân viên kho (WHS) mới được phép kết thúc dịch vụ kho (NFR-01).",
  "meta": {}
}
```

**Response 404 — Lot not found**:

```json
{
  "success": false,
  "data": null,
  "error": "Không tìm thấy lô kho 'LOT-XYZ'.",
  "meta": {}
}
```

**Response 422 — Validation error**:

```json
{
  "success": false,
  "data": null,
  "error": "Dữ liệu không hợp lệ: ...",
  "meta": {}
}
```

---

## SSR Routes

### 3. `GET /warehouse-lots/{lot_code}/close`

**Mô tả**: Hiển thị trang kiểm tra điều kiện đóng lô và form xác nhận.

**Phân quyền**: CHỈ `WHS`.

**Response**: HTML page — `src/templates/warehouse/lot_close.html`

**Template context**:

```python
{
    "request": request,
    "lot": WarehouseLotDetail,
    "readiness": WarehouseLotCompletionReadiness,
    "current_user": {"id": ..., "username": ..., "role": "WHS"},
    "form_data": None,     # None trên GET, dict khi render lại sau lỗi
    "error_message": None,
    "success_message": None,
}
```

**Redirect nếu không phải WHS**: → 403 page

---

### 4. `POST /warehouse-lots/{lot_code}/close`

**Mô tả**: Nhận form submit đóng lô, gọi `WarehouseService.complete_lot()`.

**Phân quyền**: CHỈ `WHS`.

**Form Fields**:

| Field | HTML Input | Validation |
|---|---|---|
| `version` | `hidden` | int |
| `no_more_inbound_confirmed` | `checkbox` | Phải được tích |
| `completion_note` | `textarea` | Optional, max 1000 ký tự |
| `idempotency_key` | `hidden` | UUID gen từ JS hoặc server |

**Success**: `RedirectResponse("/warehouse-lots/{lot_code}", status_code=303)` với flash `success_message`

**Error**: Re-render `lot_close.html` với `error_message` và giữ nguyên form values (HTTP 400)

---

## State Machine Summary

```
Lot:   IN_STORAGE ──(POST /complete)──► COMPLETED
Order: IN_PROGRESS ──(sync atomic)──► COMPLETED
```

## Security Notes

- Tất cả endpoints kiểm tra session authentication server-side.
- Chỉ `WHS` được POST `/complete` và xem trang `/close`.
- `PUB-04` endpoint (nếu có) không expose `completion_note`, `completed_by_username`, surcharge codes.
- `completion_note` bắt buộc qua `_clean_safe_text()` trước khi lưu (NFR-12).
