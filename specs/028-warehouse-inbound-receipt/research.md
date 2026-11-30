# Phase 0 Research: WHS-02 — Lập và xác nhận phiếu nhập kho

**Feature**: `028-warehouse-inbound-receipt` | **Date**: 2026-11-29  
**Prerequisites**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/spec.md), [constitution.md](file:///d:/PPA.MP08_GROUP3/.specify/memory/constitution.md)

## Research Summary & Technical Decisions

### 1. Kiến trúc dữ liệu cho Phiếu nhập kho & Tồn kho nhiều đợt (`POL-WHS-002`, `E2E-03`)
- **Decision**: Tạo hai thực thể tách biệt `WarehouseInboundReceipt` (`warehouse_inbound_receipts`) và `WarehouseInboundReceiptLine` (`warehouse_inbound_receipt_lines`), đồng thời mở rộng `WarehouseLot` với `first_inbound_at` và `WarehouseLotLine` với `total_received_quantity`.
- **Rationale**:
  - Một lô hàng (`WarehouseLot`) hỗ trợ nhận nhiều đợt (`E2E-03`) và nhiều phiếu nháp (`DRAFT`) hoặc đã chốt (`POSTED` / `CANCELLED`), nên không thể nhét phẳng vào cột trên `warehouse_lots`.
  - Tách riêng `planned_quantity`, `total_received_quantity` (lũy kế nhập) và `current_stock_quantity` (tồn kho hiện tại) giúp `WHS-02` đối chiếu chênh lệch dự kiến vs thực nhận (`BR-12`) mà không xung đột khi các module tiếp theo (`WHS-03`/`WHS-04` xuất kho, `WHS-05` điều chỉnh giảm tồn) trừ/cộng `current_stock_quantity`.
  - Theo `WHS-06` (liên đới từ SRS), việc giữ danh sách phiếu nhập có trạng thái `DRAFT` tường minh cho phép kiểm tra dễ dàng xem lô còn chứng từ nháp chưa chốt trước khi đóng lô.
- **Alternatives considered**: Cập nhật trực tiếp `current_stock_quantity` ngay khi nhập form không có bảng chứng từ `DRAFT/POSTED` — bị loại vì không thể sửa/hủy nháp, không chống được xác nhận lặp, không bất biến chứng từ sau `POSTED` (`POL-WHS-002`), và không phục vụ được `WHS-05`.

### 2. Quy ước mã định danh phiếu nhập & Dấu vết mẫu `TPL-WHS-001`
- **Decision**: Sử dụng định dạng mã `GRN-YYYYMMDD-XXXXXX` (Goods Receipt Note, unique index, tạo theo múi giờ `Asia/Ho_Chi_Minh`) tương đồng với `LOT-YYYYMMDD-XXXXXX` của `WHS-01`. Các trường bắt buộc theo `TPL-WHS-001` gồm `received_at`, `handover_person`, `cargo_condition`, tối thiểu 1 dòng hàng (`received_quantity >= 1`), cùng trường có điều kiện `has_discrepancy` / `discrepancy_reason` / `notes` / tệp chứng từ.
- **Rationale**: Thống nhất với cơ chế sinh mã ngắn có `exists_*` check và `UNIQUE` index tại `WarehouseService._generate_lot_code`, tránh va chạm trong đồng thời và dễ tra soát trên nhật ký `BR-17`.
- **Alternatives considered**: Sequence số nguyên tự tăng thuần túy — khó đồng nhất thẩm mỹ và dễ đoán dò thứ tự chứng từ.

### 3. Cơ chế Nguyên tử, Lũy đẳng & Chống Xung đột Đồng thời (`NFR-05`)
- **Decision**: Dùng chung mutex tiến trình `_WAREHOUSE_LOCK` (import hoặc chia sẻ từ `warehouse_service.py`) kết hợp:
  1. **Optimistic Version Lock + Conditional State Guard** khi xác nhận: `UPDATE warehouse_inbound_receipts SET status='POSTED', ... WHERE id = :id AND status = 'DRAFT' AND version = :version`.
  2. Nếu giao dịch đọc thấy phiếu đã ở trạng thái `POSTED` (do double-submit hoặc cùng `confirm_idempotency_key`), hệ thống trả kết quả thành công dạng **Idempotent Replay** (`idempotent_replay=True` ở API, flash cảnh báo an toàn ở SSR) và **tuyệt đối không cộng tồn lần thứ hai**.
  3. Cập nhật tồn kho, `total_received_quantity`, cờ `WarehouseLotLine.has_transactions = True`, và đồng bộ lần nhập đầu (`WarehouseLot`: `WAITING_RECEIPT -> IN_STORAGE`, `first_inbound_at`; `ServiceOrder`: `CONFIRMED -> IN_PROGRESS`) nằm trọn trong **một DB transaction duy nhất** (`db.commit()` ở cuối, `db.rollback()` ngay khi có lỗi).
- **Rationale**: Bảo đảm `NFR-05` (100% không tăng tồn hai lần, không cập nhật một phần khi 1 dòng/tệp bằng chứng lỗi, không mất cập nhật khi 2 phiếu hợp lệ xác nhận song song trên cùng 1 dòng hàng). Đồng thời chia sẻ `_WAREHOUSE_LOCK` với `WHS-01` để chặn race condition giữa thao tác sửa mã/đơn vị dòng hàng (`WHS-01`) và thao tác xác nhận phiếu nhập đầu tiên (`WHS-02`).
- **Alternatives considered**: Chỉ dùng `SELECT ... FOR UPDATE` — SQLite không hỗ trợ row-level lock thực sự giữa các connection/thread trong test `ThreadPoolExecutor`, nên kết hợp mutex + conditional `UPDATE` + `db.rollback()` bảo đảm tin cậy 100% trên cả SQLite và SQL Server/PostgreSQL.

### 4. Kiểm soát Chênh lệch & Xác thực Tệp Bằng chứng (`BR-12`, `NFR-07`)
- **Decision**:
  - **Quy tắc chênh lệch (`BR-12`)**:
    - Cho phép lập và xác nhận nhiều đợt (`receipt_1` nhận thiếu một phần, `receipt_2` nhận bổ sung).
    - Bắt buộc nhập `discrepancy_reason` (tối thiểu 3 ký tự thực sau `trim`) khi:
      (a) Tổng lũy kế sau phiếu (`line.total_received_quantity + receipt_line.received_quantity`) vượt quá `line.planned_quantity` trên bất kỳ dòng nào, HOẶC
      (b) Người dùng đánh dấu cờ `has_discrepancy = True` (nhận thiếu/hỏng/sai khác cần giải trình).
    - Luôn giữ nguyên `planned_quantity` trên `WarehouseLotLine` và giữ nguyên hoàn toàn `ServiceOrder.locked_amount_vnd` / `ServiceQuote` / phạm vi đơn (`BR-12`).
  - **Tệp bằng chứng (`NFR-07`)**:
    - Tái sử dụng đúng chuẩn xác thực chữ ký byte thực tế (magic bytes) và giới hạn `MAX_EVIDENCE_BYTES = 5 * 1024 * 1024` (5 MB) đã áp dụng thành công tại `src/services/quote_service.py`: chỉ nhận `.pdf` (`%PDF-`), `.jpg`/`.jpeg` (`\xff\xd8\xff`), `.png` (`\x89PNG\r\n\x1a\n`), cấm tệp 0 byte.
    - Lưu tệp ngoài thư mục `/static/` tại `settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR` (mặc định `storage/warehouse_evidence`) và chỉ cho tải qua endpoint có kiểm tra session + RBAC (`WHS`/`SAL`/`MGR`/`DSP`). Nếu lưu DB hoặc xác nhận lỗi -> xóa tệp vừa ghi trên đĩa (nếu có) để không sinh tệp rác.
- **Alternatives considered**: Lưu vào `src/static/uploads/` — bị loại vì bất kỳ ai cũng có thể truy cập URL tĩnh mà không qua phân quyền `NFR-01` / `BR-18`.

### 5. Giới hạn thời gian nhận hàng & Chuẩn hóa đầu vào (`NFR-12`)
- **Decision**:
  - Thời điểm nhận (`received_at`) chuyển về UTC naive (theo `Asia/Ho_Chi_Minh` nếu người dùng nhập từ `<input type="datetime-local">`), bắt buộc hợp lệ và không được ở tương lai vượt quá `+15 phút` so với hiện tại (sai số đồng hồ).
  - Mọi chuỗi văn bản (`handover_person`, `cargo_condition`, `discrepancy_reason`, `notes`, `line_condition`, `line_notes`, `cancel_reason`) qua hàm `ServiceRequestService.sanitize_plain_text()` (trim + loại bỏ tag/chặn XSS theo `NFR-12`).
- **Rationale**: Nhất quán với pattern của `SAL-01`..`SAL-09` và `WHS-01`.

### 6. Di trú SQLite tương thích ngược cho `warehouse_lot_audits` & `PUB-04` (`BR-17`, `BR-18`)
- **Decision**:
  - `src/models/warehouse_lot_audit.py` có `CheckConstraint` cho cột `action`. Khi thêm 4 action mới cho `WHS-02` (`RECEIPT_DRAFT_CREATED`, `RECEIPT_DRAFT_UPDATED`, `RECEIPT_CANCELLED`, `RECEIPT_POSTED`), `src/main.py` sẽ kiểm tra `sqlite_master` của `warehouse_lot_audits`: nếu schema cũ chưa chứa `'RECEIPT_POSTED'`, thực hiện nâng cấp an toàn bảng (rename -> recreate với constraint mới -> copy nguyên toàn bộ dòng cũ -> drop bảng tạm) trong `lifespan`, bên cạnh `ALTER TABLE` cho `warehouse_lots.first_inbound_at` và `warehouse_lot_lines.total_received_quantity`.
  - Kiểm tra `src/services/progress_lookup_service.py` để xác nhận khi `WarehouseLot -> IN_STORAGE` và `ServiceOrder -> IN_PROGRESS`, API/HTML công khai `PUB-04` chỉ hiển thị trạng thái tổng quát, tuyệt đối không trả về danh sách `inbound_receipts`, `receipt_code`, `handover_person`, `discrepancy_reason` hay `evidence_*` (`BR-18`).
- **Rationale**: Tránh lỗi `IntegrityError: CHECK constraint failed` trên cơ sở dữ liệu `freight_dev.db` đã có sẵn từ `WHS-01`.
