from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from src.core.logging import get_logger
from src.core.security import hash_password
from src.models.truck import Truck, TruckStatus
from src.models.driver import Driver, DriverStatus
from src.models.booking import ResourceBooking, ResourceType, BookingStatus, ServiceType
from src.models.user import User, UserRole
from src.models.trip import Trip, TripStatus
from src.services.truck_service import TruckService

logger = get_logger("seed")


def seed_initial_data(db: Session) -> None:
    """Populates realistic initial data for Trucks, Drivers, Bookings, Users, and Trips if empty."""

    # 1. Seed Trucks, Drivers, and Bookings if Trucks empty
    truck_count = db.query(Truck).count()
    if truck_count == 0:
        logger.info("Seeding initial demo data for TRN-01 (Trucks, Drivers, Bookings)...")

        # 1. Seed Trucks
        trucks_data = [
            ("29C-123.45", "Xe thùng kín 5T", 5000, "Xe phục vụ tuyến Hà Nội - Hải Phòng", TruckStatus.ACTIVE.value),
            ("29H-567.89", "Xe tải bạt 8T", 8000, "Xe chuyên tuyến Bắc - Nam", TruckStatus.ACTIVE.value),
            ("51D-999.88", "Xe đầu kéo Container 40ft", 32000, "Vận tải cảng Cát Lái", TruckStatus.ACTIVE.value),
            ("15C-432.10", "Xe tải đông lạnh 3.5T", 3500, "Bảo dưỡng định kỳ 10,000 km", TruckStatus.MAINTENANCE.value),
            ("43C-888.99", "Xe tải ben 10T", 10000, "Tạm dừng hoạt động chờ đăng kiểm", TruckStatus.INACTIVE.value),
        ]

        truck_entities = []
        for plate, t_type, cap, desc, st in trucks_data:
            norm = TruckService.normalize_plate_number(plate)
            truck = Truck(
                plate_number=plate,
                normalized_plate=norm,
                truck_type=t_type,
                capacity_kg=cap,
                description=desc,
                status=st,
            )
            db.add(truck)
            truck_entities.append(truck)

        db.commit()
        for t in truck_entities:
            db.refresh(t)

        # 2. Seed Drivers
        drivers_data = [
            ("TX001", "Nguyễn Văn An", "0912345678", DriverStatus.ACTIVE.value),
            ("TX002", "Trần Đình Bình", "0987654321", DriverStatus.ACTIVE.value),
            ("TX003", "Lê Hoàng Cường", "0905123456", DriverStatus.ACTIVE.value),
            ("TX004", "Phạm Quốc Dũng", "0933221100", DriverStatus.ACTIVE.value),
            ("TX005", "Hoàng Văn Em", "0977889900", DriverStatus.INACTIVE.value),
        ]

        driver_entities = []
        for code, name, phone, st in drivers_data:
            driver = Driver(
                driver_code=code,
                full_name=name,
                phone_number=phone,
                status=st,
            )
            db.add(driver)
            driver_entities.append(driver)

        db.commit()
        for d in driver_entities:
            db.refresh(d)

        # 3. Seed Realistic Bookings
        now = datetime.now(timezone.utc)
        past_booking_truck = ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=truck_entities[0].id,
            reference_code="TRIP-2026-PAST01",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(days=5),
            end_time=now - timedelta(days=4),
            status=BookingStatus.COMPLETED.value,
        )
        past_booking_driver = ResourceBooking(
            resource_type=ResourceType.DRIVER.value,
            resource_id=driver_entities[0].id,
            reference_code="TRIP-2026-PAST01",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(days=5),
            end_time=now - timedelta(days=4),
            status=BookingStatus.COMPLETED.value,
        )

        future_booking_truck = ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=truck_entities[0].id,
            reference_code="ORDER-2026-FUT99",
            service_type=ServiceType.FREIGHT.value,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=4),
            status=BookingStatus.CONFIRMED.value,
        )
        future_booking_driver = ResourceBooking(
            resource_type=ResourceType.DRIVER.value,
            resource_id=driver_entities[0].id,
            reference_code="ORDER-2026-FUT99",
            service_type=ServiceType.FREIGHT.value,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=4),
            status=BookingStatus.CONFIRMED.value,
        )

        db.add_all([past_booking_truck, past_booking_driver, future_booking_truck, future_booking_driver])
        db.commit()
        logger.info("Demo data successfully seeded: 5 Trucks, 5 Drivers, 4 Bookings.")

    # 4. Seed Users (Feature 002: User Auth & Access Control)
    user_count = db.query(User).count()
    if user_count == 0:
        logger.info("Seeding demo users (dsp_user, sal_user, mgr_user)...")
        demo_pwd_hash = hash_password("password123")
        users_data = [
            ("dsp_user", demo_pwd_hash, "Nguyễn Văn Điều Phối", UserRole.DSP.value),
            ("sal_user", demo_pwd_hash, "Trần Thị Kinh Doanh", UserRole.SAL.value),
            ("mgr_user", demo_pwd_hash, "Lê Quản Lý Đội Xe", UserRole.MGR.value),
            ("dsp", demo_pwd_hash, "Nguyễn Văn Điều Phối", UserRole.DSP.value),
            ("sal", demo_pwd_hash, "Trần Thị Kinh Doanh", UserRole.SAL.value),
            ("mgr", demo_pwd_hash, "Lê Quản Lý Đội Xe", UserRole.MGR.value),
        ]
        for username, pwd_hash, full_name, role in users_data:
            user = User(
                username=username,
                password_hash=pwd_hash,
                full_name=full_name,
                role=role,
                is_active=True,
            )
            db.add(user)
        db.commit()
        logger.info("Demo users successfully seeded: dsp_user, sal_user, mgr_user (password: password123).")

    # Idempotently seed ADM, WHS, FIN internal users even if operational users already existed
    extra_demo_roles = [
        (("adm_user", "adm"), "Phạm Quản Trị Hệ Thống", UserRole.ADM.value),
        (("whs_user", "whs"), "Võ Nhân Viên Kho", UserRole.WHS.value),
        (("fin_user", "fin"), "Hoàng Kế Toán Tài Chính", UserRole.FIN.value),
    ]
    missing_usernames = [
        (uname, full_name, role_val)
        for unames, full_name, role_val in extra_demo_roles
        for uname in unames
        if not db.query(User).filter(User.username == uname).first()
    ]
    if missing_usernames:
        try:
            extra_pwd_hash = hash_password("password123")
            for uname, full_name, role_val in missing_usernames:
                db.add(
                    User(
                        username=uname,
                        password_hash=extra_pwd_hash,
                        full_name=full_name,
                        role=role_val,
                        is_active=True,
                    )
                )
            db.commit()
            logger.info(
                "Seeded missing internal demo users: %s",
                ", ".join(u[0] for u in missing_usernames),
            )
        except Exception as exc:
            db.rollback()
            logger.warning(
                "Skipped extra role seed (check users.ck_user_role_valid constraint if using legacy SQLite DB): %s",
                exc,
            )

    # 5. Seed Trips (Feature 003: TRN-02 Dispatch & Schedule Management)
    trip_count = db.query(Trip).count()
    if trip_count == 0:
        logger.info("Seeding initial demo trips for TRN-02...")
        now = datetime.now(timezone.utc)
        trips_data = [
            (
                "TRIP-2026-001",
                "Công ty CP May Xuất khẩu Hà Nội",
                "0912345678",
                "Kho A, KCN Nội Bài, Sóc Sơn, Hà Nội",
                "Cảng Hải Phòng, Ngô Quyền, Hải Phòng",
                4500,
                "Hàng may mặc xuất khẩu",
                None,
                None,
                TripStatus.UNASSIGNED.value,
                None,
                None,
                "Yêu cầu bạt che mưa kín nước",
            ),
            (
                "TRIP-2026-002",
                "Tập đoàn Điện tử Viễn thông",
                "0987654321",
                "KCN Yên Phong, Bắc Ninh",
                "Cảng Đình Vũ, Hải Phòng",
                7200,
                "Linh kiện điện tử bán dẫn",
                None,
                None,
                TripStatus.UNASSIGNED.value,
                None,
                None,
                "Hàng giá trị cao, đi cao tốc Hà Nội - Hải Phòng",
            ),
            (
                "TRIP-2026-003",
                "Công ty TNHH Thép Việt Nhật",
                "0905112233",
                "Nhà máy thép, Vũng Áng, Hà Tĩnh",
                "Cầu Nhật Lệ, Đồng Hới, Quảng Bình",
                28000,
                "Thép cuộn công nghiệp",
                None,
                None,
                TripStatus.UNASSIGNED.value,
                None,
                None,
                "Yêu cầu xe đầu kéo tải trọng lớn",
            ),
            (
                "ORDER-2026-FUT99",
                "Công ty Nông sản Ba Vì",
                "0933445566",
                "Nông trường Ba Vì, Hà Nội",
                "Siêu thị BigC Thăng Long, Cầu Giấy, Hà Nội",
                3000,
                "Rau củ quả tươi sống",
                now + timedelta(days=2),
                now + timedelta(days=4),
                TripStatus.ASSIGNED.value,
                1,
                1,
                "Đơn đã gán xe 29C-123.45 và tài xế TX001",
            ),
            (
                "TRIP-2026-005",
                "Công ty Bê tông Xây dựng Thăng Long",
                "0977889911",
                "Mỏ đá Lương Sơn, Hòa Bình",
                "Công trường Vành đai 4, Hoài Đức, Hà Nội",
                12000,
                "Cát và đá dăm xây dựng",
                None,
                None,
                TripStatus.UNASSIGNED.value,
                None,
                None,
                "Đơn tải trọng lớn 12T",
            ),
            (
                "TRIP-2026-PKUP",
                "Công ty Dệt may Phong Phú",
                "0911223388",
                "Kho Quận 9, TP.HCM",
                "Kho ICD Tân Cảng Sóng Thần, Bình Dương",
                3200,
                "Vải cuộn dệt kim",
                now - timedelta(hours=3),
                now + timedelta(hours=5),
                TripStatus.PICKED_UP.value,
                2,
                2,
                "Đã nhận hàng lúc 07:30, sẵn sàng xuất phát",
            ),
            (
                "TRIP-2026-TRNST",
                "Công ty Thiết bị Y tế MedTech",
                "0944556677",
                "KCN VSIP 1, Bình Dương",
                "Bệnh viện Đa khoa Tỉnh Bình Thuận",
                2500,
                "Thiết bị y tế khử khuẩn",
                now - timedelta(hours=5),
                now + timedelta(hours=8),
                TripStatus.IN_TRANSIT.value,
                3,
                3,
                "Đang lưu thông trên Quốc lộ 1A",
            ),
            (
                "TRIP-2026-DELIV",
                "Công ty Điện máy Gia dụng Sunhouse",
                "0988776655",
                "Tổng kho Quang Minh, Mê Linh, Hà Nội",
                "Đại lý Điện máy Xanh, TP. Bắc Giang",
                1800,
                "Thiết bị nhà bếp và nồi cơm điện",
                now - timedelta(hours=6),
                now + timedelta(hours=2),
                TripStatus.DELIVERED.value,
                4,
                4,
                "Đã giao cho anh Hoàng quản lý kho, đã ký biên bản bàn giao",
            ),
        ]

        for (
            ref,
            s_name,
            s_phone,
            p_addr,
            d_addr,
            weight,
            c_type,
            s_time,
            e_time,
            status_val,
            t_id,
            d_id,
            notes,
        ) in trips_data:
            p_time = now - timedelta(hours=5) if status_val in [TripStatus.PICKED_UP.value, TripStatus.IN_TRANSIT.value, TripStatus.DELIVERED.value] else None
            d_time = now - timedelta(hours=4) if status_val in [TripStatus.IN_TRANSIT.value, TripStatus.DELIVERED.value] else None
            deliv_time = now - timedelta(hours=1) if status_val == TripStatus.DELIVERED.value else None
            trip = Trip(
                reference_code=ref,
                sender_name=s_name,
                sender_phone=s_phone,
                pickup_address=p_addr,
                delivery_address=d_addr,
                cargo_weight_kg=weight,
                cargo_type=c_type,
                estimated_start_time=s_time,
                estimated_end_time=e_time,
                status=status_val,
                assigned_truck_id=t_id,
                assigned_driver_id=d_id,
                actual_pickup_time=p_time,
                actual_depart_time=d_time,
                actual_delivery_time=deliv_time,
                recipient_name="Hoàng Quản Lý Kho" if status_val == TripStatus.DELIVERED.value else None,
                notes=notes,
            )
            db.add(trip)
        db.commit()

        # Seed bookings for PKUP, TRNST and DELIV
        b_pkup_truck = ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=2,
            reference_code="TRIP-2026-PKUP",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(hours=3),
            end_time=now + timedelta(hours=5),
            status=BookingStatus.IN_PROGRESS.value,
        )
        b_pkup_driver = ResourceBooking(
            resource_type=ResourceType.DRIVER.value,
            resource_id=2,
            reference_code="TRIP-2026-PKUP",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(hours=3),
            end_time=now + timedelta(hours=5),
            status=BookingStatus.IN_PROGRESS.value,
        )
        b_trnst_truck = ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=3,
            reference_code="TRIP-2026-TRNST",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(hours=5),
            end_time=now + timedelta(hours=8),
            status=BookingStatus.IN_PROGRESS.value,
        )
        b_trnst_driver = ResourceBooking(
            resource_type=ResourceType.DRIVER.value,
            resource_id=3,
            reference_code="TRIP-2026-TRNST",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(hours=5),
            end_time=now + timedelta(hours=8),
            status=BookingStatus.IN_PROGRESS.value,
        )
        b_deliv_truck = ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=4,
            reference_code="TRIP-2026-DELIV",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(hours=6),
            end_time=now + timedelta(hours=2),
            status=BookingStatus.IN_PROGRESS.value,
        )
        b_deliv_driver = ResourceBooking(
            resource_type=ResourceType.DRIVER.value,
            resource_id=4,
            reference_code="TRIP-2026-DELIV",
            service_type=ServiceType.FREIGHT.value,
            start_time=now - timedelta(hours=6),
            end_time=now + timedelta(hours=2),
            status=BookingStatus.IN_PROGRESS.value,
        )
        db.add_all([b_pkup_truck, b_pkup_driver, b_trnst_truck, b_trnst_driver, b_deliv_truck, b_deliv_driver])
        db.commit()

        # Seed sample evidence for DELIV trip
        deliv_trip = db.query(Trip).filter(Trip.reference_code == "TRIP-2026-DELIV").first()
        if deliv_trip:
            from src.models.trip_evidence import TripEvidence
            sample_evidence = TripEvidence(
                trip_id=deliv_trip.id,
                file_path="uploads/evidence/sample_pod_bien_ban.pdf",
                file_name="bien_ban_ban_giao_sunhouse.pdf",
                file_size_bytes=102400,
                mime_type="application/pdf",
                evidence_type="POD",
                notes="Biên bản giao hàng có đủ chữ ký và dấu đại lý",
                uploaded_by_user_id=1,
            )
            db.add(sample_evidence)
            db.commit()

        # Seed sample issue for TRNST trip (Feature 006: TRN-05)
        trnst_trip = db.query(Trip).filter(Trip.reference_code == "TRIP-2026-TRNST").first()
        if trnst_trip and not trnst_trip.issues:
            from src.models.trip_issue import TripIssue, IssueStatus
            sample_issue = TripIssue(
                trip_id=trnst_trip.id,
                issue_type="VEHICLE_BREAKDOWN",
                description="Xe bị thủng lốp sau trên cao tốc Pháp Vân - Cầu Giẽ, đang chờ đội cứu hộ.",
                occurred_at=now - timedelta(hours=2),
                handled_by="Tài xế Nguyễn Văn A & Cứu hộ cao tốc",
                estimated_resolution_time=now + timedelta(hours=1),
                status=IssueStatus.OPEN.value,
                reported_by_user_id=1,
            )
            db.add(sample_issue)
            db.commit()

        logger.info("Demo trips successfully seeded (8 trips: 4 UNASSIGNED, 1 ASSIGNED, 1 PICKED_UP, 1 IN_TRANSIT, 1 DELIVERED with sample evidence & open issue).")

    # 6. Seed Public Website Content (Feature 008: PUB-01)
    seed_public_contents(db)

    # 7. Seed UAT Lookup Samples (Feature 011: PUB-04)
    seed_public_uat_lookup_samples(db)

    # 8. Seed Demo Customers (Feature 013: SAL-01)
    seed_demo_customers(db)
    seed_uat_acceptance_dataset(db)


def seed_public_contents(db: Session) -> None:
    """Idempotently populate published public website sections plus sample DRAFT/HIDDEN pages."""
    import json
    from src.models.public_content import (
        PublicContent,
        PublicPageType,
        PublishStatus,
        PublicServiceCode,
    )

    if db.query(PublicContent).count() > 0:
        return

    logger.info("Seeding initial public website contents for PUB-01...")
    entries = [
        PublicContent(
            slug="home",
            page_type=PublicPageType.HOME.value,
            service_code=None,
            title="Giải Pháp Vận Tải Nội Địa, Thuê Xe & Kho Trung Chuyển Chuẩn Xác",
            summary="Một đội xe chủ động, một kho trung chuyển tập trung và quy trình tiếp nhận minh bạch bằng VND theo múi giờ Asia/Ho_Chi_Minh.",
            body_html="<p>Chúng tôi cung cấp ba dịch vụ logistics cốt lõi cho doanh nghiệp và khách hàng cá nhân: <strong>Vận tải hàng hóa nội địa một điểm lấy/giao</strong>, <strong>Cho thuê xe tải không kèm tài xế</strong> và <strong>Kho lưu ngắn hạn quản lý theo lô</strong>.</p>",
            reference_price_note="Đơn giá hiển thị trên website chỉ là mức tham khảo khởi điểm theo tuyến/tải trọng, không thay thế báo giá chính thức.",
            metadata_json=json.dumps(
                {
                    "highlights": [
                        {"icon": "bi-truck", "title": "Vận tải 1-chuyến", "desc": "Một điểm lấy và một điểm giao trên mỗi chuyến, theo dõi mốc thời gian rõ ràng."},
                        {"icon": "bi-key", "title": "Thuê xe chủ động", "desc": "Thuê xe không kèm tài xế theo khoảng thời gian đặt trước, bàn giao có biên bản."},
                        {"icon": "bi-boxes", "title": "Kho lưu ngắn hạn", "desc": "Quản lý theo lô và dòng hàng theo đơn vị đếm cố định (kiện/thùng/pallet)."},
                    ]
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=1,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="about",
            page_type=PublicPageType.ABOUT.value,
            service_code=None,
            title="Giới Thiệu Công Ty & Hồ Sơ Năng Lực",
            summary="Đơn vị vận hành tập trung một công ty, một đội xe nội bộ và một kho trung chuyển ngắn hạn, phục vụ trên toàn quốc.",
            body_html=(
                "<p>Theo hồ sơ năng lực chính thức, chúng tôi vận hành theo mô hình tập trung: "
                "<strong>một đội xe đa tải trọng</strong> và <strong>một kho trung chuyển ngắn hạn</strong>.</p>"
                "<ul>"
                "<li>Mọi giao dịch báo giá và thanh toán sử dụng đồng tiền <strong>VND</strong>, hiển thị thời gian chuẩn <strong>Asia/Ho_Chi_Minh</strong>.</li>"
                "<li>Khách hàng không cần tạo tài khoản vẫn có thể tìm hiểu dịch vụ, gửi yêu cầu tư vấn và tra cứu hồ sơ bằng mã/token được cấp.</li>"
                "<li>Hồ sơ công ty chỉ giới thiệu phạm vi dịch vụ và thông số tham khảo; lịch xe và tồn kho thực tế được kiểm tra khi tiếp nhận yêu cầu cụ thể.</li>"
                "</ul>"
            ),
            reference_price_note=None,
            metadata_json=json.dumps(
                {
                    "company_name": "Công ty Cổ phần Vận Tải & Logistics Freight ERP",
                    "operating_hours": "Thứ 2 – Thứ 7: 07:30 – 18:00 (Asia/Ho_Chi_Minh)",
                    "currency": "VND",
                    "scope_notes": [
                        "Không hỗ trợ hàng nguy hiểm hoặc kiểm soát nhiệt độ chuyên sâu ngoài quy cách tiêu chuẩn.",
                        "Mỗi đơn hàng gắn với một loại dịch vụ chính rõ ràng; đơn kho và vận tải liên kết vẫn quản lý trạng thái độc lập.",
                    ],
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=2,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="van-tai-noi-dia",
            page_type=PublicPageType.SERVICE.value,
            service_code=PublicServiceCode.FREIGHT.value,
            title="Vận Tải Hàng Hóa Nội Địa",
            summary="Chuyên chở hàng hóa nội địa theo tuyến một điểm lấy và một điểm giao, kiểm soát tải trọng và bằng chứng giao nhận POD.",
            body_html=(
                "<p>Dịch vụ vận tải nội địa đáp ứng nhu cầu chuyển hàng nguyên chuyến hoặc theo lô hàng có khối lượng xác định (kg).</p>"
                "<ul>"
                "<li>Mỗi đơn vận tải tương ứng một chuyến, xác định rõ một điểm lấy và một điểm giao.</li>"
                "<li>Kiểm soát chặt chẽ tải trọng xe trước khi phân công và xuất phát.</li>"
                "<li>Lưu giữ biên bản bàn giao / chứng từ giao hàng (POD) khi hoàn thành chuyến.</li>"
                "</ul>"
            ),
            reference_price_note="Từ 1.200.000 VND / chuyến nội vùng (xe 1.5T–5T) hoặc 18.000 – 28.000 VND/km cho tuyến liên tỉnh.",
            metadata_json=json.dumps(
                {
                    "icon": "bi-truck-front",
                    "required_inputs": [
                        "Điểm lấy và điểm giao hàng",
                        "Tên / mô tả hàng hóa và khối lượng ước tính (kg)",
                        "Thời gian lấy hàng dự kiến",
                    ],
                    "highlights": ["Một điểm lấy – một điểm giao", "Theo dõi mốc nhận & giao hàng", "Có chứng từ giao nhận POD"],
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=10,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="thue-xe-tu-lai",
            page_type=PublicPageType.SERVICE.value,
            service_code=PublicServiceCode.RENTAL.value,
            title="Cho Thuê Xe Tải Không Kèm Tài Xế",
            summary="Thuê xe tải chủ động theo ngày/tuần không kèm tài xế, bàn giao và nhận lại minh bạch theo biên bản & số kilomet.",
            body_html=(
                "<p>Giải pháp thuê phương tiện không kèm tài xế dành cho doanh nghiệp có sẵn đội ngũ lái xe hoặc nhu cầu vận hành nội bộ.</p>"
                "<ul>"
                "<li>Mỗi đơn thuê gắn với một xe và khoảng thời gian đặt trước rõ ràng.</li>"
                "<li>Kiểm tra tình trạng xe, số kilomet và lập biên bản bàn giao/nhận lại đầy đủ.</li>"
                "<li>Phạm vi ngoài gói gồm hỗ trợ sửa chữa phát sinh ngoài hợp đồng hoặc nhiên liệu tiêu thụ thực tế.</li>"
                "</ul>"
            ),
            reference_price_note="Từ 950.000 VND / ngày đối với xe tải nhẹ 1.5T–2.5T; xe 5T–8T từ 1.450.000 VND / ngày.",
            metadata_json=json.dumps(
                {
                    "icon": "bi-key",
                    "required_inputs": [
                        "Loại xe hoặc tải trọng mong muốn",
                        "Thời gian bắt đầu và kết thúc dự kiến",
                        "Mục đích sử dụng phương tiện",
                    ],
                    "highlights": ["Không kèm tài xế", "Đặt trước theo khung thời gian", "Biên bản bàn giao & nhận lại rõ ràng"],
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=20,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="kho-luu-ngan-han",
            page_type=PublicPageType.SERVICE.value,
            service_code=PublicServiceCode.WAREHOUSE.value,
            title="Kho Lưu Ngắn Hạn & Trung Chuyển",
            summary="Lưu giữ hàng hóa ngắn hạn tại kho trung chuyển, quản lý nhập/xuất theo lô và đơn vị đếm cố định (kiện, thùng, pallet).",
            body_html=(
                "<p>Kho trung chuyển phục vụ lưu trữ ngắn hạn và gom/tách lô hàng trước khi điều phối giao nhận.</p>"
                "<ul>"
                "<li>Quản lý tồn theo lô hàng và từng dòng hàng với đơn vị đếm cố định (kiện, thùng, pallet), không quy đổi chéo đơn vị.</li>"
                "<li>Có thể liên kết với đơn vận tải cùng lô hàng trong khi vẫn tách bạch trạng thái và khoản phải thu.</li>"
                "<li>Lưu ý: chưa tiếp nhận hàng nguy hiểm, hóa chất độc hại hoặc hàng yêu cầu kiểm soát nhiệt độ lạnh sâu.</li>"
                "</ul>"
            ),
            reference_price_note="Từ 25.000 VND / pallet / ngày hoặc 12.000 VND / m3 / ngày lưu kho tiêu chuẩn.",
            metadata_json=json.dumps(
                {
                    "icon": "bi-boxes",
                    "required_inputs": [
                        "Tên / mô tả hàng hóa",
                        "Ít nhất một dòng số lượng nguyên dương và đơn vị đếm",
                        "Thời gian nhập/xuất dự kiến",
                    ],
                    "highlights": ["Quản lý theo lô & dòng hàng", "Chứng từ nhập/xuất minh bạch", "Liên kết linh hoạt với vận tải"],
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=30,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="fleet",
            page_type=PublicPageType.FLEET_REF.value,
            service_code=None,
            title="Loại Xe & Tải Trọng Tham Khảo",
            summary="Danh mục chủng loại phương tiện và mức tải trọng tham khảo phục vụ vận tải nội địa và cho thuê xe.",
            body_html=(
                "<p>Bảng thông số dưới đây giúp khách hàng ước lượng loại xe phù hợp với khối lượng và kích thước lô hàng. "
                "<strong>Thông số mang tính tham khảo năng lực đội xe</strong>, không phản ánh trạng thái trống lịch tại thời điểm hiện tại.</p>"
            ),
            reference_price_note="Cước tham khảo thay đổi theo cự ly, thời gian thuê và yêu cầu bốc xếp thực tế.",
            metadata_json=json.dumps(
                {
                    "vehicle_classes": [
                        {"name": "Xe tải nhẹ thùng kín 1.5T – 2.5T", "capacity_kg": "1.500 – 2.500 kg", "dimensions": "3.2m x 1.7m x 1.7m", "usage": "Giao hàng nội thành, tuyến ngắn"},
                        {"name": "Xe tải trung thùng kín 5T", "capacity_kg": "5.000 kg", "dimensions": "6.0m x 2.1m x 2.1m", "usage": "Liên tỉnh Bắc – Trung – Nam"},
                        {"name": "Xe tải bạt 8T", "capacity_kg": "8.000 kg", "dimensions": "7.5m x 2.3m x 2.3m", "usage": "Hàng pallet, máy móc công nghiệp"},
                        {"name": "Đầu kéo Container 40ft", "capacity_kg": "28.000 – 32.000 kg", "dimensions": "12.0m x 2.35m x 2.4m", "usage": "Hàng khối lượng lớn, cảng & KCN"},
                    ]
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=40,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="warehouse",
            page_type=PublicPageType.WAREHOUSE_REF.value,
            service_code=None,
            title="Thông Tin Kho Trung Chuyển Tham Khảo",
            summary="Kho lưu ngắn hạn tiêu chuẩn phục vụ trung chuyển, gom lô và bàn giao chứng từ nhập/xuất rõ ràng.",
            body_html=(
                "<p>Kho trung chuyển được thiết kế cho nhu cầu lưu trữ ngắn hạn, đóng vai trò điểm đệm giữa các chặng vận tải nội địa.</p>"
                "<p><em>Lưu ý phạm vi:</em> Kho quản lý theo lô và dòng hàng (kiện/thùng/pallet), chưa áp dụng quản lý vị trí kệ chi tiết, kho lạnh chuyên biệt hoặc hàng nguy hiểm.</p>"
            ),
            reference_price_note="Phí lưu kho tham khảo tính theo pallet/kiện/ngày và phụ thuộc thời gian lưu thực tế.",
            metadata_json=json.dumps(
                {
                    "warehouse_specs": [
                        {"label": "Mô hình", "value": "01 Kho trung chuyển ngắn hạn tập trung"},
                        {"label": "Đơn vị quản lý", "value": "Theo lô (Lot) và dòng hàng (kiện / thùng / pallet)"},
                        {"label": "Chứng từ", "value": "Phiếu nhập kho, phiếu xuất kho xác nhận điện tử"},
                        {"label": "Giới hạn tiếp nhận", "value": "Không nhận hàng nguy hiểm hoặc hàng yêu cầu kiểm soát nhiệt độ đặc biệt"},
                    ]
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=50,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="process",
            page_type=PublicPageType.PROCESS.value,
            service_code=None,
            title="Quy Trình Tiếp Nhận & Cung Cấp Dịch Vụ",
            summary="Từ lúc gửi nhu cầu đến khi báo giá, xác nhận đơn, thực hiện dịch vụ và đối chiếu hoàn tất.",
            body_html="<p>Quy trình phục vụ minh bạch gồm 5 bước chuẩn hóa để khách hàng dễ dàng theo dõi mà không cần tạo tài khoản.</p>",
            reference_price_note=None,
            metadata_json=json.dumps(
                {
                    "steps": [
                        {"step": "01", "title": "Gửi nhu cầu dịch vụ", "desc": "Khách chọn dịch vụ (Vận tải / Thuê xe / Kho) và cung cấp thông tin liên hệ, hàng hóa dự kiến."},
                        {"step": "02", "title": "Tư vấn & Báo giá (VND)", "desc": "Bộ phận Kinh doanh xác minh nhu cầu, lập báo giá chi tiết bằng VND có ngày hiệu lực rõ ràng."},
                        {"step": "03", "title": "Xác nhận đơn dịch vụ", "desc": "Khi khách chấp thuận báo giá, hệ thống khởi tạo đơn dịch vụ chính thức."},
                        {"step": "04", "title": "Điều phối & Thực hiện", "desc": "Điều phối viên hoặc nhân viên kho tổ chức phân xe, bàn giao thuê hoặc nhập/xuất kho theo cam kết."},
                        {"step": "05", "title": "Hoàn tất & Đối chiếu", "desc": "Cập nhật chứng từ bàn giao/POD và theo dõi thanh toán minh bạch."},
                    ]
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=60,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="faq",
            page_type=PublicPageType.FAQ.value,
            service_code=None,
            title="Câu Hỏi Thường Gặp (FAQ)",
            summary="Giải đáp nhanh về cách gửi yêu cầu, báo giá tham khảo, thuê xe và tra cứu tiến độ không cần tài khoản.",
            body_html="<p>Tổng hợp các câu hỏi thường gặp dành cho khách hàng tìm hiểu và sử dụng dịch vụ.</p>",
            reference_price_note=None,
            metadata_json=json.dumps(
                {
                    "faqs": [
                        {"q": "Tôi có cần tạo tài khoản để gửi yêu cầu dịch vụ không?", "a": "Không. Khách hàng không cần đăng ký tài khoản khi xem thông tin công khai hoặc gửi yêu cầu tư vấn."},
                        {"q": "Mức giá hiển thị trên website có phải giá chốt cuối cùng không?", "a": "Không. Mọi mức giá trên website đều là giá tham khảo. Báo giá chính thức bằng VND chỉ có hiệu lực sau khi bộ phận Kinh doanh tiếp nhận nhu cầu và phát hành báo giá."},
                        {"q": "Dịch vụ cho thuê xe có kèm tài xế không?", "a": "Không. Dịch vụ thuê xe của công ty là cho thuê xe không kèm tài xế theo thời gian đặt trước."},
                        {"q": "Một đơn hàng có thể gộp cả vận tải và lưu kho chung một báo giá không?", "a": "Mỗi đơn phục vụ một loại dịch vụ chính. Đơn kho và đơn vận tải có thể liên kết cùng lô hàng nhưng giữ trạng thái và công nợ riêng."},
                    ]
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=70,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="contact",
            page_type=PublicPageType.CONTACT.value,
            service_code=None,
            title="Thông Tin Liên Hệ & Hỗ Trợ Khách Hàng",
            summary="Liên hệ trực tiếp qua hotline hoặc email để được tư vấn phương án vận tải, thuê xe và kho bãi.",
            body_html="<p>Đội ngũ Kinh doanh và Điều phối sẵn sàng tiếp nhận nhu cầu tư vấn của quý khách trong giờ làm việc chuẩn (Asia/Ho_Chi_Minh).</p>",
            reference_price_note=None,
            metadata_json=json.dumps(
                {
                    "hotline": "19001088",
                    "hotline_display": "1900 1088",
                    "email": "contact@freight-logistics.vn",
                    "address": "Khu Công Nghiệp Tân Bình, TP. Hồ Chí Minh",
                    "working_hours": "Thứ 2 – Thứ 7: 07:30 – 18:00 (Asia/Ho_Chi_Minh)",
                },
                ensure_ascii=False,
            ),
            status=PublishStatus.PUBLISHED.value,
            sort_order=80,
            updated_by="system_seed",
        ),
        PublicContent(
            slug="khuyen-mai-nhap",
            page_type=PublicPageType.CUSTOM.value,
            service_code=None,
            title="Bảng Giá Ưu Đãi Quý IV (Bản Nháp Nội Bộ)",
            summary="Nội dung đang soạn thảo, chưa công bố công khai.",
            body_html="<p>Nội dung nháp chưa được duyệt để hiển thị cho khách truy cập.</p>",
            reference_price_note=None,
            metadata_json=None,
            status=PublishStatus.DRAFT.value,
            sort_order=90,
            updated_by="admin_seed",
        ),
        PublicContent(
            slug="dich-vu-cu-an",
            page_type=PublicPageType.CUSTOM.value,
            service_code=None,
            title="Gói Dịch Vụ Tạm Ngưng (Đã Ẩn)",
            summary="Nội dung đã ẩn khỏi website công khai.",
            body_html="<p>Trang này đã chuyển sang trạng thái HIDDEN và không được phép truy cập công khai.</p>",
            reference_price_note=None,
            metadata_json=None,
            status=PublishStatus.HIDDEN.value,
            sort_order=95,
            updated_by="admin_seed",
        ),
    ]

    db.add_all(entries)
    db.commit()
    logger.info("Public website contents successfully seeded (%d records).", len(entries))


def seed_public_uat_lookup_samples(db: Session) -> None:
    """
    Idempotently populate UAT representative public lookup profiles (PUB-04 / NFR-03):
    - REQ-UAT-ACTIVE-001 + ORD-UAT-2026-001 (linked Trip + milestones, ACTIVE)
    - REQ-UAT-NEW-002 (no order yet, ACTIVE)
    - REQ-UAT-REVOKED-003 (REVOKED token + audit log)
    - REQ-UAT-EXPIRED-004 (expired token)
    """
    import hashlib
    import json
    from src.models.lookup_token import (
        LookupTokenAction,
        LookupTokenAuditLog,
        LookupTokenStatus,
        RequestLookupToken,
    )
    from src.models.service_request import (
        RequestSource,
        ServiceRequest,
        ServiceRequestStatus,
    )
    from src.models.trip_event import TripEvent, TripEventType
    from src.models.trip_issue import IssueStatus, TripIssue

    if db.query(ServiceRequest).filter(ServiceRequest.request_code == "REQ-UAT-ACTIVE-001").first():
        return

    now = datetime.now(timezone.utc)
    uat_trip = db.query(Trip).filter(Trip.reference_code == "TRIP-UAT-2026-001").first()
    if uat_trip is None:
        uat_truck = db.query(Truck).first()
        uat_driver = db.query(Driver).first()
        uat_trip = Trip(
            reference_code="TRIP-UAT-2026-001",
            sender_name="Đại diện UAT Logistics",
            sender_phone="0909000111",
            pickup_address="KCN Tân Bình, TP.HCM",
            delivery_address="KCN Amata, Đồng Nai",
            cargo_weight_kg=2500,
            cargo_type="Hàng mẫu kiểm thử UAT",
            estimated_start_time=now - timedelta(hours=5),
            estimated_end_time=now + timedelta(hours=4),
            status=TripStatus.IN_TRANSIT.value,
            assigned_truck_id=uat_truck.id if uat_truck else None,
            assigned_driver_id=uat_driver.id if uat_driver else None,
            actual_pickup_time=now - timedelta(hours=4),
            actual_depart_time=now - timedelta(hours=3),
            notes="Ghi chú nội bộ UAT (không được lộ ra BR-18)",
        )
        db.add(uat_trip)
        db.flush()
        db.add_all([
            TripEvent(
                trip_id=uat_trip.id,
                event_type=TripEventType.PICKUP_CONFIRMED.value,
                from_status=TripStatus.ASSIGNED.value,
                to_status=TripStatus.PICKED_UP.value,
                actual_time=now - timedelta(hours=4),
                recorded_at=now - timedelta(hours=4),
                notes="Ghi chú nhận hàng nội bộ UAT",
            ),
            TripEvent(
                trip_id=uat_trip.id,
                event_type=TripEventType.DEPARTURE_CONFIRMED.value,
                from_status=TripStatus.PICKED_UP.value,
                to_status=TripStatus.IN_TRANSIT.value,
                actual_time=now - timedelta(hours=3),
                recorded_at=now - timedelta(hours=3),
                notes="Ghi chú xuất phát nội bộ UAT",
            ),
        ])
        db.add(
            TripIssue(
                trip_id=uat_trip.id,
                issue_type="TRAFFIC_DELAY",
                description="Mô tả sự cố nội bộ UAT (không lộ BR-18)",
                status=IssueStatus.OPEN.value,
                occurred_at=now - timedelta(hours=1),
                handled_by="Nhân viên điều phối nội bộ",
            )
        )

    def _hash_uat(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    # Demo token strings stored exclusively as one-way SHA-256 hashes (NFR-03)
    uat_specs = [
        {
            "request_code": "REQ-UAT-ACTIVE-001",
            "order_code": "ORD-UAT-2026-001",
            "linked_trip_id": uat_trip.id,
            "status": ServiceRequestStatus.CONFIRMED.value,
            "sub_key": "uat_seed_active_001",
            "raw_token": "UAT-Active-Lookup-Token-2026-001",
            "tok_status": LookupTokenStatus.ACTIVE.value,
            "expires_at": None,
            "revoked_at": None,
            "created_at": now - timedelta(days=1),
        },
        {
            "request_code": "REQ-UAT-NEW-002",
            "order_code": None,
            "linked_trip_id": None,
            "status": ServiceRequestStatus.NEW.value,
            "sub_key": "uat_seed_new_002",
            "raw_token": "UAT-New-Lookup-Token-2026-002",
            "tok_status": LookupTokenStatus.ACTIVE.value,
            "expires_at": None,
            "revoked_at": None,
            "created_at": now - timedelta(hours=6),
        },
        {
            "request_code": "REQ-UAT-REVOKED-003",
            "order_code": None,
            "linked_trip_id": None,
            "status": ServiceRequestStatus.CLARIFYING.value,
            "sub_key": "uat_seed_revoked_003",
            "raw_token": "UAT-Revoked-Lookup-Token-2026-003",
            "tok_status": LookupTokenStatus.REVOKED.value,
            "expires_at": None,
            "revoked_at": now - timedelta(hours=2),
            "created_at": now - timedelta(days=2),
        },
        {
            "request_code": "REQ-UAT-EXPIRED-004",
            "order_code": None,
            "linked_trip_id": None,
            "status": ServiceRequestStatus.QUOTING.value,
            "sub_key": "uat_seed_expired_004",
            "raw_token": "UAT-Expired-Lookup-Token-2026-004",
            "tok_status": LookupTokenStatus.ACTIVE.value,
            "expires_at": now - timedelta(days=1),
            "revoked_at": None,
            "created_at": now - timedelta(days=5),
        },
    ]

    for spec in uat_specs:
        req = ServiceRequest(
            request_code=spec["request_code"],
            order_code=spec["order_code"],
            linked_trip_id=spec["linked_trip_id"],
            service_type="FREIGHT",
            source=RequestSource.WEBSITE.value,
            status=spec["status"],
            customer_name="Khách hàng UAT Mẫu",
            contact_name="Người liên hệ UAT",
            phone_raw="0912345678",
            phone_normalized="+84912345678",
            email="uat-sample@example.vn",
            notes="Ghi chú khách hàng UAT",
            consent_accepted=True,
            consent_at=spec["created_at"],
            submission_key=spec["sub_key"],
            client_ip="127.0.0.1",
            service_details_json=json.dumps({
                "pickup_location": "TP.HCM",
                "dropoff_location": "Đồng Nai",
                "cargo_description": "Hàng UAT",
                "estimated_weight_kg": 1000,
            }),
            created_at=spec["created_at"],
            updated_at=now - timedelta(hours=1),
        )
        db.add(req)
        db.flush()

        db.add(
            RequestLookupToken(
                service_request_id=req.id,
                token_hash=_hash_uat(spec["raw_token"]),
                status=spec["tok_status"],
                issued_at=spec["created_at"],
                revoked_at=spec["revoked_at"],
                expires_at=spec["expires_at"],
            )
        )
        db.add(
            LookupTokenAuditLog(
                service_request_id=req.id,
                action=LookupTokenAction.ISSUED.value,
                actor_username="UAT_SEED",
                reason="Khởi tạo dữ liệu đại diện UAT cho PUB-04",
                created_at=spec["created_at"],
            )
        )
        if spec["tok_status"] == LookupTokenStatus.REVOKED.value:
            db.add(
                LookupTokenAuditLog(
                    service_request_id=req.id,
                    action=LookupTokenAction.REVOKED.value,
                    actor_username="sal_demo",
                    reason="Mẫu UAT mô phỏng token đã bị thu hồi",
                    created_at=spec["revoked_at"],
                )
            )

    db.commit()
    logger.info("UAT lookup sample profiles seeded for PUB-04 (4 profiles).")


def seed_demo_customers(db: Session) -> None:
    """Idempotently populate representative SAL-01 demo customer profiles (ACTIVE & INACTIVE)."""
    from src.models.customer import Customer, CustomerStatus, CustomerType
    from src.models.customer_audit import CustomerAuditAction, CustomerAuditLog

    if db.query(Customer).filter(Customer.customer_code == "CUS-DEMO-001").first():
        return

    sal_user = db.query(User).filter(User.role == UserRole.SAL.value).first()
    actor_id = sal_user.id if sal_user else None
    actor_name = sal_user.username if sal_user else "sal_user"

    active_cust = Customer(
        customer_code="CUS-DEMO-001",
        customer_type=CustomerType.BUSINESS.value,
        name="Công ty TNHH Thương Mại Phương Đông",
        contact_name="Nguyễn Minh Quân",
        phone_raw="0912345678",
        phone_normalized="0912345678",
        email="quan.nguyen@phuongdong.vn",
        address="Lô B2 KCN Tân Bình, TP.HCM",
        notes="Khách hàng doanh nghiệp vận chuyển định kỳ",
        status=CustomerStatus.ACTIVE.value,
        version=1,
        created_by_user_id=actor_id,
        updated_by_username=actor_name,
    )
    inactive_cust = Customer(
        customer_code="CUS-DEMO-002",
        customer_type=CustomerType.INDIVIDUAL.value,
        name="Lê Thành Đạt",
        contact_name="Lê Thành Đạt",
        phone_raw="0909777666",
        phone_normalized="0909777666",
        email="dat.le@example.vn",
        address="Quận 12, TP.HCM",
        notes="Khách tạm ngưng hợp tác cuối 2026",
        status=CustomerStatus.INACTIVE.value,
        version=1,
        created_by_user_id=actor_id,
        updated_by_username=actor_name,
    )
    db.add_all([active_cust, inactive_cust])
    db.flush()
    db.add_all([
        CustomerAuditLog(
            customer_id=active_cust.id,
            action=CustomerAuditAction.CREATED.value,
            previous_status=None,
            new_status=CustomerStatus.ACTIVE.value,
            actor_user_id=actor_id,
            actor_username=actor_name,
            change_summary="Khởi tạo dữ liệu khách hàng mẫu SAL-01",
        ),
        CustomerAuditLog(
            customer_id=inactive_cust.id,
            action=CustomerAuditAction.DEACTIVATED.value,
            previous_status=CustomerStatus.ACTIVE.value,
            new_status=CustomerStatus.INACTIVE.value,
            actor_user_id=actor_id,
            actor_username=actor_name,
            reason="Mẫu UAT hồ sơ ngừng hoạt động",
            change_summary="Khởi tạo mẫu ngừng hoạt động (BR-16)",
        ),
    ])
    db.commit()
    logger.info("Demo customers seeded for SAL-01 (CUS-DEMO-001, CUS-DEMO-002).")


def seed_uat_acceptance_dataset(db: Session) -> None:
    """
    Idempotently populate the complete UAT dataset required by Section 2 of
    docs/08_Acceptance_and_Traceability.pdf (accounts, customers, fleet,
    requests, quotes/orders, warehouse lots, and payment transactions).
    """
    from datetime import date, datetime, timedelta, timezone
    from src.core.security import hash_password
    from src.models.customer import Customer, CustomerStatus, CustomerType
    from src.models.order_snapshot import OrderCustomerSnapshot
    from src.models.payment_transaction import (
        PaymentMethod,
        PaymentTransaction,
        PaymentTransactionStatus,
        PaymentTransactionType,
    )
    from src.models.quote import Quote, QuoteLine, QuoteStatus
    from src.models.rental_record import RentalRecord, RentalStatus
    from src.models.service_order import (
        ServiceOrder,
        ServiceOrderAuditAction,
        ServiceOrderAuditLog,
        ServiceOrderStatus,
    )
    from src.models.service_request import ServiceRequest, ServiceRequestStatus
    from src.models.user_role_assignment import UserRoleAssignment
    from src.models.warehouse_adjustment import (
        AdjustmentStatus,
        AdjustmentType,
        WarehouseAdjustmentReceipt,
    )
    from src.models.warehouse_inbound import (
        InboundReceiptStatus,
        WarehouseInboundReceipt,
        WarehouseInboundReceiptLine,
    )
    from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
    from src.models.warehouse_outbound import (
        OutboundReceiptStatus,
        WarehouseOutboundReceipt,
        WarehouseOutboundReceiptLine,
    )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    today = date.today()

    # 1. Accounts: 1 locked account + 1 dual-role (MGR + FIN) account
    if not db.query(User).filter(User.username == "locked_user").first():
        db.add(
            User(
                username="locked_user",
                password_hash=hash_password("password123"),
                full_name="Tài khoản đã khóa (UAT)",
                role=UserRole.SAL.value,
                is_active=False,
            )
        )
    dual_user = db.query(User).filter(User.username == "dual_mgr_fin").first()
    if not dual_user:
        dual_user = User(
            username="dual_mgr_fin",
            password_hash=hash_password("password123"),
            full_name="Quản Lý Kiêm Tài Chính (UAT)",
            role=UserRole.MGR.value,
            is_active=True,
        )
        db.add(dual_user)
        db.flush()
    existing_dual_roles = {
        r.role for r in db.query(UserRoleAssignment).filter(UserRoleAssignment.user_id == dual_user.id).all()
    }
    for rcode in (UserRole.MGR.value, UserRole.FIN.value):
        if rcode not in existing_dual_roles:
            db.add(UserRoleAssignment(user_id=dual_user.id, role=rcode))

    # 2. Fleet: ensure at least 1 INACTIVE truck
    if not db.query(Truck).filter(Truck.plate_number == "29C-000.99").first():
        db.add(
            Truck(
                plate_number="29C-000.99",
                normalized_plate="29C00099",
                truck_type="Xe tải thùng 5T",
                capacity_kg=5000,
                status=TruckStatus.INACTIVE.value,
                description="Xe đã ngừng hoạt động (UAT)",
            )
        )

    # 3. Customers: add 3 more (total >= 5, including 2 sharing contact phone for duplicate warning)
    sal_user = db.query(User).filter(User.role == UserRole.SAL.value).first()
    mgr_user = db.query(User).filter(User.role == UserRole.MGR.value).first()
    whs_user = db.query(User).filter(User.role == UserRole.WHS.value).first()
    fin_user = db.query(User).filter(User.role == UserRole.FIN.value).first()
    sal_id = sal_user.id if sal_user else None
    sal_name = sal_user.username if sal_user else "sal_user"
    mgr_id = mgr_user.id if mgr_user else None
    mgr_name = mgr_user.username if mgr_user else "mgr_user"
    whs_name = whs_user.username if whs_user else "whs_user"
    fin_id = fin_user.id if fin_user else None
    fin_name = fin_user.username if fin_user else "fin_user"

    uat_customers = [
        ("CUS-UAT-003", CustomerType.BUSINESS.value, "Công ty Logistics Miền Nam", "Trần Quốc Bảo", "0903334455", "bao.tran@miennam.vn", CustomerStatus.ACTIVE.value),
        ("CUS-UAT-004", CustomerType.INDIVIDUAL.value, "Phạm Thị Lan", "Phạm Thị Lan", "0988111222", "lan.pham@example.vn", CustomerStatus.ACTIVE.value),
        ("CUS-UAT-005", CustomerType.BUSINESS.value, "Chi nhánh Phạm Thị Lan", "Phạm Thị Lan", "0988111222", "lan.pham@example.vn", CustomerStatus.ACTIVE.value),
    ]
    for code, ctype, name, cname, phone, email, st in uat_customers:
        if not db.query(Customer).filter(Customer.customer_code == code).first():
            db.add(
                Customer(
                    customer_code=code,
                    customer_type=ctype,
                    name=name,
                    contact_name=cname,
                    phone_raw=phone,
                    phone_normalized=phone,
                    email=email,
                    address="TP. Hồ Chí Minh",
                    status=st,
                    version=1,
                    created_by_user_id=sal_id,
                    updated_by_username=sal_name,
                )
            )
    db.flush()
    cust_main = db.query(Customer).filter(Customer.customer_code == "CUS-DEMO-001").first()
    cust_3 = db.query(Customer).filter(Customer.customer_code == "CUS-UAT-003").first()

    # 4. Requests (>= 12 total, including incomplete CLARIFYING, CLOSED_LOST, and CONFIRMED)
    if db.query(ServiceOrder).filter(ServiceOrder.order_code == "ORD-UAT-001").first():
        db.commit()
        return

    req_specs = [
        ("REQ-UAT-001", "FREIGHT", ServiceRequestStatus.CLARIFYING.value, "Khách thiếu địa chỉ giao"),
        ("REQ-UAT-002", "RENTAL", ServiceRequestStatus.CLOSED_LOST.value, "Khách hủy nhu cầu thuê"),
        ("REQ-UAT-003", "FREIGHT", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-004", "FREIGHT", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-005", "FREIGHT", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-006", "RENTAL", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-007", "RENTAL", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-008", "RENTAL", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-009", "WAREHOUSE", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-010", "WAREHOUSE", ServiceRequestStatus.CONFIRMED.value, None),
        ("REQ-UAT-011", "WAREHOUSE", ServiceRequestStatus.CONFIRMED.value, None),
    ]
    req_map = {}
    for rcode, stype, rstatus, closed_reason in req_specs:
        existing_req = db.query(ServiceRequest).filter(ServiceRequest.request_code == rcode).first()
        if not existing_req:
            existing_req = ServiceRequest(
                request_code=rcode,
                service_type=stype,
                source="INTERNAL",
                status=rstatus,
                customer_name=cust_main.name,
                contact_name=cust_main.contact_name,
                phone_raw=cust_main.phone_raw,
                phone_normalized=cust_main.phone_normalized,
                submission_key=f"SUB-{rcode}",
                service_details_json="{}",
                customer_id=cust_main.id,
                assigned_user_id=sal_id if rstatus != ServiceRequestStatus.CLARIFYING.value else None,
                closed_reason=closed_reason,
            )
            db.add(existing_req)
            db.flush()
        req_map[rcode] = existing_req

    # 5. Quotes (multi-version SUPERSEDED + ACCEPTED, EXPIRED, REJECTED) & 9 ServiceOrders
    # Multi-version quotes on REQ-UAT-003
    q_superseded = Quote(
        quote_code="QUO-UAT-003-V1",
        service_request_id=req_map["REQ-UAT-003"].id,
        customer_id=cust_main.id,
        version_number=1,
        service_type="FREIGHT",
        status=QuoteStatus.SUPERSEDED.value,
        scope_summary="Vận tải tuyến HCM - Bình Dương v1",
        expected_schedule_summary="Trong tuần",
        valid_until=now + timedelta(days=7),
        conditions="Thanh toán sau 7 ngày",
        total_amount_vnd=2_500_000,
        created_by_user_id=sal_id,
        created_by_username=sal_name,
    )
    q_expired = Quote(
        quote_code="QUO-UAT-EXP",
        service_request_id=req_map["REQ-UAT-001"].id,
        customer_id=cust_3.id,
        version_number=1,
        service_type="FREIGHT",
        status=QuoteStatus.SENT.value,
        scope_summary="Báo giá hết hạn UAT",
        expected_schedule_summary="Tháng trước",
        valid_until=now - timedelta(days=5),
        conditions="Hết hiệu lực",
        total_amount_vnd=1_800_000,
        created_by_user_id=sal_id,
        created_by_username=sal_name,
    )
    q_rejected = Quote(
        quote_code="QUO-UAT-REJ",
        service_request_id=req_map["REQ-UAT-002"].id,
        customer_id=cust_3.id,
        version_number=1,
        service_type="RENTAL",
        status=QuoteStatus.REJECTED.value,
        scope_summary="Báo giá bị từ chối UAT",
        expected_schedule_summary="Tháng trước",
        valid_until=now + timedelta(days=3),
        conditions="Khách từ chối giá",
        total_amount_vnd=4_000_000,
        created_by_user_id=sal_id,
        created_by_username=sal_name,
    )
    db.add_all([q_superseded, q_expired, q_rejected])
    db.flush()

    order_defs = [
        # (order_code, req_code, svc_type, status, op_status, amount, collected, due_date)
        ("ORD-UAT-001", "REQ-UAT-003", "FREIGHT", ServiceOrderStatus.CONFIRMED.value, "UNASSIGNED", 2_000_000, 0, today + timedelta(days=7)),              # UNPAID
        ("ORD-UAT-002", "REQ-UAT-004", "FREIGHT", ServiceOrderStatus.IN_PROGRESS.value, "IN_TRANSIT", 4_000_000, 1_500_000, today + timedelta(days=5)),     # PARTIALLY_PAID
        ("ORD-UAT-003", "REQ-UAT-005", "FREIGHT", ServiceOrderStatus.COMPLETED.value, "COMPLETED", 3_000_000, 3_000_000, today + timedelta(days=2)),        # PAID
        ("ORD-UAT-004", "REQ-UAT-006", "RENTAL", ServiceOrderStatus.CONFIRMED.value, "UNASSIGNED", 3_500_000, 0, today - timedelta(days=4)),                # OVERDUE
        ("ORD-UAT-005", "REQ-UAT-007", "RENTAL", ServiceOrderStatus.IN_PROGRESS.value, "HANDED_OVER", 5_000_000, 0, today + timedelta(days=3)),             # REVERSED TX
        ("ORD-UAT-006", "REQ-UAT-008", "RENTAL", ServiceOrderStatus.COMPLETED.value, "COMPLETED", 3_300_000, 1_000_000, today - timedelta(days=1)),         # COMPLETED + remaining > 0 + overdue
        ("ORD-UAT-007", "REQ-UAT-009", "WAREHOUSE", ServiceOrderStatus.CONFIRMED.value, "WAITING_RECEIPT", 2_200_000, 0, today + timedelta(days=10)),
        ("ORD-UAT-008", "REQ-UAT-010", "WAREHOUSE", ServiceOrderStatus.IN_PROGRESS.value, "IN_STORAGE", 4_500_000, 2_000_000, today + timedelta(days=5)),
        ("ORD-UAT-009", "REQ-UAT-011", "WAREHOUSE", ServiceOrderStatus.COMPLETED.value, "COMPLETED", 1_900_000, 1_900_000, today - timedelta(days=2)),
    ]

    orders_by_code = {}
    for idx, (ocode, rcode, stype, ost, opst, amt, col, due) in enumerate(order_defs, start=1):
        q_acc = Quote(
            quote_code=f"QUO-UAT-{idx:03d}",
            service_request_id=req_map[rcode].id,
            customer_id=cust_main.id,
            version_number=2 if rcode == "REQ-UAT-003" else 1,
            service_type=stype,
            status=QuoteStatus.ACCEPTED.value,
            scope_summary=f"Dịch vụ {stype} UAT #{idx}",
            expected_schedule_summary="Theo lịch UAT",
            valid_until=now + timedelta(days=14),
            conditions="Thanh toán chuyển khoản",
            total_amount_vnd=amt,
            created_by_user_id=sal_id,
            created_by_username=sal_name,
        )
        db.add(q_acc)
        db.flush()
        db.add(QuoteLine(quote_id=q_acc.id, line_order=1, description=f"Phí dịch vụ {stype}", unit="Chuyến", quantity=1, unit_price_vnd=amt, line_amount_vnd=amt))

        snap = OrderCustomerSnapshot(
            customer_id=cust_main.id,
            service_request_id=req_map[rcode].id,
            order_code=ocode,
            service_type=stype,
            order_status=ost,
            snapshot_customer_code=cust_main.customer_code,
            snapshot_customer_type=cust_main.customer_type,
            snapshot_customer_name=cust_main.name,
            snapshot_contact_name=cust_main.contact_name,
            snapshot_phone=cust_main.phone_raw,
            snapshot_email=cust_main.email,
            snapshot_address=cust_main.address,
        )
        db.add(snap)
        db.flush()

        ord_obj = ServiceOrder(
            order_code=ocode,
            service_request_id=req_map[rcode].id,
            quote_id=q_acc.id,
            customer_id=cust_main.id,
            customer_snapshot_id=snap.id,
            service_type=stype,
            status=ost,
            operational_status=opst,
            locked_quote_code=q_acc.quote_code,
            locked_quote_version=q_acc.version_number,
            locked_amount_vnd=amt,
            collected_amount_vnd=col,
            payment_due_date=due,
            scope_summary=q_acc.scope_summary,
            committed_schedule_summary="Theo hợp đồng UAT",
            conditions="Điều kiện chuẩn",
            service_snapshot_json="{}",
            confirmed_by_user_id=sal_id,
            confirmed_by_username=sal_name,
            confirmed_at=now - timedelta(days=2),
        )
        db.add(ord_obj)
        db.flush()
        db.add(
            ServiceOrderAuditLog(
                service_order_id=ord_obj.id,
                action=ServiceOrderAuditAction.CREATED_CONFIRMED.value,
                previous_status=None,
                new_status=ost,
                actor_user_id=sal_id,
                actor_username=sal_name,
                change_summary=f"Khởi tạo đơn UAT {ocode}",
            )
        )
        orders_by_code[ocode] = ord_obj

    # Sample RentalRecord linked to ORD-UAT-005
    truck_1 = db.query(Truck).filter(Truck.status == TruckStatus.ACTIVE.value).first()
    if truck_1 and not db.query(RentalRecord).filter(RentalRecord.rental_code == "RNT-UAT-001").first():
        rnt = RentalRecord(
            rental_code="RNT-UAT-001",
            customer_id=cust_main.id,
            status=RentalStatus.HANDED_OVER.value,
            desired_vehicle_type="Xe tải thùng 5T",
            expected_start_time=now - timedelta(days=2),
            expected_end_time=now - timedelta(hours=3),
            rental_purpose="Chở hàng nội thành UAT",
            recipient_name="Nguyễn Văn Thuê",
            recipient_phone="0905556677",
            assigned_truck_id=truck_1.id,
            reserved_start_time=now - timedelta(days=2),
            reserved_end_time=now - timedelta(hours=3),
            actual_handover_at=now - timedelta(days=2),
        )
        db.add(rnt)
        db.flush()
        orders_by_code["ORD-UAT-005"].linked_rental_id = rnt.id

    # 6. Warehouse: 3 lots (2 lines different units + multi-inbound + partial outbound + adjustment; active lot; zero-stock waiting completion)
    lot1 = WarehouseLot(
        lot_code="LOT-UAT-001",
        customer_id=cust_main.id,
        status=WarehouseLotStatus.IN_STORAGE.value,
        cargo_description="Lô UAT 2 dòng khác đơn vị + nhập nhiều lần + xuất 1 phần + điều chỉnh",
        expected_inbound_time=now - timedelta(days=3),
        expected_outbound_time=now + timedelta(days=4),
        contact_name=cust_main.contact_name,
        contact_phone=cust_main.phone_raw,
        first_inbound_at=now - timedelta(days=3),
    )
    lot2 = WarehouseLot(
        lot_code="LOT-UAT-002",
        customer_id=cust_3.id,
        status=WarehouseLotStatus.IN_STORAGE.value,
        cargo_description="Lô UAT đang lưu kho",
        expected_inbound_time=now - timedelta(days=1),
        expected_outbound_time=now + timedelta(days=5),
        contact_name=cust_3.contact_name,
        contact_phone=cust_3.phone_raw,
        first_inbound_at=now - timedelta(days=1),
    )
    lot3 = WarehouseLot(
        lot_code="LOT-UAT-003",
        customer_id=cust_main.id,
        status=WarehouseLotStatus.IN_STORAGE.value,
        cargo_description="Lô UAT tồn 0 chờ nhân viên kho xác nhận kết thúc",
        expected_inbound_time=now - timedelta(days=5),
        expected_outbound_time=now - timedelta(days=1),
        contact_name=cust_main.contact_name,
        contact_phone=cust_main.phone_raw,
        first_inbound_at=now - timedelta(days=5),
    )
    db.add_all([lot1, lot2, lot3])
    db.flush()

    l1_a = WarehouseLotLine(
        warehouse_lot_id=lot1.id,
        item_code="SKU-THUNG",
        item_description="Nước đóng chai",
        counting_unit="THUNG",
        planned_quantity=100,
        current_stock_quantity=68,
        total_received_quantity=100,
        total_issued_quantity=30,
        has_transactions=True,
    )
    l1_b = WarehouseLotLine(
        warehouse_lot_id=lot1.id,
        item_code="SKU-PALLET",
        item_description="Linh kiện điện tử",
        counting_unit="PALLET",
        planned_quantity=10,
        current_stock_quantity=10,
        total_received_quantity=10,
        total_issued_quantity=0,
        has_transactions=True,
    )
    l2_a = WarehouseLotLine(
        warehouse_lot_id=lot2.id,
        item_code="SKU-KIEN",
        item_description="Vật tư đóng gói",
        counting_unit="KIEN",
        planned_quantity=50,
        current_stock_quantity=50,
        total_received_quantity=50,
        total_issued_quantity=0,
        has_transactions=True,
    )
    l3_a = WarehouseLotLine(
        warehouse_lot_id=lot3.id,
        item_code="SKU-ZERO",
        item_description="Hàng đã xuất hết chờ đóng lô",
        counting_unit="THUNG",
        planned_quantity=20,
        current_stock_quantity=0,
        total_received_quantity=20,
        total_issued_quantity=20,
        has_transactions=True,
    )
    db.add_all([l1_a, l1_b, l2_a, l3_a])
    db.flush()

    # 2 POSTED inbounds on LOT-UAT-001 (60 + 40)
    inb1 = WarehouseInboundReceipt(
        receipt_code="INB-UAT-001",
        warehouse_lot_id=lot1.id,
        status=InboundReceiptStatus.POSTED.value,
        received_at=now - timedelta(days=3),
        handover_person="Tài xế A",
        cargo_condition="Nguyên vẹn",
        created_by_username=whs_name,
        confirmed_by_username=whs_name,
        confirmed_at=now - timedelta(days=3),
    )
    inb2 = WarehouseInboundReceipt(
        receipt_code="INB-UAT-002",
        warehouse_lot_id=lot1.id,
        status=InboundReceiptStatus.POSTED.value,
        received_at=now - timedelta(days=2),
        handover_person="Tài xế B",
        cargo_condition="Nguyên vẹn",
        created_by_username=whs_name,
        confirmed_by_username=whs_name,
        confirmed_at=now - timedelta(days=2),
    )
    out1 = WarehouseOutboundReceipt(
        receipt_code="OUT-UAT-001",
        warehouse_lot_id=lot1.id,
        status=OutboundReceiptStatus.POSTED.value,
        issued_at=now - timedelta(days=1),
        recipient_name="Tài xế Giao",
        destination_unit="Kho Miền Tây",
        created_by_username=whs_name,
        confirmed_by_username=whs_name,
        confirmed_at=now - timedelta(days=1),
    )
    db.add_all([inb1, inb2, out1])
    db.flush()
    inb2_line = WarehouseInboundReceiptLine(
        inbound_receipt_id=inb2.id,
        warehouse_lot_line_id=l1_a.id,
        item_code_snapshot="SKU-THUNG",
        item_description_snapshot="Nước đóng chai",
        counting_unit_snapshot="THUNG",
        planned_quantity_snapshot=100,
        received_quantity=40,
    )
    db.add_all([
        WarehouseInboundReceiptLine(
            inbound_receipt_id=inb1.id,
            warehouse_lot_line_id=l1_a.id,
            item_code_snapshot="SKU-THUNG",
            item_description_snapshot="Nước đóng chai",
            counting_unit_snapshot="THUNG",
            planned_quantity_snapshot=100,
            received_quantity=60,
        ),
        inb2_line,
        WarehouseOutboundReceiptLine(
            outbound_receipt_id=out1.id,
            warehouse_lot_line_id=l1_a.id,
            item_code_snapshot="SKU-THUNG",
            item_description_snapshot="Nước đóng chai",
            counting_unit_snapshot="THUNG",
            issued_quantity=30,
        ),
    ])
    db.flush()
    db.add(
        WarehouseAdjustmentReceipt(
            adjustment_code="ADJ-UAT-001",
            warehouse_lot_id=lot1.id,
            adjustment_type=AdjustmentType.INBOUND_DECREASE.value,
            source_inbound_receipt_id=inb2.id,
            source_inbound_line_id=inb2_line.id,
            warehouse_lot_line_id=l1_a.id,
            item_code_snapshot="SKU-THUNG",
            item_description_snapshot="Nước đóng chai",
            counting_unit_snapshot="THUNG",
            adjustment_quantity=2,
            reason="Hao hụt kiểm kê UAT",
            status=AdjustmentStatus.POSTED.value,
            requested_at=now - timedelta(hours=12),
            requested_by_username=whs_name,
            decided_by_user_id=mgr_id,
            decided_by_username=mgr_name,
            decided_at=now - timedelta(hours=10),
        )
    )

    # 7. Payments: partial, full, reversed + reversal, completed-but-unpaid
    tx_partial = PaymentTransaction(
        transaction_code="PAY-UAT-001",
        service_order_id=orders_by_code["ORD-UAT-002"].id,
        transaction_type=PaymentTransactionType.COLLECTION.value,
        status=PaymentTransactionStatus.POSTED.value,
        amount_vnd=1_500_000,
        actual_paid_at=now - timedelta(days=1),
        recorded_at=now - timedelta(days=1),
        payment_method=PaymentMethod.BANK_TRANSFER.value,
        reference_code="FT-UAT-001",
        recorded_by_user_id=fin_id,
        recorded_by_username=fin_name,
    )
    tx_full = PaymentTransaction(
        transaction_code="PAY-UAT-002",
        service_order_id=orders_by_code["ORD-UAT-003"].id,
        transaction_type=PaymentTransactionType.COLLECTION.value,
        status=PaymentTransactionStatus.POSTED.value,
        amount_vnd=3_000_000,
        actual_paid_at=now - timedelta(days=1),
        recorded_at=now - timedelta(days=1),
        payment_method=PaymentMethod.BANK_TRANSFER.value,
        reference_code="FT-UAT-002",
        recorded_by_user_id=fin_id,
        recorded_by_username=fin_name,
    )
    tx_rev_orig = PaymentTransaction(
        transaction_code="PAY-UAT-003",
        service_order_id=orders_by_code["ORD-UAT-005"].id,
        transaction_type=PaymentTransactionType.COLLECTION.value,
        status=PaymentTransactionStatus.REVERSED.value,
        amount_vnd=2_000_000,
        actual_paid_at=now - timedelta(days=2),
        recorded_at=now - timedelta(days=2),
        payment_method=PaymentMethod.CASH.value,
        reference_code="PT-UAT-003",
        recorded_by_user_id=fin_id,
        recorded_by_username=fin_name,
        reversed_by_transaction_code="REV-UAT-003",
    )
    db.add_all([tx_partial, tx_full, tx_rev_orig])
    db.flush()
    tx_reversal = PaymentTransaction(
        transaction_code="REV-UAT-003",
        service_order_id=orders_by_code["ORD-UAT-005"].id,
        transaction_type=PaymentTransactionType.REVERSAL.value,
        status=PaymentTransactionStatus.POSTED.value,
        amount_vnd=2_000_000,
        actual_paid_at=now - timedelta(days=1),
        recorded_at=now - timedelta(days=1),
        payment_method=PaymentMethod.CASH.value,
        reference_code="PT-UAT-003-REV",
        recorded_by_user_id=fin_id,
        recorded_by_username=fin_name,
        reversed_transaction_id=tx_rev_orig.id,
        reversed_transaction_code="PAY-UAT-003",
        reversal_reason="Nhập nhầm đơn hàng UAT",
    )
    tx_comp_partial = PaymentTransaction(
        transaction_code="PAY-UAT-004",
        service_order_id=orders_by_code["ORD-UAT-006"].id,
        transaction_type=PaymentTransactionType.COLLECTION.value,
        status=PaymentTransactionStatus.POSTED.value,
        amount_vnd=1_000_000,
        actual_paid_at=now - timedelta(days=1),
        recorded_at=now - timedelta(days=1),
        payment_method=PaymentMethod.BANK_TRANSFER.value,
        reference_code="FT-UAT-004",
        recorded_by_user_id=fin_id,
        recorded_by_username=fin_name,
    )
    db.add_all([tx_reversal, tx_comp_partial])

    db.commit()
    logger.info("Full UAT acceptance dataset seeded (08_Acceptance_and_Traceability.pdf Section 2).")


