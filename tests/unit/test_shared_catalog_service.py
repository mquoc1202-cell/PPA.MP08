import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import ConflictError
from src.models.service_request import RequestLotLine, ServiceRequest
from src.schemas.shared_catalog import (
    CatalogItemCreateRequest,
    CatalogItemStatusRequest,
    CatalogItemUpdateRequest,
    FacilityConfigUpdateRequest,
)
from src.services.shared_catalog_service import SharedCatalogService


def test_shared_catalog_crud_service_lock_and_used_unit_guard(db_session: Session, seed_test_users):
    adm = seed_test_users["adm"]
    svc = SharedCatalogService(db_session)

    # 3 service types are seeded ACTIVE & locked
    service_types = svc.list_items(category="SERVICE_TYPE")
    assert len(service_types) == 3
    assert all(s.status == "ACTIVE" and s.is_system_locked for s in service_types)

    # Cannot deactivate a system-locked SERVICE_TYPE
    with pytest.raises(ConflictError):
        svc.change_status(
            service_types[0].id,
            CatalogItemStatusRequest(status="INACTIVE", reason="Thử tắt dịch vụ"),
            actor_user_id=adm.id,
        )

    # Create VEHICLE_TYPE and reject duplicate normalized code
    vt = svc.create_item(
        CatalogItemCreateRequest(category="VEHICLE_TYPE", code="  xe_2_5t ", name="Xe tải 2.5T"),
        actor_user_id=adm.id,
    )
    assert vt.code == "XE_2_5T"
    with pytest.raises(ConflictError):
        svc.create_item(
            CatalogItemCreateRequest(category="VEHICLE_TYPE", code="XE_2_5T", name="Trùng mã"),
            actor_user_id=adm.id,
        )

    # Create CARGO_UNIT, attach to RequestLotLine, then verify renaming is blocked
    cu = svc.create_item(
        CatalogItemCreateRequest(category="CARGO_UNIT", code="CUON", name="Cuộn"),
        actor_user_id=adm.id,
    )
    req_row = ServiceRequest(
        request_code="REQ-CAT-01",
        service_type="WAREHOUSE",
        source="INTERNAL",
        customer_name="Khách A",
        contact_name="Khách A",
        phone_raw="0901112233",
        phone_normalized="0901112233",
        submission_key="KEY-CAT-01",
        service_details_json="{}",
        status="NEW",
    )
    db_session.add(req_row)
    db_session.flush()
    db_session.add(
        RequestLotLine(
            service_request_id=req_row.id,
            item_description="Thép cuộn",
            counting_unit="CUON",
            quantity=5,
        )
    )
    db_session.commit()

    with pytest.raises(ConflictError):
        svc.update_item(
            cu.id,
            CatalogItemUpdateRequest(name="Pallet gỗ"),
            actor_user_id=adm.id,
        )

    # Deactivating CARGO_UNIT is allowed (BR-16) and hides it from ACTIVE filter
    deactivated = svc.change_status(
        cu.id,
        CatalogItemStatusRequest(status="INACTIVE", reason="Ngừng dùng đơn vị cũ"),
        actor_user_id=adm.id,
    )
    assert deactivated.status == "INACTIVE"
    active_units = svc.list_items(category="CARGO_UNIT", status="ACTIVE")
    assert all(u.code != "CUON" for u in active_units)

    # Facility config update + BR-17 audit
    cfg = svc.update_facility_config(
        FacilityConfigUpdateRequest(
            facility_name="Kho Trung Chuyển Mới",
            address="123 Quốc lộ 1A",
            contact_phone="+84 909 888 777",
        ),
        actor_user_id=adm.id,
    )
    assert cfg.facility_name == "Kho Trung Chuyển Mới"
    assert cfg.contact_phone == "+84909888777"
    assert len(svc.list_audit_logs()) >= 3
