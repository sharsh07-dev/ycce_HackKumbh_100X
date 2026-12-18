"""End-to-End & RBAC Acceptance Tests for JalSankat Response OS (Real-Time Drought Relief Platform)."""

from __future__ import annotations

import os
import sys
import tempfile

# Ensure macOS OpenMP safety before FastAPI/OR-Tools imports
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DEMO_QUICK_LOGIN", "true")

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Isolated temporary SQLite DB for E2E test run
_TMP_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMP_DB.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB.name}"

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.seed import seed_core_entities  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
import app.models  # noqa: F401, E402
from app.services.jalsankat import ensure_jalsankat_demo_seeded  # noqa: E402


@pytest.fixture(scope="module")
def client():
    engine = create_engine(f"sqlite:///{_TMP_DB.name}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    with TestingSession() as db:
        seed_core_entities(db)
        ensure_jalsankat_demo_seeded(db)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(fastapi_app)
    finally:
        fastapi_app.dependency_overrides.pop(get_db, None)
        if os.path.exists(_TMP_DB.name):
            os.remove(_TMP_DB.name)


def _auth_header(client: TestClient, username: str) -> dict:
    r = client.post("/api/v1/auth/dev-quick-login", json={"username": username})
    assert r.status_code == 200, f"Login failed for {username}: {r.text}"
    tok = r.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_01_demo_seeded_and_rbac_roles(client: TestClient):
    adm = _auth_header(client, "district_admin")
    cit = _auth_header(client, "citizen_farmer")
    tnk = _auth_header(client, "tanker_op")
    wro = _auth_header(client, "water_officer")

    assert client.get("/api/jalsankat/auth/me", headers=adm).json()["role"] == "district_administrator"
    assert client.get("/api/jalsankat/auth/me", headers=wro).json()["role"] == "water_resource_officer"
    assert client.get("/api/jalsankat/auth/me", headers=tnk).json()["role"] == "tanker_operator"
    assert client.get("/api/jalsankat/auth/me", headers=cit).json()["role"] == "citizen_farmer"

    # Negative RBAC checks: citizen & tanker operator cannot approve allocations or reset demo data
    assert client.post("/api/jalsankat/demo/reset", headers=cit).status_code == 403
    assert client.post("/api/jalsankat/allocations/optimize", json={"district_name": "Yavatmal"}, headers=tnk).status_code == 403
    assert client.get("/api/jalsankat/field-tasks", headers=cit).status_code == 403


def test_02_full_operational_workflow_complaint_to_verified_water_balance(client: TestClient):
    cit = _auth_header(client, "citizen_farmer")
    adm = _auth_header(client, "district_admin")
    off = _auth_header(client, "officer")
    wro = _auth_header(client, "water_officer")
    tnk = _auth_header(client, "tanker_op")

    # Reset demo to clean deterministic initial baseline
    res_rst = client.post("/api/jalsankat/demo/reset", headers=adm)
    assert res_rst.status_code == 200

    villages = client.get("/api/jalsankat/villages", headers=adm).json()["items"]
    assert len(villages) == 5
    target_v = next(v for v in villages if v["name"] == "Kelapur Umri")
    initial_deficit = target_v["demand"]["water_deficit_l"]
    initial_supply = target_v["demand"]["verified_available_supply_l"]

    # 1. Citizen submits shortage complaint
    rep_resp = client.post(
        "/api/jalsankat/reports",
        json={
            "reporter_name": "Suresh Kale",
            "reporter_phone": "9811223344",
            "village_id": target_v["id"],
            "village_name": target_v["name"],
            "district_name": "Yavatmal",
            "latitude": target_v["latitude"],
            "longitude": target_v["longitude"],
            "category": "drinking_shortage",
            "affected_households": 95,
            "estimated_requirement_l": 18000,
            "description": "Primary handpump dry in Kelapur Dalit Basti, urgent tanker needed.",
        },
        headers=cit,
    )
    assert rep_resp.status_code == 201
    rep_data = rep_resp.json()
    assert rep_data["status"] == "SUBMITTED"
    assert rep_data["duplicate_of_id"] is None

    # Duplicate report check within 24h at same location & category
    dup_resp = client.post(
        "/api/jalsankat/reports",
        json={
            "reporter_name": "Neighbor User",
            "reporter_phone": "9811223399",
            "village_id": target_v["id"],
            "village_name": target_v["name"],
            "district_name": "Yavatmal",
            "latitude": target_v["latitude"],
            "longitude": target_v["longitude"],
            "category": "drinking_shortage",
            "affected_households": 30,
            "estimated_requirement_l": 8000,
            "description": "Repeat report for same basti.",
        },
        headers=cit,
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["duplicate_of_id"] == rep_data["id"]

    # Rejection without reason must fail (400)
    bad_rej = client.patch(
        f"/api/jalsankat/reports/{rep_data['id']}/status",
        json={"status": "REJECTED", "rejection_reason": ""},
        headers=adm,
    )
    assert bad_rej.status_code == 400

    # 2. Admin reviews & assigns field officer -> auto-creates field verification task
    off_user = client.get("/api/jalsankat/auth/me", headers=off).json()
    assign_resp = client.patch(
        f"/api/jalsankat/reports/{rep_data['id']}/status",
        json={"status": "ASSIGNED", "assigned_officer_id": off_user["id"]},
        headers=adm,
    )
    assert assign_resp.status_code == 200
    tasks = client.get("/api/jalsankat/field-tasks", headers=off).json()["items"]
    linked_task = next(t for t in tasks if t["report_id"] == rep_data["id"])

    # 3. Field officer submits inspection findings & completes task
    comp_resp = client.post(
        f"/api/jalsankat/field-tasks/{linked_task['id']}/reports",
        json={
            "observations": "Confirmed handpump dry; borewell yield zero. Approved emergency tanker dispatch.",
            "gps_lat": target_v["latitude"],
            "gps_lon": target_v["longitude"],
            "is_emergency": True,
        },
        headers=off,
    )
    assert comp_resp.status_code == 201
    assert comp_resp.json()["status"] == "COMPLETED"

    # 4. Water Resource Officer registers an available potable filling well
    src_resp = client.post(
        "/api/jalsankat/water-sources",
        json={
            "name": "Kelapur Backup Regional Reservoir Tap",
            "source_type": "filling_station",
            "village_id": target_v["id"],
            "district_name": "Yavatmal",
            "taluka_name": "Kelapur",
            "latitude": 20.025,
            "longitude": 78.69,
            "total_capacity_l": 100000,
            "available_volume_l": 60000,
            "sustainable_limit_l_day": 45000,
            "water_quality_status": "POTABLE",
            "operational_status": "AVAILABLE",
            "verification_status": "VERIFIED",
        },
        headers=wro,
    )
    assert src_resp.status_code == 201
    assert src_resp.json()["eligible_for_drinking_allocation"] is True

    # Ensure unverified / damaged / dry sources are never marked eligible
    all_srcs = client.get("/api/jalsankat/water-sources", headers=wro).json()["items"]
    for s in all_srcs:
        if s["operational_status"] in ("DRY", "DAMAGED", "UNVERIFIED"):
            assert s["eligible_for_drinking_allocation"] is False

    # 5. Google OR-Tools optimizes district allocation
    opt_resp = client.post(
        "/api/jalsankat/allocations/optimize",
        json={"district_name": "Yavatmal"},
        headers=adm,
    )
    assert opt_resp.status_code == 200
    plan = opt_resp.json()
    assert plan["status"] == "DRAFT"
    assert plan["total_allocated_l"] > 0
    assert len(plan["items"]) >= 1

    # 6. Tanker dispatch before plan approval must be blocked (400)
    tankers = client.get("/api/jalsankat/tankers", headers=adm).json()["items"]
    tanker_1 = next(t for t in tankers if t["capacity_l"] == 10000)
    elig_src = next(s for s in all_srcs if s["eligible_for_drinking_allocation"])

    blocked_dispatch = client.post(
        "/api/jalsankat/tanker-trips",
        json={
            "allocation_id": plan["id"],
            "tanker_id": tanker_1["id"],
            "source_id": elig_src["id"],
            "village_id": target_v["id"],
            "planned_quantity_l": 10000,
        },
        headers=adm,
    )
    assert blocked_dispatch.status_code == 400

    # Tanker dispatch exceeding physical capacity must fail (400)
    app_resp = client.post(f"/api/jalsankat/allocations/{plan['id']}/approve", headers=adm)
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"

    over_cap = client.post(
        "/api/jalsankat/tanker-trips",
        json={
            "allocation_id": plan["id"],
            "tanker_id": tanker_1["id"],
            "source_id": elig_src["id"],
            "village_id": target_v["id"],
            "planned_quantity_l": 15000,  # exceeds 10,000 L tanker
        },
        headers=adm,
    )
    assert over_cap.status_code == 400

    # 7. Admin dispatches valid trip -> Tanker operator loads & delivers -> Officer verifies
    trip_resp = client.post(
        "/api/jalsankat/tanker-trips",
        json={
            "allocation_id": plan["id"],
            "tanker_id": tanker_1["id"],
            "source_id": elig_src["id"],
            "village_id": target_v["id"],
            "planned_quantity_l": 10000,
        },
        headers=adm,
    )
    assert trip_resp.status_code == 201
    trip_id = trip_resp.json()["id"]

    assert client.patch(
        f"/api/jalsankat/tanker-trips/{trip_id}/status",
        json={"status": "LOADING", "loaded_quantity_l": 10000},
        headers=tnk,
    ).status_code == 200

    assert client.patch(
        f"/api/jalsankat/tanker-trips/{trip_id}/status",
        json={"status": "DELIVERED", "delivered_quantity_l": 9200, "gps_lat": target_v["latitude"], "gps_lon": target_v["longitude"]},
        headers=tnk,
    ).status_code == 200

    # 8. Field Officer verifies delivery -> triggers >5% mismatch flag AND atomically updates village water balance!
    ver_resp = client.post(
        f"/api/jalsankat/tanker-trips/{trip_id}/verify",
        json={
            "verified_quantity_l": 9200,
            "gps_lat": target_v["latitude"],
            "gps_lon": target_v["longitude"],
            "remarks": "Verified 9,200L delivered (800L loss flagged)",
        },
        headers=off,
    )
    assert ver_resp.status_code == 200
    ver_data = ver_resp.json()
    assert ver_data["status"] == "VERIFIED"
    assert ver_data["quantity_mismatch_flag"] is True

    # 9. Verify Village balance & Dashboard KPI updated strictly in DB
    updated_demand = client.get(f"/api/jalsankat/villages/{target_v['id']}/demand", headers=adm).json()
    assert updated_demand["verified_available_supply_l"] == initial_supply + 9200.0
    assert updated_demand["water_deficit_l"] == initial_deficit - 9200.0

    summary = client.get("/api/jalsankat/dashboard/summary", headers=adm).json()
    assert summary["total_litres_delivered"] >= 9200.0
    assert summary["completed_field_tasks"] >= 1

    # 10. Restoration verification gate: cannot record recovered capacity before VERIFIED
    rests = client.get("/api/jalsankat/restoration-projects", headers=wro).json()["items"]
    rp_id = rests[0]["id"]
    bad_rst = client.patch(
        f"/api/jalsankat/restoration-projects/{rp_id}",
        json={"status": "IN_PROGRESS", "verified_recovered_capacity_l": 120000},
        headers=wro,
    )
    assert bad_rst.status_code == 400

    ok_rst = client.patch(
        f"/api/jalsankat/restoration-projects/{rp_id}",
        json={"status": "VERIFIED", "progress_pct": 100, "verified_recovered_capacity_l": 120000},
        headers=wro,
    )
    assert ok_rst.status_code == 200
    assert ok_rst.json()["verified_recovered_capacity_l"] == 120000.0

    # 11. Exports (CSV & PDF) + Audit Log verification
    csv_r = client.get("/api/jalsankat/exports/report.csv", headers=adm)
    assert csv_r.status_code == 200
    assert b"Kelapur Umri" in csv_r.content

    pdf_r = client.get("/api/jalsankat/exports/report.pdf", headers=adm)
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF")

    impact = client.get("/api/jalsankat/dashboard/impact", headers=adm).json()
    actions = {a["action"] for a in impact["audit_logs"]}
    assert "TANKER_DELIVERY_VERIFIED" in actions
    assert "ALLOCATION_PLAN_APPROVED" in actions
