# Quickstart: WHS-06 — Kết thúc dịch vụ kho

**Feature Branch**: `032-warehouse-lot-completion`  
**Created**: 2026-11-29

Hướng dẫn chạy và kiểm chứng end-to-end feature WHS-06 sau khi implementation hoàn tất.

---

## Prerequisites

```powershell
# 1. Môi trường Python 3.11+
cd d:\PPA.MP08_GROUP3
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Cài dependencies
pip install -r requirements.txt

# 3. Chạy migrations (tạo DB với schema mới)
python -m alembic upgrade head
# HOẶC nếu dùng create_all:
python -c "from src.core.database import Base, engine; Base.metadata.create_all(engine)"

# 4. Seed dữ liệu test (nếu có seed script)
python scripts/seed_data.py   # optional
```

---

## Chạy Test Suite

```powershell
# Toàn bộ regression
python -m pytest

# Chỉ WHS-06 tests
python -m pytest tests/ -k "whs06 or lot_completion or close_lot" -v

# Unit tests riêng
python -m pytest tests/unit/test_warehouse_lot_service.py -v -k "complete"

# Contract tests riêng
python -m pytest tests/contract/test_warehouse_lot_api.py -v -k "complete"

# Integration workflow tests
python -m pytest tests/integration/test_warehouse_lot_workflow.py -v -k "complete"
```

---

## Kịch bản kiểm chứng thủ công (Happy Path)

### Kịch bản 1 — Đóng lô thành công (tồn = 0, không có tồn đọng)

**Chuẩn bị**:
1. Tạo đơn kho WAREHOUSE `CONFIRMED` → code `WHS-TEST-001`
2. Tạo lô kho (`POST /api/v1/warehouse/lots`) gắn `WHS-TEST-001` → lot_code `LOT-TEST-001`, status `WAITING_RECEIPT`
3. Tạo GRN draft → Confirm GRN: nhập 100 Kiện → lot → `IN_STORAGE`, line `current_stock_quantity = 100`
4. Tạo GIN draft → Confirm GIN: xuất 100 Kiện → line `current_stock_quantity = 0`

**Kiểm tra readiness**:
```bash
curl -b "session=..." http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-001/completion-readiness
# Expected: can_complete=true, tất cả list rỗng
```

**Đóng lô**:
```bash
curl -b "session=..." -X POST http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-001/complete \
  -H "Content-Type: application/json" \
  -d '{
    "version": 3,
    "no_more_inbound_confirmed": true,
    "completion_note": "Hàng đã xuất hết.",
    "idempotency_key": "test-key-001"
  }'
# Expected: 200, status="COMPLETED", completed_at_display set, idempotent_replay=false
```

**Kiểm chứng kết quả**:
```bash
curl -b "session=..." http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-001
# Expected: status=COMPLETED, completed_by_username set, completed_at_display set
```

**Kiểm chứng đơn kho**:
```bash
curl -b "session=..." http://localhost:8000/api/v1/orders/WHS-TEST-001
# Expected: status=COMPLETED
```

---

### Kịch bản 2 — Idempotent replay (gửi lặp cùng key)

```bash
# Gửi lại cùng request với idempotency_key="test-key-001"
curl -b "session=..." -X POST http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-001/complete \
  -H "Content-Type: application/json" \
  -d '{"version": 3, "no_more_inbound_confirmed": true, "idempotency_key": "test-key-001"}'
# Expected: 200, idempotent_replay=true, không ghi thêm audit log mới
```

---

### Kịch bản 3 — Chặn vì còn stock (Negative)

**Chuẩn bị**: Lô `IN_STORAGE` có line `current_stock_quantity = 50`

```bash
curl -b "session=..." -X POST http://localhost:8000/api/v1/warehouse/lots/LOT-STOCK-001/complete \
  -H "Content-Type: application/json" \
  -d '{"version": 2, "no_more_inbound_confirmed": true}'
# Expected: 400, error chứa "còn tồn kho lớn hơn 0"
```

---

### Kịch bản 4 — Chặn vì thiếu xác nhận

```bash
curl -b "session=..." -X POST http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-002/complete \
  -H "Content-Type: application/json" \
  -d '{"version": 2, "no_more_inbound_confirmed": false}'
# Expected: 422, error "Bạn phải xác nhận không còn đợt nhận hàng tiếp theo"
```

---

### Kịch bản 5 — Chặn vì còn GRN DRAFT

**Chuẩn bị**: Lô `IN_STORAGE` có GRN `DRAFT` chưa được confirm/huỷ

```bash
curl -b "session=..." \
  http://localhost:8000/api/v1/warehouse/lots/LOT-DRAFT-001/completion-readiness
# Expected: can_complete=false, open_draft_inbound_codes=["GRN-20261129-001"]
```

---

### Kịch bản 6 — Chặn vì còn PENDING adjustment (WHS-05 integration)

**Chuẩn bị**: Lô có adjustment `PENDING` chờ MGR duyệt

```bash
curl -b "session=..." \
  http://localhost:8000/api/v1/warehouse/lots/LOT-ADJ-001/completion-readiness
# Expected: can_complete=false, pending_adjustment_codes=["ADJ-20261129-001"]
```

---

### Kịch bản 7 — Bất biến sau COMPLETED

```bash
# Thử tạo GRN mới cho lô đã COMPLETED
curl -b "session=..." -X POST http://localhost:8000/api/v1/warehouse/inbound \
  -d '{"lot_code": "LOT-TEST-001", ...}'
# Expected: 400, "Lô kho đã kết thúc (COMPLETED) và khóa bất biến (WHS-06)"
```

---

### Kịch bản 8 — Phân quyền (MGR không được đóng)

```bash
# Login as MGR
curl -b "session=mgr_session..." -X POST \
  http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-002/complete \
  -d '{"version": 2, "no_more_inbound_confirmed": true}'
# Expected: 403, "Chỉ nhân viên kho (WHS) mới được phép kết thúc dịch vụ kho"
```

---

### Kịch bản 9 — Concurrent close (race condition)

Chạy 2 request đồng thời với cùng `version`:

```python
# test_concurrent.py
import threading, requests

def close_lot(session_cookie, result_list, idx):
    r = requests.post(
        "http://localhost:8000/api/v1/warehouse/lots/LOT-TEST-003/complete",
        json={"version": 2, "no_more_inbound_confirmed": True},
        cookies={"session": session_cookie}
    )
    result_list[idx] = r.status_code

results = [None, None]
t1 = threading.Thread(target=close_lot, args=(SESSION_1, results, 0))
t2 = threading.Thread(target=close_lot, args=(SESSION_2, results, 1))
t1.start(); t2.start()
t1.join(); t2.join()

# Expected: exactly one 200 and one 409
assert sorted(results) == [200, 409], f"Got: {results}"
print("Concurrent close test PASSED")
```

---

## Kiểm tra giao diện SSR

```
# Trình duyệt, login là WHS:
1. Mở http://localhost:8000/warehouse-lots/LOT-TEST-004
   → Thấy nút "Kết thúc dịch vụ kho" (chỉ khi IN_STORAGE)
2. Click nút → http://localhost:8000/warehouse-lots/LOT-TEST-004/close
   → Thấy bảng checklist điều kiện đóng
3. Nếu chưa đủ điều kiện → thấy danh sách việc tồn đọng, nút submit bị vô hiệu hoá
4. Nếu đủ điều kiện → Tích checkbox "Xác nhận không còn đợt nhận hàng tiếp theo"
5. Nhập ghi chú (tùy chọn) → Click "Kết thúc dịch vụ kho"
6. → Redirect về /warehouse-lots/LOT-TEST-004 với flash "Lô kho đã kết thúc thành công"
7. Trang detail hiển thị status=COMPLETED, thời điểm chốt, người chốt
```

---

## Kiểm tra bất biến audit log

```sql
-- Kiểm tra warehouse_lot_audits
SELECT action, previous_status, new_status, actor_username, change_summary
FROM warehouse_lot_audits
WHERE warehouse_lot_id = (SELECT id FROM warehouse_lots WHERE lot_code = 'LOT-TEST-001')
ORDER BY created_at DESC;
-- Expected: action='LOT_COMPLETED', previous_status='IN_STORAGE', new_status='COMPLETED'

-- Kiểm tra service_order_audits
SELECT action, previous_status, new_status, actor_username
FROM service_order_audits
WHERE service_order_id = (SELECT id FROM service_orders WHERE order_code = 'WHS-TEST-001')
ORDER BY created_at DESC;
-- Expected: action='WAREHOUSE_LOT_COMPLETED', previous_status='IN_PROGRESS', new_status='COMPLETED'
```

---

## Tham khảo

- Data model: [`data-model.md`](./data-model.md)
- API contracts: [`contracts/warehouse-completion-api.md`](./contracts/warehouse-completion-api.md)
- Implementation plan: [`plan.md`](./plan.md)
- Spec: [`spec.md`](./spec.md)
