# Research Notes: RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)

**Feature Branch**: `026-rental-record-completion` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/spec.md)

## 1. Kiến trúc tái sử dụng phân hệ thuê xe (`RNT-01`..`RNT-04`)

- **Decision**: Mở rộng trực tiếp luồng dọc `RentalRecord` -> `RentalRepository` -> `RentalReservationService` -> `src/api/v1/rentals.py` & `src/web/rentals.py` -> `src/templates/rentals/detail.html`, bổ sung entity chuyên biệt `RentalCompletionException` (`src/models/rental_completion_exception.py`) + bảng nhật ký kiểm toán bất biến `rental_completion_exception_audits` cho chứng từ bổ sung ngoại lệ sau khi chốt `COMPLETED`.
- **Rationale**:
  - `RentalRecord.status` đã định nghĩa sẵn enum `RentalStatus.COMPLETED = "COMPLETED"` và `RentalAuditAction.COMPLETED = "COMPLETED"` trong [rental_record.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_record.py) và [rental_audit.py](file:///d:/PPA.MP08_GROUP3/src/models/rental_audit.py).
  - Việc tách riêng bảng `rental_completion_exceptions` và `rental_completion_exception_audits` cho giai đoạn hậu kiểm (`post-COMPLETED`) giúp giữ bảng `rental_records` gọn nhẹ, hỗ trợ nhiều chứng từ ngoại lệ 1-N gắn một hồ sơ thuê hoàn tất, và **không xung đột** với `CHECK` constraint 7 giá trị hiện có trên `rental_audit_logs` ở các database SQLite đã khởi tạo trước đó (SQLite không hỗ trợ `ALTER TABLE ... DROP/ADD CONSTRAINT`).
- **Alternatives considered**:
  - Thêm cột ngoại lệ vào `rental_records` hoặc nhét chứng từ ngoại lệ vào `rental_handover_notes`: Bị loại vì không thể quản lý quy trình `PENDING -> APPROVED/REJECTED` bởi `MGR`, tệp bằng chứng `NFR-07`, hay tách biệt rõ khỏi ghi chú biên bản bất biến `RNT-03`/`RNT-04`.

## 2. Điều kiện chốt `RETURNED -> COMPLETED` & đồng bộ `SAL-08` / `ServiceOrder`

- **Decision**:
  1. Kiểm tra đủ 3 nhóm điều kiện tiên quyết trước khi chuyển `RETURNED -> COMPLETED`:
     - Trạng thái hiện tại `rental.status == 'RETURNED'`;
     - Đủ dữ liệu + `>= 1` tệp bằng chứng `HANDOVER` (`RNT-03`) và đủ dữ liệu + `>= 1` tệp bằng chứng `RETURN` (`RNT-04`) theo `TPL-RNT-001`;
     - Không còn phụ phí `PENDING` trên `ServiceOrder` gắn kèm thông qua tái sử dụng `SurchargeService(self.db).assert_no_pending_surcharges_for_order(...)` (`SAL-08` & `BR-16`).
  2. Khi hợp lệ, cập nhật nguyên tử dưới `_RESERVATION_LOCK` và khóa lạc quan `version`:
     - `RentalRecord.status = 'COMPLETED'`, lưu `completed_at`, `completed_by_user_id`, `completed_by_username`, `completion_note`, `completion_idempotency_key`, tăng `version + 1`;
     - Đồng bộ `ServiceOrder.status = 'COMPLETED'` và `ServiceOrder.operational_status = 'COMPLETED'` nhưng **giữ nguyên** toàn bộ `locked_amount_vnd`, `collected_amount_vnd`, `payment_due_date` (không ép `PAID`, phù hợp `PAY-01`/`PAY-02` và `docs/04_Vehicle_Rental.pdf`);
     - Ghi `RentalAuditLog(action='COMPLETED', previous_status='RETURNED', new_status='COMPLETED', ...)`.
- **Rationale**: Phù hợp tuyệt đối với [service_order_service.py](file:///d:/PPA.MP08_GROUP3/src/services/service_order_service.py) (vốn đã coi `rental.status == 'COMPLETED'` -> `live_status = 'COMPLETED'`) và tái sử dụng nguyên hàm chặn phụ phí chuẩn `SAL-08`.
- **Alternatives considered**: Tự đếm `ServiceOrderSurcharge` bằng query thô riêng trong router hoặc yêu cầu đơn phải `PAID`: Vi phạm `AGENTS.md` (logic phải ở Service và tái sử dụng helper chuẩn) và sai yêu cầu SRS (`Hoàn tất làm đơn COMPLETED nhưng giữ nguyên số dư thanh toán thực tế; không bắt buộc PAID`).

## 3. Đối soát phụ phí (`SAL-08`) & tài chính chỉ đọc (`PAY-01`/`PAY-02`) trên hồ sơ thuê

- **Decision**: Bổ sung trên `RentalDetail` danh sách `surcharges` (tất cả khoản phụ phí `SAL-08` kèm trạng thái, lý do, số tiền, người đề nghị, người/thời điểm/ghi chú phê duyệt hoặc từ chối, link tải bằng chứng theo quyền) và khối `payment_summary` chỉ đọc tính bằng công thức chuẩn của `ServiceOrderService._compute_financial_summary`: `total_receivable_vnd = locked_amount_vnd + sum(APPROVED)`, `remaining_amount_vnd = max(0, total_receivable_vnd - collected_amount_vnd)`, trong đó `REJECTED` không cộng vào phải thu. Giao diện `templates/rentals/detail.html` chỉ hiển thị read-only, không đặt nút thu tiền/tạo cọc.
- **Rationale**: Đáp ứng đầy đủ US2 (`SAL-08` quyết định xem được từ hồ sơ thuê; `APPROVED` tăng phải thu, `REJECTED` không tăng; thanh toán chỉ đọc) mà vẫn tôn trọng ranh giới `PAY-02` và hồ sơ thương mại riêng.
- **Alternatives considered**: Nhúng form thu tiền vào màn hình thuê xe: Trái quy định `docs/04_Vehicle_Rental.pdf` ("phụ phí và trạng thái thanh toán chỉ đọc").

## 4. Quy trình chứng từ bổ sung ngoại lệ sau `COMPLETED` & Phân quyền (`NFR-01`/`BR-17`)

- **Decision**:
  - Sau khi `rental.status == 'COMPLETED'`, mọi thao tác sửa/xóa dữ liệu bàn giao/nhận lại, thêm ghi chú `HANDOVER`/`RETURN`, hoặc mở lại trạng thái bị từ chối.
  - Bổ sung hai nghiệp vụ mới trên `RentalReservationService`:
    1. `create_completion_exception(...)`: chỉ `DSP` hoặc `SAL` được gọi trên hồ sơ `COMPLETED` (`NFR-01`). Validate phân loại sai sót, tiêu đề, mô tả & hướng xử lý đề xuất chống XSS (`NFR-12`), `reference_amount_vnd >= 0` (tùy chọn), và tệp bằng chứng tùy chọn đúng chuẩn `NFR-07` (`PDF`/`JPG`/`PNG <= 5 MB`). Hỗ trợ `idempotency_key` (`NFR-05`), tạo bản ghi `PENDING` mã `RCE-YYYYMMDD-XXXXXX` và ghi `rental_completion_exception_audits`.
    2. `review_completion_exception(...)`: chỉ `MGR` được phê duyệt (`APPROVED`) hoặc từ chối (`REJECTED`) chứng từ `PENDING`, bắt buộc có `review_notes` hợp lệ (`>= 5` ký tự, chống XSS), bảo vệ bởi khóa lạc quan `version` + `_RESERVATION_LOCK`. Không tự động mở lại `RentalRecord` hay sửa biên bản gốc.
- **Rationale**: Bảo toàn 100% tính bất biến kiểm toán `BR-17`, cưỡng chế tách biệt trách nhiệm (`DSP`/`SAL` đề xuất vs `MGR` phê duyệt), và hỗ trợ tải bằng chứng cho `DSP`/`SAL`/`MGR` qua `FileResponse`.
- **Alternatives considered**: Cho phép `MGR` trực tiếp sửa ODO/trạng thái trên `rental_records` khi có ngoại lệ: Vi phạm trực tiếp SRS RNT-05 ("Không mở lại hồ sơ hoàn tất hoặc sửa biên bản đã chốt").

## 5. Bảo mật tra cứu công khai `PUB-04` (`BR-18`)

- **Decision**: Mở rộng `ProgressLookupService._derive_order_events_and_status(...)` tại [progress_lookup_service.py](file:///d:/PPA.MP08_GROUP3/src/services/progress_lookup_service.py): khi `RentalRecord.status == 'COMPLETED'` và `completed_at` có giá trị, thêm mốc công khai an toàn `stage_code = "RENTAL_COMPLETED"`, `title = "Đã hoàn tất hồ sơ thuê xe"`, và cập nhật trạng thái tổng quát công khai sang `("COMPLETED", "Hoàn thành dịch vụ thuê xe", "success")`. Tuyệt đối không đưa số dư, phụ phí, chứng từ ngoại lệ, ODO hay ghi chú nội bộ vào `PUB-04`.
- **Rationale**: Khớp hoàn toàn cấu trúc `PUB-04` hiện tại vốn đã cô lập dữ liệu `HANDED_OVER` và `RETURNED` theo `BR-18`.
