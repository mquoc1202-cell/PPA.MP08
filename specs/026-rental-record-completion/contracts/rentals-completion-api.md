# Interface Contracts: RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)

**Base Prefix**:
- REST JSON API: `/api/v1/rentals` (Swagger UI `/docs`)
- SSR Web Views: `/rentals` (Jinja2 + Bootstrap 5 + `src/static/css/theme.css`)

Tất cả API tuân thủ chuẩn `ApiResponse[T]` (`success`, `data`, `error`, `meta`).

---

## 1. JSON API Endpoints

### 1.1 `POST /api/v1/rentals/{rental_code}/complete`

- **Auth & RBAC**: `DSP` only (`401` nếu chưa đăng nhập; `403` cho `SAL`, `MGR`, `WHS`, `FIN`, `ADM`).
- **Request Body (`application/json`, `RentalCompleteRequest`)**:
  ```json
  {
    "completion_note": "Đã đối chiếu đủ biên bản giao/nhận và xử lý xong phụ phí.",
    "idempotency_key": "rnt-complete-20261128-01",
    "version": 4
  }
  ```
- **Validation & Preconditions**:
  - `404 NotFound`: `rental_code` không tồn tại.
  - `400 BusinessRuleViolationError`:
    - Nếu `idempotency_key` trùng `completion_idempotency_key` đã lưu khi `COMPLETED` -> trả **`200 OK`** với `meta: {"idempotent_replay": true}` (không nhân đôi audit log).
    - Nếu trạng thái khác `RETURNED` (vd `UNASSIGNED`, `RESERVED`, `HANDED_OVER`, `CANCELLED`, hoặc đã `COMPLETED` với request khác).
    - Nếu thiếu dữ liệu hoặc bằng chứng biên bản giao (`RNT-03`) hoặc biên bản nhận (`RNT-04`).
    - Nếu còn `>= 1` khoản phụ phí `PENDING` trên `ServiceOrder` (`SAL-08` / `BR-16`).
  - `409 ConflictError`: Phiên bản `version` không khớp do thao tác đồng thời.
- **Response `200 OK`**: `ApiResponse[RentalDetail]` với `status == "COMPLETED"`, `order_status == "COMPLETED"`, `payment_summary` giữ nguyên số tiền đã thu & trạng thái thanh toán, `meta.idempotent_replay`.

### 1.2 `GET /api/v1/rentals/{rental_code}` (Extended Projection)

- **Auth & RBAC**: `DSP`, `SAL`, `MGR` (`401`/`403` cho vai trò khác).
- **Additions**: Bao gồm `completed_at_display`, `completed_by_username`, `completion_note`, `can_complete`, `complete_block_reason`, `can_create_completion_exception`, `surcharges` (đầy đủ `APPROVED`/`REJECTED`/`PENDING` từ `SAL-08`), `payment_summary` (read-only), và `completion_exceptions`.

### 1.3 `POST /api/v1/rentals/{rental_code}/completion-exceptions`

- **Auth & RBAC**: `DSP` hoặc `SAL` (`401` anon; `403` cho `MGR`, `WHS`, `FIN`, `ADM` để bảo đảm tách biệt trách nhiệm lập vs duyệt).
- **Content-Type**: `multipart/form-data`
  - Form fields: `category` (required), `title` (required), `description` (required), `proposed_resolution` (required), `reference_amount_vnd` (optional int `>= 0`), `idempotency_key` (optional str).
  - File field: `evidence_file` (optional `UploadFile`, phải đạt `NFR-07`: `PDF`/`JPG`/`PNG <= 5 MB`).
- **Preconditions**: Hồ sơ thuê PHẢI đang ở trạng thái `COMPLETED` (`400` nếu khác `COMPLETED`).
- **Response `201 Created`**: `ApiResponse[RentalCompletionExceptionItem]` (hoặc `200 OK` nếu `idempotent_replay`), `status == "PENDING"`, trạng thái `RentalRecord` giữ nguyên `COMPLETED`.

### 1.4 `POST /api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/decision`

- **Auth & RBAC**: `MGR` only (`401` anon; `403` cho `DSP`, `SAL`, `WHS`, `FIN`, `ADM`).
- **Request Body (`application/json`, `RentalCompletionExceptionReviewRequest`)**:
  ```json
  {
    "decision": "APPROVED",
    "review_notes": "Chấp thuận lập chứng từ đính chính nội bộ và chuyển bộ phận kế toán đối soát.",
    "version": 1
  }
  ```
- **Preconditions**:
  - Chứng từ ngoại lệ thuộc đúng `rental_code`, đang `PENDING` (`400` nếu đã `APPROVED`/`REJECTED`).
  - `409 ConflictError` nếu `version` không khớp.
- **Response `200 OK`**: `ApiResponse[RentalCompletionExceptionItem]` với `status == decision` (`APPROVED`/`REJECTED`), `reviewed_by_username`, `reviewed_at_display`, `review_notes`, `can_review == false`.

### 1.5 `GET /api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/evidence`

- **Auth & RBAC**: `DSP`, `SAL`, `MGR` (`401`/`403` cho vai trò khác).
- **Response `200 OK`**: `FileResponse` tải tệp bằng chứng của chứng từ bổ sung (404 nếu chứng từ không có tệp đính kèm).

---

## 2. SSR Web Routes (`src/web/rentals.py` & Jinja2)

- **`GET /rentals/{rental_code}`**:
  - Hiển thị section `#rnt05-completion-section` gồm:
    1. Bảng đối soát **Phụ phí (`SAL-08`)** đầy đủ lý do, số tiền, trạng thái (`APPROVED` làm tăng phải thu / `REJECTED` không tăng / `PENDING` chặn hoàn tất), thông tin quyết định và link tải bằng chứng;
    2. Khối **Thông tin thanh toán chỉ đọc (`PAY-01`/`PAY-02`)**: giá báo giá chốt, tổng phụ phí `APPROVED`, tổng phải thu, đã thu thực tế, còn phải thu, hạn thanh toán, trạng thái thanh toán (`UNPAID` / `PARTIALLY_PAID` / `PAID`), **tuyệt đối không có nút thu tiền / đặt cọc**;
    3. Khối **Chốt hoàn tất hồ sơ (`RETURNED -> COMPLETED`)** chỉ hiển thị nút chốt cho `DSP` khi ở `RETURNED` (kèm cảnh báo khóa nếu thiếu biên bản hoặc còn `PENDING` phụ phí) -> sau khi chốt hiện banner **Hồ sơ đã hoàn tất & khóa bất biến (`COMPLETED`)** cho mọi vai trò (`DSP`, `SAL`, `MGR` read-only);
    4. Khối **Chứng từ bổ sung xử lý ngoại lệ sau hoàn tất** (`#rnt05-completion-exceptions`): danh sách chứng từ ngoại lệ + nút tải bằng chứng, form lập chứng từ bổ sung chỉ hiển thị cho `DSP`/`SAL` khi `COMPLETED`, và nút `Phê duyệt` / `Từ chối` chỉ hiển thị cho `MGR` đối với chứng từ `PENDING`.
  - Hỗ trợ query banners: `?completed=1`, `?replay=1`, `?exception_created=1`, `?exception_decided=1`.
- **`POST /rentals/{rental_code}/complete`**: Form submission (`DSP` only -> `303 Redirect` `/rentals/{rental_code}?completed=1`, hoặc render `400`/`409` giữ nguyên giá trị nhập).
- **`POST /rentals/{rental_code}/completion-exceptions`**: Multipart form (`DSP`/`SAL` -> `303 Redirect` `?exception_created=1`, hoặc `400` giữ nguyên input).
- **`POST /rentals/{rental_code}/completion-exceptions/{exception_code}/decision`**: Form (`MGR` only -> `303 Redirect` `?exception_decided=1`, hoặc `400`/`409` giữ nguyên input).

---

## 3. Public Lookup Projection (`PUB-04` / `BR-18`)

- `GET /api/v1/public/lookup` & `POST /lookup` khi đơn thuê có `RentalRecord.status == "COMPLETED"`:
  - `status`: `"COMPLETED"`, `status_label`: `"Hoàn thành dịch vụ thuê xe"`, `status_badge`: `"success"`.
  - `milestones`: Bổ sung `PublicMilestoneItem(stage_code="RENTAL_COMPLETED", title="Đã hoàn tất hồ sơ thuê xe", occurred_at_display=..., detail="Hồ sơ thuê xe và dịch vụ đã được hoàn tất.")`.
  - **Cam kết `BR-18`**: Không trả về ODO, tình trạng xe, chi tiết phụ phí, chứng từ bổ sung ngoại lệ, hay số dư thanh toán.
