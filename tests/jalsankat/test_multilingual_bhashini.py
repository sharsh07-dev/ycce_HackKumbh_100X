"""Automated Multilingual Coverage Audit & BHASHINI End-to-End Acceptance Tests (Sections 16 & 17)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DEMO_QUICK_LOGIN", "true")

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
LOCALES_DIR = ROOT_DIR / "frontend" / "src" / "i18n" / "locales"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMP_DB.close()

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

EXPECTED_22_CODES = [
    "en", "hi", "mr", "bn", "gu", "ta", "te", "kn", "ml", "pa", "or",
    "as", "ur", "sa", "ks", "kok", "mni", "brx", "sat", "sd", "doi", "mai",
]


def _flatten_keys(d: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in d.items():
        full = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(_flatten_keys(v, full))
        else:
            out[full] = str(v)
    return out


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


def _auth(client: TestClient, username: str) -> dict:
    r = client.post("/api/v1/auth/dev-quick-login", json={"username": username})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_translation_coverage_across_all_22_languages():
    en_data = json.loads((LOCALES_DIR / "en" / "translation.json").read_text(encoding="utf-8"))
    en_flat = _flatten_keys(en_data)
    assert len(en_flat) >= 140

    # Verify all 21 required namespaces exist in master en locale
    for ns in [
        "common", "navigation", "authentication", "dashboard", "citizens", "complaints",
        "villages", "waterSources", "demand", "allocation", "tankers", "fieldOfficers",
        "restoration", "notifications", "reports", "settings", "validation", "errors",
        "accessibility", "voice", "aiRecommendations",
    ]:
        assert ns in en_data, f"Missing namespace {ns}"

    coverage_report = {}
    for code in EXPECTED_22_CODES:
        p = LOCALES_DIR / code / "translation.json"
        assert p.exists(), f"Locale file missing for {code}"
        data = json.loads(p.read_text(encoding="utf-8"))
        flat = _flatten_keys(data)
        present = sum(1 for k in en_flat if flat.get(k, "").strip())
        pct = round((present / len(en_flat)) * 100.0, 1)
        coverage_report[code] = {"keys_translated": present, "total_keys": len(en_flat), "coverage_pct": pct}
        if code in ("en", "mr", "hi", "ur"):
            missing = [k for k in en_flat if not flat.get(k, "").strip()]
            assert not missing, f"Full-tier language {code} missing keys: {missing}"
            assert pct == 100.0

    # Verify JalSankat TSX files only call defined en translation keys
    tsx_dir = ROOT_DIR / "frontend" / "src" / "features" / "jalsankat"
    for tsx in tsx_dir.glob("*.tsx"):
        txt = tsx.read_text(encoding="utf-8")
        for match in re.findall(r"""\bt\(\s*['"]([a-zA-Z0-9_]+\.[a-zA-Z0-9_.]+)['"]""", txt):
            # dynamic prefix strings like 'complaints.categories.' checked structurally
            if match.endswith("."):
                continue
            assert match in en_flat, f"Undefined translation key '{match}' referenced in {tsx.name}"

    assert len(coverage_report) == 22


def test_22_languages_api_and_multilingual_workflow_acceptance(client: TestClient):
    adm = _auth(client, "district_admin")
    cit = _auth(client, "citizen_farmer")
    off = _auth(client, "officer")

    langs_resp = client.get("/api/jalsankat/languages")
    assert langs_resp.status_code == 200
    langs = langs_resp.json()["languages"]
    codes = {l["code"] for l in langs}
    for req_code in EXPECTED_22_CODES:
        assert req_code in codes

    # Google Translate primary NMT is active across 20 supported languages (e.g. Gujarati),
    # while Bodo (brx) without BHASHINI credentials reports PROVIDER_NOT_CONFIGURED honestly
    bhashini_st = langs_resp.json()["bhashini_status"]
    assert bhashini_st["provider"] == "GOOGLE_TRANSLATE_PRIMARY"
    assert bhashini_st["configured"] is True

    from app.services.jalsankat import bhashini as bhashini_mod

    orig_fn = bhashini_mod._try_google_translate
    bhashini_mod._try_google_translate = lambda txt, s, t: ("કટોકટી પીવાના પાણીની ચેતવણી", None) if t == "gu" else orig_fn(txt, s, t)
    try:
        gu_tr = client.post(
            "/api/jalsankat/bhashini/translate",
            json={"text": "Emergency drinking water supply alert", "source_language": "en", "target_language": "gu"},
            headers=adm,
        ).json()
        assert gu_tr["provider"] == "google_translate"
        assert gu_tr["translated_text"] == "કટોકટી પીવાના પાણીની ચેતવણી"

        # Second identical call hits PostgreSQL/SQLite cache cleanly without repeat call
        gu_cached = client.post(
            "/api/jalsankat/bhashini/translate",
            json={"text": "Emergency drinking water supply alert", "source_language": "en", "target_language": "gu"},
            headers=adm,
        ).json()
        assert gu_cached["cached"] is True

        # Unsupported language pair without BHASHINI credentials returns honest status
        brx_tr = client.post(
            "/api/jalsankat/bhashini/translate",
            json={"text": "Uncached Bodo string xyz123", "source_language": "en", "target_language": "brx"},
            headers=adm,
        ).json()
        assert brx_tr["provider"] == "unavailable"
        assert "UNSUPPORTED_BY_GOOGLE" in brx_tr["status"] or brx_tr["status"] == "PROVIDER_NOT_CONFIGURED"
    finally:
        bhashini_mod._try_google_translate = orig_fn

    # 1. Citizen sets preference to Marathi (mr)
    pref_r = client.patch("/api/jalsankat/auth/preferences", json={"preferred_language": "mr"}, headers=cit)
    assert pref_r.status_code == 200
    assert pref_r.json()["preferred_language"] == "mr"

    # 2. Citizen submits voice-transcribed Marathi complaint
    mr_text = "आमच्या गावात तीन दिवसांपासून पिण्याचे पाणी येत नाही."
    ext_r = client.post(f"/api/jalsankat/bhashini/extract-complaint?text={mr_text}&lang=mr", headers=cit)
    assert ext_r.status_code == 200
    assert ext_r.json()["suggested_category"] == "drinking_shortage"
    assert ext_r.json()["duration_days"] == 3
    assert ext_r.json()["village_confirmation_required"] is True

    villages = client.get("/api/jalsankat/villages?lang=mr", headers=cit).json()["items"]
    v = villages[0]
    assert v["village_code"] in v["ai_recommendation"]
    assert "लिटर/दिवस" in v["ai_recommendation"]

    rep_r = client.post(
        "/api/jalsankat/reports",
        json={
            "reporter_name": "Sunita Deshmukh",
            "reporter_phone": "9811220011",
            "village_id": v["id"],
            "village_name": v["name"],
            "district_name": "Yavatmal",
            "latitude": v["latitude"],
            "longitude": v["longitude"],
            "category": "drinking_shortage",
            "affected_households": 110,
            "estimated_requirement_l": 15000,
            "description": mr_text,
            "original_language": "mr",
        },
        headers=cit,
    )
    assert rep_r.status_code == 201
    rep_id = rep_r.json()["id"]

    # 3. English officer retrieves same report -> receives English translation AND preserved Marathi original!
    off_view = client.get(f"/api/jalsankat/reports/{rep_id}?lang=en", headers=off).json()
    assert off_view["original_language"] == "mr"
    assert off_view["description"] == mr_text
    assert "three days" in off_view["translated_description"].lower()

    # 4. Officer saves verified human translation correction (original Marathi untouched)
    corr_r = client.post(
        "/api/jalsankat/bhashini/correct",
        json={
            "entity_type": "citizen_report",
            "entity_id": rep_id,
            "source_language": "mr",
            "target_language": "en",
            "original_text": mr_text,
            "corrected_text": "Verified: Drinking water absent for 3 consecutive days in Wani Pimpri.",
        },
        headers=off,
    )
    assert corr_r.status_code == 200
    assert corr_r.json()["status"] == "USER_CORRECTED"

    after_corr = client.get(f"/api/jalsankat/reports/{rep_id}?lang=en", headers=off).json()
    assert after_corr["description"] == mr_text  # original preserved!
    assert "Verified: Drinking water absent" in after_corr["translated_description"]

    # 5. Multilingual Alerts across EN / MR / HI
    for lc in ("en", "mr", "hi"):
        al_r = client.get(f"/api/jalsankat/alerts?lang={lc}", headers=adm)
        assert al_r.status_code == 200
        assert len(al_r.json()["items"]) >= 1

    # 6. Localized Unicode PDF (EN, MR, UR RTL, BN) & UTF-8 BOM CSV exports
    for lc in ("en", "mr", "ur", "bn"):
        pdf_r = client.get(f"/api/jalsankat/exports/report.pdf?lang={lc}", headers=adm)
        assert pdf_r.status_code == 200
        assert pdf_r.content.startswith(b"%PDF")
        assert len(pdf_r.content) > 1200

        csv_r = client.get(f"/api/jalsankat/exports/report.csv?lang={lc}", headers=adm)
        assert csv_r.status_code == 200
        assert csv_r.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM verified

    rec_pdf = client.get(f"/api/jalsankat/exports/receipt.pdf?kind=complaint&id={rep_id}&lang=mr", headers=cit)
    assert rec_pdf.status_code == 200
    assert rec_pdf.content.startswith(b"%PDF")
