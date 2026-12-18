"""Seed script for roles, default users, Nagpur/Vidarbha aquifers, assessment units, and DWLR stations."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import RoleName, hash_password
from app.db.session import get_engine, session_scope
from app.db.base import Base
from app.models.domain import Aquifer, AssessmentUnit, Role, Station, User


ROLES_SEED = [
    {
        "name": RoleName.POLICYMAKER.value,
        "description": "District/State groundwater policymaker with approval, simulation, and resource allocation authority.",
        "permissions": ["overview:read", "gis:read", "simulation:run", "intervention:approve", "reports:export", "audit:read", "admin:manage"],
    },
    {
        "name": RoleName.RESEARCHER.value,
        "description": "Hydrogeology & ML researcher with full QC audit, model comparison, recharge analytics, and data export access.",
        "permissions": ["overview:read", "gis:read", "qc:inspect", "forecast:compare", "recharge:analyze", "evaluation:run", "reports:export"],
    },
    {
        "name": RoleName.WATER_MANAGER.value,
        "description": "Operational basin manager monitoring DWLR stations, validating alerts, assigning tickets, and verifying field outcomes.",
        "permissions": ["overview:read", "gis:read", "telemetry:ingest", "alerts:manage", "tickets:assign", "reports:verify", "notifications:send", "reports:export"],
    },
    {
        "name": RoleName.FIELD_OFFICER.value,
        "description": "Ground-level officer executing assigned crisis tickets, submitting GPS-tagged field inspections and photo evidence.",
        "permissions": ["tickets:read_assigned", "field_report:submit", "notifications:acknowledge", "gis:read"],
    },
    {
        "name": RoleName.DROUGHT_DETECTION.value,
        "description": "Multi-source meteorological & satellite drought detection analyst (CHIRPS, MODIS NDVI, GLDAS Soil Moisture, XGBoost/RF/LSTM).",
        "permissions": ["overview:read", "gis:read", "drought:analyze", "drought:predict", "forecast:compare", "reports:export"],
    },
    {
        "name": RoleName.DISTRICT_ADMINISTRATOR.value,
        "description": "JalSankat District Administrator: oversees relief operations, approves OR-Tools allocations, assigns officers, monitors tankers & exports reports.",
        "permissions": ["jalsankat:admin", "overview:read", "gis:read", "allocation:approve", "tanker:assign", "field:assign", "demo:reset", "reports:export"],
    },
    {
        "name": RoleName.WATER_RESOURCE_OFFICER.value,
        "description": "JalSankat Water Resource Officer: registers sources, updates available volumes, verifies quality, recommends restorations.",
        "permissions": ["overview:read", "gis:read", "water_source:manage", "water_source:verify", "restoration:recommend"],
    },
    {
        "name": RoleName.TANKER_OPERATOR.value,
        "description": "JalSankat Tanker Operator: manages assigned water delivery trips, updates trip status, records loaded & delivered litres.",
        "permissions": ["tanker_trip:read_assigned", "tanker_trip:update", "overview:read"],
    },
    {
        "name": RoleName.CITIZEN_FARMER.value,
        "description": "JalSankat Citizen / Farmer: submits geo-tagged shortage complaints, views public water distribution & tracks resolution.",
        "permissions": ["report:create", "report:read_own", "public_distribution:read"],
    },
]

USERS_SEED = [
    ("policymaker", "policymaker@aquasentinel.gov.in", "Dr. Ananya Deshmukh (IAS, District Nodal)", RoleName.POLICYMAKER.value, "Nagpur", "mr", "AquaSentinel@2026"),
    ("researcher", "researcher@aquasentinel.gov.in", "Dr. Vikram Kulkarni (CGWB Hydrogeologist)", RoleName.RESEARCHER.value, "Nagpur", "en", "AquaSentinel@2026"),
    ("manager", "manager@aquasentinel.gov.in", "Rajesh Patwardhan (Water Resources Manager)", RoleName.WATER_MANAGER.value, "Nagpur", "mr", "AquaSentinel@2026"),
    ("officer", "officer@aquasentinel.gov.in", "Suresh Wankhede (Field Inspection Officer - Hingna)", RoleName.FIELD_OFFICER.value, "Nagpur", "mr", "AquaSentinel@2026"),
    ("officer_katol", "katol.officer@aquasentinel.gov.in", "Meera Meshram (Field Officer - Katol/Saoner)", RoleName.FIELD_OFFICER.value, "Nagpur", "hi", "AquaSentinel@2026"),
    ("drought", "drought@aquasentinel.gov.in", "Dr. Rohan Deshpande (Drought & Climate Analyst)", RoleName.DROUGHT_DETECTION.value, "Nagpur", "en", "AquaSentinel@2026"),
    ("district_admin", "collector.yavatmal@jalsankat.gov.in", "Priya Deshmukh (District Relief Admin - Yavatmal)", RoleName.DISTRICT_ADMINISTRATOR.value, "Yavatmal", "mr", "AquaSentinel@2026"),
    ("water_officer", "wro.yavatmal@jalsankat.gov.in", "Ajay Rathod (Water Resource Officer - Yavatmal)", RoleName.WATER_RESOURCE_OFFICER.value, "Yavatmal", "mr", "AquaSentinel@2026"),
    ("tanker_op", "tanker1@jalsankat.gov.in", "Ramesh Chavan (Tanker Operator - MH-29-TK-101)", RoleName.TANKER_OPERATOR.value, "Yavatmal", "mr", "AquaSentinel@2026"),
    ("citizen_farmer", "farmer.wani@jalsankat.gov.in", "Sunita Jadhav (Farmer / Citizen - Wani, Yavatmal)", RoleName.CITIZEN_FARMER.value, "Yavatmal", "mr", "AquaSentinel@2026"),
]

AQUIFERS_SEED = [
    {
        "code": "AQ-DEC-BASALT-SHALLOW",
        "name": "Deccan Trap Weathered & Fractured Basalt (Shallow Phreatic)",
        "lithology": "Deccan Basalt",
        "specific_yield": 0.020,
        "transmissivity_m2_day": 42.0,
        "hydraulic_conductivity_m_day": 1.8,
        "typical_depth_range_m": {"pre_monsoon_min": 6.0, "pre_monsoon_max": 18.0, "post_monsoon_min": 1.5, "post_monsoon_max": 7.0},
        "notes": "Low primary porosity; secondary fracture/joint porosity governs storage. Specific yield typically 0.015-0.025 (CGWB Nagpur / GEC-2015 norms).",
    },
    {
        "code": "AQ-KANHAN-ALLUVIUM",
        "name": "Kanhan-Pench Quaternary Alluvial Aquifer",
        "lithology": "Alluvium",
        "specific_yield": 0.095,
        "transmissivity_m2_day": 210.0,
        "hydraulic_conductivity_m_day": 14.5,
        "typical_depth_range_m": {"pre_monsoon_min": 4.0, "pre_monsoon_max": 13.0, "post_monsoon_min": 1.2, "post_monsoon_max": 5.5},
        "notes": "Unconsolidated sand/gravel/silt riverine corridor along Kanhan & Pench rivers; high specific yield and rapid monsoon recovery.",
    },
    {
        "code": "AQ-GONDWANA-FRINGE",
        "name": "Gondwana Sandstone & Basalt Transition Aquifer",
        "lithology": "Sandstone / Basalt",
        "specific_yield": 0.045,
        "transmissivity_m2_day": 85.0,
        "hydraulic_conductivity_m_day": 4.2,
        "typical_depth_range_m": {"pre_monsoon_min": 5.0, "pre_monsoon_max": 15.0, "post_monsoon_min": 1.8, "post_monsoon_max": 6.5},
        "notes": "Semi-consolidated Kamthi/Barakar sandstone bordering Deccan volcanics in eastern Nagpur (Umred-Kuhi belt).",
    },
]

# Grounded in CGWB Dynamic Ground Water Resources of India (2023 Annexure-III, as cataloged in JalDrishti stage_of_development.json)
# plus explicit ESTIMATED/UNKNOWN markers where official block figures are not in the 2023 extract.
ASSESSMENT_UNITS_SEED = [
    ("MH-NGP-NAGPUR", "Maharashtra", "Nagpur", "Nagpur", "AQ-DEC-BASALT-SHALLOW", 152.0, 145.2, 95.5, "Critical", 2023, "CGWB Dynamic Ground Water Resources of India, 2023 (Annexure-III)"),
    ("MH-NGP-HINGNA", "Maharashtra", "Nagpur", "Hingna", "AQ-DEC-BASALT-SHALLOW", 102.0, 78.4, 76.9, "Semi-Critical", 2023, "CGWB Dynamic Ground Water Resources of India, 2023 (Annexure-III)"),
    ("MH-NGP-KAMPTEE", "Maharashtra", "Nagpur", "Kamptee", "AQ-KANHAN-ALLUVIUM", 120.5, 82.1, 68.1, "Safe", 2023, "CGWB Dynamic Ground Water Resources of India, 2023 (Annexure-III)"),
    ("MH-NGP-SAONER", "Maharashtra", "Nagpur", "Saoner", "AQ-KANHAN-ALLUVIUM", 145.0, 90.0, 62.1, "Safe", 2023, "CGWB Dynamic Ground Water Resources of India, 2023 (Annexure-III)"),
    ("MH-NGP-KALMESHWAR", "Maharashtra", "Nagpur", "Kalmeshwar", "AQ-DEC-BASALT-SHALLOW", 125.0, 85.0, 68.0, "Safe", 2023, "CGWB Dynamic Ground Water Resources of India, 2023 (Annexure-III)"),
    ("MH-NGP-UMRED", "Maharashtra", "Nagpur", "Umred", "AQ-GONDWANA-FRINGE", 130.0, 65.4, 50.3, "Safe", 2023, "CGWB Dynamic Ground Water Resources of India, 2023 (Annexure-III)"),
    ("MH-NGP-KATOL", "Maharashtra", "Nagpur", "Katol", "AQ-DEC-BASALT-SHALLOW", None, None, None, "UNKNOWN", None, "Official 2023 block value absent in local extract; telemetry-derived proxy marked ESTIMATED"),
    ("MH-VRD-WARDHA", "Maharashtra", "Wardha", "Arvi", "AQ-DEC-BASALT-SHALLOW", None, None, None, "UNKNOWN", None, "Regional Vidarbha peer monitoring unit"),
    ("MH-VRD-MORSHI", "Maharashtra", "Amravati", "Morshi", "AQ-DEC-BASALT-SHALLOW", 118.0, 126.5, 107.2, "Over-Exploited", 2023, "CGWB / GSDA Vidarbha citrus-belt reference benchmark"),
]

STATIONS_SEED = [
    ("NGP-HNG-01", "Hingna MIDC Piezometer", "Maharashtra", "Nagpur", "Hingna", 21.0954, 78.9722, 312.0, 65.0, "AQ-DEC-BASALT-SHALLOW", "MH-NGP-HINGNA", "Black Cotton / Vertisol (NBSS)", "Peri-Urban Industrial & Irrigation", 12.5, 15.0, 18.0, 21.5),
    ("NGP-HNG-02", "Hingna Wanadongri DWLR", "Maharashtra", "Nagpur", "Hingna", 21.0842, 79.0021, 308.0, 60.0, "AQ-DEC-BASALT-SHALLOW", "MH-NGP-HINGNA", "Clay Loam Vertisol (NBSS)", "Mixed Agriculture", 12.0, 14.5, 17.5, 21.0),
    ("NGP-NAG-01", "Nagpur Ambazari Catchment", "Maharashtra", "Nagpur", "Nagpur", 21.1286, 79.0352, 316.0, 70.0, "AQ-DEC-BASALT-SHALLOW", "MH-NGP-NAGPUR", "Shallow Basaltic Loam (NBSS)", "Urban Fringe", 13.0, 16.0, 19.0, 23.0),
    ("NGP-NAG-02", "Nagpur Gorewada Ridge", "Maharashtra", "Nagpur", "Nagpur", 21.1965, 79.0381, 322.0, 68.0, "AQ-DEC-BASALT-SHALLOW", "MH-NGP-NAGPUR", "Gravelly Basalt Soil (NBSS)", "Peri-Urban Catchment", 13.5, 16.5, 19.5, 23.5),
    ("NGP-KMP-01", "Kamptee Kanhan Riverbank", "Maharashtra", "Nagpur", "Kamptee", 21.2215, 79.1985, 286.0, 48.0, "AQ-KANHAN-ALLUVIUM", "MH-NGP-KAMPTEE", "Alluvial Silty Loam (NBSS)", "Irrigated Double-Crop", 9.5, 12.0, 15.0, 18.5),
    ("NGP-KMP-02", "Kamptee Mauda Corridor", "Maharashtra", "Nagpur", "Kamptee", 21.1910, 79.2610, 284.0, 52.0, "AQ-KANHAN-ALLUVIUM", "MH-NGP-KAMPTEE", "Deep Alluvial Loam (NBSS)", "Canal-Command Agriculture", 9.5, 12.0, 14.5, 18.0),
    ("NGP-SNR-01", "Saoner Pench Valley DWLR", "Maharashtra", "Nagpur", "Saoner", 21.3885, 78.9182, 305.0, 55.0, "AQ-KANHAN-ALLUVIUM", "MH-NGP-SAONER", "Sandy Clay Alluvium (NBSS)", "Irrigated Cropland", 10.0, 12.5, 15.5, 19.0),
    ("NGP-KLM-01", "Kalmeshwar Basalt Basin", "Maharashtra", "Nagpur", "Kalmeshwar", 21.2338, 78.9151, 325.0, 62.0, "AQ-DEC-BASALT-SHALLOW", "MH-NGP-KALMESHWAR", "Medium Black Soil (NBSS)", "Cotton & Soybean Belt", 11.5, 14.0, 17.0, 20.5),
    ("NGP-UMR-01", "Umred Sandstone Fringe", "Maharashtra", "Nagpur", "Umred", 20.8542, 79.3245, 294.0, 75.0, "AQ-GONDWANA-FRINGE", "MH-NGP-UMRED", "Sandy Loam Inceptisol (NBSS)", "Paddy & Mixed Farming", 11.0, 13.5, 16.5, 20.0),
    ("NGP-KTL-01", "Katol Citrus Orchard Belt", "Maharashtra", "Nagpur", "Katol", 21.2741, 78.5872, 412.0, 80.0, "AQ-DEC-BASALT-SHALLOW", "MH-NGP-KATOL", "Shallow Calcareous Vertisol (NBSS)", "Perennial Citrus Orchards", 14.0, 17.0, 20.5, 24.5),
    ("VRD-WRD-01", "Wardha Arvi Upland DWLR", "Maharashtra", "Wardha", "Arvi", 20.9962, 78.2275, 365.0, 72.0, "AQ-DEC-BASALT-SHALLOW", "MH-VRD-WARDHA", "Black Cotton Soil (NBSS)", "Rainfed Cotton & Citrus", 13.0, 15.8, 19.0, 22.5),
    ("VRD-AMR-01", "Amravati Morshi Over-Exploited", "Maharashtra", "Amravati", "Morshi", 21.3264, 78.0112, 355.0, 90.0, "AQ-DEC-BASALT-SHALLOW", "MH-VRD-MORSHI", "Deep Vertisol (NBSS)", "Intensive Citrus Borewells", 15.5, 19.0, 23.0, 27.5),
]


def seed_core_entities(db: Session) -> dict[str, int]:
    """Idempotently seed roles, users, aquifers, assessment units, and stations."""
    counts = {"roles": 0, "users": 0, "aquifers": 0, "assessment_units": 0, "stations": 0}

    role_map: dict[str, Role] = {}
    for r in ROLES_SEED:
        existing = db.execute(select(Role).where(Role.name == r["name"])).scalar_one_or_none()
        if existing is None:
            existing = Role(**r)
            db.add(existing)
            db.flush()
            counts["roles"] += 1
        role_map[r["name"]] = existing

    manager_id = None
    for username, email, full_name, role_name, district, lang, pw in USERS_SEED:
        existing = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
        if existing is None:
            u = User(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=hash_password(pw),
                role_id=role_map[role_name].id,
                district=district,
                preferred_language=lang,
                manager_id=manager_id if role_name == RoleName.FIELD_OFFICER.value else None,
            )
            db.add(u)
            db.flush()
            counts["users"] += 1
            if role_name == RoleName.WATER_MANAGER.value:
                manager_id = u.id
        else:
            if role_name == RoleName.WATER_MANAGER.value:
                manager_id = existing.id

    aq_map: dict[str, Aquifer] = {}
    for aq in AQUIFERS_SEED:
        existing = db.execute(select(Aquifer).where(Aquifer.code == aq["code"])).scalar_one_or_none()
        if existing is None:
            existing = Aquifer(**aq)
            db.add(existing)
            db.flush()
            counts["aquifers"] += 1
        aq_map[aq["code"]] = existing

    au_map: dict[str, AssessmentUnit] = {}
    for code, state, district, taluka, aq_code, res_mcm, ext_mcm, stage, cat, yr, src in ASSESSMENT_UNITS_SEED:
        existing = db.execute(select(AssessmentUnit).where(AssessmentUnit.unit_code == code)).scalar_one_or_none()
        if existing is None:
            existing = AssessmentUnit(
                unit_code=code,
                state=state,
                district=district,
                taluka=taluka,
                aquifer_id=aq_map[aq_code].id,
                annual_extractable_resource_mcm=res_mcm,
                annual_extraction_mcm=ext_mcm,
                stage_of_extraction_pct=stage,
                official_category=cat,
                assessment_year=yr,
                source_name=src,
            )
            db.add(existing)
            db.flush()
            counts["assessment_units"] += 1
        au_map[code] = existing

    for (
        st_code, name, state, district, taluka, lat, lon, elev, depth,
        aq_code, au_code, soil, land_use, w_th, warn_th, crit_th, emer_th,
    ) in STATIONS_SEED:
        existing = db.execute(select(Station).where(Station.station_code == st_code)).scalar_one_or_none()
        if existing is None:
            aq = aq_map[aq_code]
            au = au_map[au_code]
            st = Station(
                station_code=st_code,
                name=name,
                state=state,
                district=district,
                taluka=taluka,
                latitude=lat,
                longitude=lon,
                elevation_m_asl=elev,
                datum_m=elev,
                well_depth_m=depth,
                aquifer_id=aq.id,
                assessment_unit_id=au.id,
                aquifer_type=aq.lithology,
                specific_yield=aq.specific_yield,
                soil_type=soil,
                land_use=land_use,
                watch_threshold_m=w_th,
                warning_threshold_m=warn_th,
                critical_threshold_m=crit_th,
                emergency_threshold_m=emer_th,
                threshold_source=f"Hydrogeology-specific threshold ({aq.lithology}, Sy={aq.specific_yield})",
                metadata_json={"region": "Vidarbha", "cadence_hours": 6},
            )
            db.add(st)
            counts["stations"] += 1

    db.flush()
    return counts


if __name__ == "__main__":
    Base.metadata.create_all(bind=get_engine())
    with session_scope() as session:
        res = seed_core_entities(session)
        print("Seeded core entities:", res)
