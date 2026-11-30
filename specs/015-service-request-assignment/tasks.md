---

description: "Task list for SAL-03 Service Request Assignment & Immutable Communication Logs"
---

# Tasks: Phân Công Phụ Trách và Nhật Ký Trao Đổi Yêu Cầu Dịch Vụ (SAL-03)

**Input**: Design documents from `/specs/015-service-request-assignment/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/data-model.md), [sales-assignment-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/contracts/sales-assignment-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án (TDD / Verification) — bao gồm unit tests, contract API tests và integration SSR + `BR-18` tests.

**Organization**: Các tác vụ được tổ chức theo từng User Story (`US1`–`US4`) theo thứ tự ưu tiên để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác tệp, không phụ thuộc tác vụ đang dở dang)
- **[Story]**: User Story tương ứng (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Mọi tác vụ đều nêu rõ đường dẫn tệp chính xác và trích dẫn tường minh `data-model.md` cho các trường có ràng buộc.

## Phase 1: Setup (Kiểm Tra Hạ Tầng Sẵn Có)

**Purpose**: Xác minh baseline hiện có của `SAL-02` và `PUB-04` trước khi bổ sung schema và dịch vụ `SAL-03`.

- [X] T001 Chạy baseline test SAL-02 hiện có (`pytest tests/unit/test_sales_intake_service.py tests/contract/test_sales_intake_api.py tests/integration/test_sales_intake_workflow.py -q`) để xác nhận nền tảng `014-service-request-intake` hoạt động ổn định trong `tests/`.

---

## Phase 2: Foundational (Mô Hình Dữ Liệu, Schema & Kho Truy Vấn Lõi)

**Purpose**: Hạ tầng dữ liệu bắt buộc phải hoàn thành trước khi triển khai các User Story của `SAL-03`.

**⚠️ CRITICAL**: Không bắt đầu phần Service/Endpoint/UI của các User Story trước khi Phase 2 hoàn tất.

- [X] T002 [P] Tạo model `ServiceRequestAssignmentLog` trong `src/models/service_request_assignment.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/data-model.md) cho `ServiceRequestAssignmentLog.service_request_id`, `.action`, `.previous_assignee_user_id`, `.previous_assignee_username`, `.new_assignee_user_id`, `.new_assignee_username`, `.reason`, `.actor_user_id`, `.actor_username`, `.created_at`.
- [X] T003 [P] Tạo model `ServiceRequestCommunicationLog` trong `src/models/service_request_communication.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/data-model.md) cho `ServiceRequestCommunicationLog.service_request_id`, `.entry_type`, `.parent_log_id`, `.contact_channel`, `.content`, `.actual_contact_at`, `.next_action`, `.next_follow_up_at`, `.amendment_reason`, `.actor_user_id`, `.actor_username`, `.created_at`.
- [X] T004 Cập nhật quan hệ `ServiceRequest.assignment_logs` và `ServiceRequest.communication_logs` theo `data-model.md` trong `src/models/service_request.py`, đồng thời export hai model mới tại `src/models/__init__.py`.
- [X] T005 [P] Tạo Pydantic DTOs (`AssignRequestPayload`, `CommunicationLogCreate`, `CommunicationAmendmentCreate`, `SalesAssigneeOption`, `CommunicationLogItem`, `AssignmentLogItem`) theo `data-model.md` (`AssignRequestPayload.assignee_user_id`, `.version`, `.reason`; `CommunicationLogCreate.contact_channel`, `.content`, `.actual_contact_at`, `.next_action`, `.next_follow_up_at`; `CommunicationAmendmentCreate.contact_channel`, `.content`, `.amendment_reason`, `.actual_contact_at`, `.next_action`, `.next_follow_up_at`) trong `src/schemas/sales_assignment.py`, và mở rộng `SalesRequestDetail.assigned_user_id`, `.assigned_full_name`, `.communication_logs`, `.assignment_logs` trong `src/schemas/sales_request.py`.
- [X] T006 [P] Bổ sung truy vấn `list_active_by_role` và `get_active_by_id_and_role` (`User.is_active == True` và `User.role == 'SAL'`) trong `src/repositories/user_repo.py`.
- [X] T007 [P] Tạo repository append-only `ServiceRequestAssignmentRepository` (`add_assignment_log`, `add_communication_log`, `get_communication_log_by_id`) trong `src/repositories/service_request_assignment_repo.py`, và mở rộng eager loading `assignment_logs` + `communication_logs` tại `get_detail_by_code` trong `src/repositories/service_request_repo.py`.

**Checkpoint**: Foundation ready — có thể bắt đầu triển khai nghiệp vụ theo từng User Story.

---

## Phase 3: User Story 1 - Phân công & điều chuyển người phụ trách + Lọc danh sách (Priority: P1) 🎯 MVP

**Goal**: Cho phép nhân viên `SAL` gán hoặc điều chuyển người phụ trách `ACTIVE` mang vai trò `SAL` (có lý do điều chuyển, khóa lạc quan `version`, nhật ký `BR-17`) và cho phép `SAL`/`MGR` lọc nhóm chưa có người phụ trách / theo nhân sự `SAL`.

**Independent Test**: Tạo yêu cầu chưa phân công (`WEBSITE`), lọc "Chưa có người phụ trách" thấy yêu cầu, gán cho `SAL` `ACTIVE` -> thành công + ghi `ASSIGNED`, thử gán cho `DSP`/`INACTIVE` -> lỗi `400`, điều chuyển sang `SAL` thứ 2 không lý do -> `400` / có lý do -> `200` + `REASSIGNED`, gửi `version` cũ -> `409 Conflict`.

### Implementation for User Story 1

- [X] T008 [US1] Tạo `SalesAssignmentService` với các phương thức `list_active_sal_assignees` và `assign_request` (kiểm tra `ServiceRequest.status` chưa kết thúc, xác thực nhân sự đích `ACTIVE` + vai trò `SAL`, bắt buộc lý do nếu điều chuyển, khóa phiên bản `update_with_version_lock`, ghi `ServiceRequestAssignmentLog` và audit `BR-17`) trong `src/services/sales_assignment_service.py`.
- [X] T009 [US1] Cập nhật `ServiceRequestIntakeService._to_detail` để map `SalesRequestDetail.assigned_user_id`, `.assigned_full_name`, `.assignment_logs`, `.communication_logs` trong `src/services/sales_intake_service.py`.
- [X] T010 [P] [US1] Bổ sung endpoint `GET /api/v1/sales/intake/assignees` (`SAL` + `MGR`) và `POST /api/v1/sales/intake/requests/{request_code}/assignee` (`SAL` only) theo `sales-assignment-contract.yaml` trong `src/api/v1/sales_intake.py`.
- [X] T011 [P] [US1] Cập nhật `sales_requests_inbox_view` (hỗ trợ filter `assigned_user_id`, truyền `active_sal_assignees`) và bổ sung `POST /sales/requests/{request_code}/assign` trong `src/web/sales_requests_intake.py`.
- [X] T012 [P] [US1] Cập nhật bộ lọc "Chưa có người phụ trách" (`unassigned`) và dropdown lọc theo nhân sự `SAL` trong `src/templates/sales/requests/inbox.html`.

**Checkpoint**: User Story 1 hoạt động và kiểm thử độc lập được như một bản MVP hoàn chỉnh cho phân công phụ trách.

---

## Phase 4: User Story 2 - Ghi nhận nhật ký trao đổi đa kênh kèm thời gian thực tế & việc cần tiếp theo (Priority: P1)

**Goal**: Cho phép `SAL` ghi nhận trao đổi (`PHONE`/`EMAIL`/`MEETING`/`OTHER`), nội dung, thời gian liên hệ thực tế (chặn tương lai theo `Asia/Ho_Chi_Minh`, cho phép ghi nhận muộn tách biệt `actual_contact_at` vs `created_at` theo SRS Mục 5) và việc cần tiếp theo.

**Independent Test**: Ghi nhận trao đổi với thời gian thực tế 2 giờ trước -> thành công, hiển thị cả thời gian thực tế và thời gian hệ thống; nhập thời gian thực tế ở tương lai -> trả `400`; danh sách trao đổi sắp theo trình tự thời gian.

### Implementation for User Story 2

- [X] T013 [US2] Mở rộng `SalesAssignmentService` với hàm chuẩn hóa/kiểm tra `actual_contact_at` (không ở tương lai `Asia/Ho_Chi_Minh`, cho phép ghi nhận muộn), parse `next_follow_up_at` tùy chọn, làm sạch chuỗi `NFR-12`, và phương thức `add_communication_log` (chỉ thêm mới `COMMUNICATION` cho yêu cầu mở) trong `src/services/sales_assignment_service.py`.
- [X] T014 [P] [US2] Bổ sung endpoint `GET /api/v1/sales/intake/requests/{request_code}/communications` (`SAL` + `MGR`) và `POST /api/v1/sales/intake/requests/{request_code}/communications` (`SAL` only) theo `sales-assignment-contract.yaml` trong `src/api/v1/sales_intake.py`.
- [X] T015 [P] [US2] Bổ sung route `POST /sales/requests/{request_code}/communications` (giữ input khi lỗi `400`, flash thành công HTTP `303`) trong `src/web/sales_requests_intake.py`.

**Checkpoint**: User Story 2 vận hành trơn tru với kiểm soát thời gian thực tế và lưu tách biệt hai mốc thời gian.

---

## Phase 5: User Story 3 - Bất biến nhật ký trao đổi & Bổ sung bản đính chính (Priority: P2)

**Goal**: Ngăn tuyệt đối mọi hành vi sửa/xóa bản ghi trao đổi đã lưu (`BR-16`, `BR-17`, `TPL-SAL-002`), đồng thời cho phép `SAL` lập bản đính chính liên kết tới bản ghi gốc và hiển thị trực quan trên trang chi tiết.

**Independent Test**: Kiểm tra không tồn tại endpoint/UI sửa hay xóa bản ghi trao đổi; tạo bản đính chính gắn `parent_log_id` hợp lệ với `amendment_reason` -> bản ghi gốc nguyên vẹn 100%, bản đính chính hiển thị rõ tham chiếu bản gốc `#id`; trỏ `parent_log_id` sang yêu cầu khác -> `400`/`404`.

### Implementation for User Story 3

- [X] T016 [US3] Bổ sung phương thức `add_communication_amendment` (kiểm tra `parent_log_id` thuộc cùng `ServiceRequest`, yêu cầu đang mở, bắt buộc `ServiceRequestCommunicationLog.amendment_reason`, giữ nguyên bản gốc và append `entry_type='AMENDMENT'`) trong `src/services/sales_assignment_service.py`.
- [X] T017 [P] [US3] Bổ sung endpoint `POST /api/v1/sales/intake/requests/{request_code}/communications/{log_id}/amendments` (`SAL` only) theo `sales-assignment-contract.yaml` trong `src/api/v1/sales_intake.py`.
- [X] T018 [P] [US3] Bổ sung route `POST /sales/requests/{request_code}/communications/{log_id}/amend` trong `src/web/sales_requests_intake.py`.
- [X] T019 [US3] Cập nhật giao diện chi tiết `src/templates/sales/requests/detail.html` (card **Phân Công Người Phụ Trách**, bảng lịch sử phân công `ASSIGNED`/`REASSIGNED` theo `BR-17`, card **Nhật Ký Trao Đổi & Đính Chính** hiển thị thời gian thực tế/ghi nhận, việc cần tiếp theo, dấu hiệu bản đính chính và modal lập bản đính chính chỉ hiện cho `SAL`).

**Checkpoint**: Cả US1, US2, US3 hoàn chỉnh trên giao diện SSR và API.

---

## Phase 6: User Story 4 - Kiểm thử Tự Động toàn diện (RBAC `NFR-01` & Cách ly `BR-18` `PUB-04`)

**Purpose**: Bảo chứng toàn bộ quy tắc nghiệp vụ `SAL-03`, khóa đồng thời `409`, kiểm tra thời gian tương lai, bất biến đính chính, phân quyền `NFR-01` (`SAL` vs `MGR` read-only vs `DSP`/`ADM` blocked) và cách ly hoàn toàn khỏi `PUB-04` (`BR-18`).

- [X] T020 [P] [US4] Viết unit test bao phủ phân công `SAL` `ACTIVE`, từ chối `INACTIVE`/`DSP`, lý do điều chuyển, khóa lạc quan `409`, `actual_contact_at` quá khứ vs tương lai, và bất biến đính chính trong `tests/unit/test_sales_assignment_service.py`.
- [X] T021 [P] [US4] Viết contract API & RBAC test cho `/api/v1/sales/intake/assignees`, `/{code}/assignee`, `/{code}/communications`, `/{code}/communications/{id}/amendments` (`401`, `DSP`/`ADM` `403`, `MGR` `200` GET vs `403` POST, không có `PUT`/`PATCH`/`DELETE` cho communication log) trong `tests/contract/test_sales_assignment_api.py`.
- [X] T022 [P] [US4] Viết integration test SSR end-to-end cho lọc `unassigned`/`assigned_user_id`, gán/điều chuyển, ghi nhận trao đổi muộn/chặn tương lai, đính chính giữ nguyên bản gốc, UI chỉ đọc `MGR` và cách ly `PUB-04` `BR-18` trong `tests/integration/test_sales_assignment_workflow.py`.

---

## Phase 7: Polish & Verification Cross-Cutting Concerns

**Purpose**: Kiểm chứng hồi quy toàn hệ thống, chất lượng mã nguồn và đồng bộ đồ thị kiến thức.

- [X] T023 Chạy đầy đủ test suite `SAL-03` và toàn bộ `pytest tests/ -q`, xác minh không có câu lệnh `print()` trong `src/` và chạy smoke check `/openapi.json` + SSR auth redirect.
- [X] T024 Kiểm tra đối chiếu [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/quickstart.md) và đánh dấu `[X]` hoàn tất trong `specs/015-service-request-assignment/tasks.md`.
- [X] T025 Chạy `graphify update .` để cập nhật đồ thị mã nguồn trong `graphify-out/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** *(BLOCKS all User Stories)* → **US1 (Phase 3)** → **US2 (Phase 4)** → **US3 (Phase 5)** → **US4 Tests (Phase 6)** → **Polish (Phase 7)**.
- Lưu ý: `US1`, `US2`, `US3` dùng chung file `src/services/sales_assignment_service.py`, `src/api/v1/sales_intake.py` và `src/web/sales_requests_intake.py` nên cần tuần tự hóa phần cập nhật các tệp dùng chung đó, trong khi các tác vụ model/DTO/repo (`T002`, `T003`, `T005`, `T006`, `T007`) và 3 bộ test (`T020`, `T021`, `T022`) có thể thực hiện song song `[P]`.

### Suggested MVP Scope

- **MVP (`Phase 1 + Phase 2 + Phase 3 — US1`)**: Đáp ứng ngay việc lọc yêu cầu chưa có người phụ trách và gán/điều chuyển đúng nhân sự `SAL` `ACTIVE` kèm nhật ký `BR-17` và khóa lạc quan đồng thời.
- **Full Feature (`Phase 1–7`)**: Hoàn thiện đầy đủ nhật ký trao đổi đa kênh, kiểm soát thời gian thực tế, đính chính bất biến, phân quyền `NFR-01` và cách ly `PUB-04`.

### Parallel Example: Foundational Phase (Phase 2)

```bash
# Tạo song song 2 model mới, schemas và UserRepository queries:
T002: src/models/service_request_assignment.py
T003: src/models/service_request_communication.py
T005: src/schemas/sales_assignment.py + src/schemas/sales_request.py
T006: src/repositories/user_repo.py
```
