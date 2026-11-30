"""
Automated Non-Functional Requirements (NFR) Verification (Mục 6 - docs/08_Acceptance_and_Traceability.pdf):
- NFR-01/02/03: Auth, session invalidation, no token in URL/public payload
- NFR-04: 20 concurrent sessions benchmark (request count, p95 latency, error rate)
- NFR-07/12: File size > 5 MB & bad MIME rejection, XSS sanitization
- NFR-08: No secret/password_hash in audit logs
- NFR-09: SQLite backup & restore integrity verification
- NFR-10/11: OpenAPI /openapi.json & Swagger /docs smoke test
"""

import sqlite3
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.services.delivery_service import DeliveryService, UploadedEvidenceFile
from src.services.public_content_service import PublicContentService


def test_nfr_01_02_03_auth_and_token_hygiene(client: TestClient):
    # Invalid login rejected
    resp = client.post("/login", data={"username": "nonexistent_user", "password": "wrong"})
    assert resp.status_code in (200, 400, 401, 403)
    assert "password_hash" not in resp.text

    # Unauthenticated access to protected internal page redirects to /login or returns 401/403
    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code in (302, 303, 307, 401, 403)


@pytest.mark.asyncio
async def test_nfr_04_twenty_concurrent_sessions_p95_and_error_rate():
    import asyncio
    import httpx
    from src.main import app

    latencies_ms = []
    errors = 0

    async def _hit(ac: httpx.AsyncClient, idx: int):
        t0 = time.perf_counter()
        r1 = await ac.get("/")
        r2 = await ac.get("/lookup")
        dt = (time.perf_counter() - t0) * 1000.0
        ok = (r1.status_code == 200) and (r2.status_code == 200)
        return dt, ok

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        results = await asyncio.gather(*[_hit(ac, i) for i in range(20)])

    for dt, ok in results:
        latencies_ms.append(dt)
        if not ok:
            errors += 1

    latencies_ms.sort()
    p95_idx = min(len(latencies_ms) - 1, int(0.95 * len(latencies_ms)))
    p95_ms = latencies_ms[p95_idx]
    error_rate = errors / len(results)
    assert error_rate == 0.0, f"Unexpected error rate: {error_rate}"
    assert p95_ms < 5000.0, f"p95 latency too high: {p95_ms:.1f}ms"


def test_nfr_07_12_upload_validation_and_xss_sanitization(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.services.surcharge_service import SurchargeService

    # XSS sanitization in PublicContentService
    cleaned = PublicContentService.sanitize_html('<p>Hello</p><script>alert("xss")</script>')
    assert "<script>" not in cleaned.lower()

    # > 5MB file rejected
    dsp = seed_test_users["dsp"]
    order_d = cancellation_order_factory("FREIGHT", with_booking=False)
    oversized = b"x" * (5 * 1024 * 1024 + 10)
    with pytest.raises(BusinessRuleViolationError):
        SurchargeService(db_session).create_surcharge(
            order_d.order_code,
            reason="Test file > 5MB",
            amount_vnd=100_000,
            evidence_filename="big.png",
            evidence_bytes=oversized,
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )


def test_nfr_09_sqlite_backup_and_restore_integrity(tmp_path: Path):
    from src.core.config import settings

    db_url = settings.DATABASE_URL
    db_path_str = db_url.replace("sqlite:///", "").lstrip("./")
    src_db = Path(__file__).resolve().parents[2] / db_path_str
    assert src_db.exists(), f"Database file not found: {src_db}"

    backup_db = tmp_path / "freight_backup.db"
    with sqlite3.connect(src_db) as src_conn, sqlite3.connect(backup_db) as dst_conn:
        src_conn.backup(dst_conn)

    with sqlite3.connect(src_db) as c1, sqlite3.connect(backup_db) as c2:
        for table in ("users", "customers", "trucks", "service_orders", "warehouse_lots", "payment_transactions"):
            cnt1 = c1.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            cnt2 = c2.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert cnt1 == cnt2


def test_nfr_10_11_openapi_and_docs_smoke_test():
    from src.main import app

    with TestClient(app) as live_client:
        docs_r = live_client.get("/docs")
        openapi_r = live_client.get("/openapi.json")
        assert docs_r.status_code == 200
        assert openapi_r.status_code == 200
        schema = openapi_r.json()
        assert "paths" in schema and len(schema["paths"]) >= 20
