"""Vidarbha 11-district spatial hierarchy, talukas, resolution metadata, and data source seeding."""

from __future__ import annotations

from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.jalrakshak import (
    DataSource,
    District,
    GeographicLocation,
    Taluka,
    Village,
)

# All 11 Districts of Vidarbha (Amravati Division + Nagpur Division)
VIDARBHA_DISTRICTS: List[Dict[str, Any]] = [
    # Amravati Division (5)
    {
        "code": "VID-AMR",
        "name": "Amravati",
        "division": "Amravati Division",
        "headquarters": "Amravati",
        "latitude": 20.9320,
        "longitude": 77.7523,
        "elevation_m": 343.0,
        "area_sqkm": 12210.0,
        "major_aquifer": "Deccan Trap Basalt & Purna Alluvium (Saline belt)",
        "dominant_soil": "Deep Black Cotton / Vertisol",
        "land_use": "Cotton, Soybean & Citrus Orchards",
        "normal_annual_rain_mm": 885.0,
        "historical_drought_freq_pct": 21.0,
        "talukas": [
            ("Amravati", 20.9320, 77.7523),
            ("Morshi", 21.3264, 78.0112),
            ("Achalpur", 21.2572, 77.5086),
            ("Daryapur", 20.9234, 77.3270),
        ],
    },
    {
        "code": "VID-AKL",
        "name": "Akola",
        "division": "Amravati Division",
        "headquarters": "Akola",
        "latitude": 20.7002,
        "longitude": 77.0082,
        "elevation_m": 287.0,
        "area_sqkm": 5676.0,
        "major_aquifer": "Purna Alluvium & Deccan Basalt",
        "dominant_soil": "Deep Vertisol",
        "land_use": "Rainfed Cotton, Pigeonpea & Jowar",
        "normal_annual_rain_mm": 790.0,
        "historical_drought_freq_pct": 24.5,
        "talukas": [
            ("Akola", 20.7002, 77.0082),
            ("Akot", 21.0964, 77.0581),
            ("Balapur", 20.6725, 76.7832),
            ("Murtizapur", 20.7317, 77.3622),
        ],
    },
    {
        "code": "VID-BUL",
        "name": "Buldhana",
        "division": "Amravati Division",
        "headquarters": "Buldhana",
        "latitude": 20.5293,
        "longitude": 76.1842,
        "elevation_m": 654.0,
        "area_sqkm": 9661.0,
        "major_aquifer": "Deccan Trap Fractured Basalt",
        "dominant_soil": "Shallow to Medium Black Soil",
        "land_use": "Cotton, Maize & Pulses",
        "normal_annual_rain_mm": 760.0,
        "historical_drought_freq_pct": 26.0,
        "talukas": [
            ("Buldhana", 20.5293, 76.1842),
            ("Khamgaon", 20.7077, 76.5646),
            ("Chikhli", 20.3497, 76.2564),
            ("Mehkar", 20.1573, 76.5665),
        ],
    },
    {
        "code": "VID-WSM",
        "name": "Washim",
        "division": "Amravati Division",
        "headquarters": "Washim",
        "latitude": 20.1119,
        "longitude": 77.1310,
        "elevation_m": 546.0,
        "area_sqkm": 5150.0,
        "major_aquifer": "Deccan Trap Vesicular Basalt",
        "dominant_soil": "Medium Black Cotton Soil",
        "land_use": "Soybean, Tur & Cotton",
        "normal_annual_rain_mm": 850.0,
        "historical_drought_freq_pct": 22.0,
        "talukas": [
            ("Washim", 20.1119, 77.1310),
            ("Risod", 19.9726, 76.7889),
            ("Karanja", 20.4836, 77.4892),
            ("Mangrulpir", 20.3177, 77.3452),
        ],
    },
    {
        "code": "VID-YVT",
        "name": "Yavatmal",
        "division": "Amravati Division",
        "headquarters": "Yavatmal",
        "latitude": 20.3888,
        "longitude": 78.1204,
        "elevation_m": 445.0,
        "area_sqkm": 13582.0,
        "major_aquifer": "Deccan Trap Basalt & Penganga Limestone Fringe",
        "dominant_soil": "Black Cotton / Vertisol",
        "land_use": "Cotton, Soybean & Pulses (High Climate Sensitivity)",
        "normal_annual_rain_mm": 920.0,
        "historical_drought_freq_pct": 25.0,
        "talukas": [
            ("Yavatmal", 20.3888, 78.1204),
            ("Pusad", 19.9089, 77.5681),
            ("Umarkhed", 19.5997, 77.6989),
            ("Wani", 20.0598, 78.9539),
        ],
    },
    # Nagpur Division (6)
    {
        "code": "VID-NGP",
        "name": "Nagpur",
        "division": "Nagpur Division",
        "headquarters": "Nagpur",
        "latitude": 21.1458,
        "longitude": 79.0882,
        "elevation_m": 312.0,
        "area_sqkm": 9892.0,
        "major_aquifer": "Deccan Trap Basalt, Kanhan Alluvium & Gondwana Sandstone",
        "dominant_soil": "Black Cotton / Loamy Alluvium",
        "land_use": "Oranges, Soybean, Cotton & Urban-Fringe Crops",
        "normal_annual_rain_mm": 1080.0,
        "historical_drought_freq_pct": 14.0,
        "talukas": [
            ("Nagpur", 21.1458, 79.0882),
            ("Hingna", 21.0954, 78.9722),
            ("Kamptee", 21.2215, 79.1985),
            ("Katol", 21.2741, 78.5872),
            ("Umred", 20.8542, 79.3245),
        ],
    },
    {
        "code": "VID-WRD",
        "name": "Wardha",
        "division": "Nagpur Division",
        "headquarters": "Wardha",
        "latitude": 20.7453,
        "longitude": 78.6022,
        "elevation_m": 284.0,
        "area_sqkm": 6309.0,
        "major_aquifer": "Deccan Trap Basalt",
        "dominant_soil": "Medium Black Vertisol",
        "land_use": "Cotton, Soybean & Citrus",
        "normal_annual_rain_mm": 980.0,
        "historical_drought_freq_pct": 18.0,
        "talukas": [
            ("Wardha", 20.7453, 78.6022),
            ("Arvi", 20.9962, 78.2275),
            ("Hinganghat", 20.5476, 78.8406),
            ("Pulgaon", 20.7204, 78.3283),
        ],
    },
    {
        "code": "VID-BHD",
        "name": "Bhandara",
        "division": "Nagpur Division",
        "headquarters": "Bhandara",
        "latitude": 21.1777,
        "longitude": 79.6570,
        "elevation_m": 244.0,
        "area_sqkm": 3895.0,
        "major_aquifer": "Wainganga Alluvium & Metamorphic Crystalline Basement",
        "dominant_soil": "Sandy Clay Loam / Alluvial",
        "land_use": "Paddy (Kharif) & Canal-Irrigated Pulses",
        "normal_annual_rain_mm": 1280.0,
        "historical_drought_freq_pct": 11.5,
        "talukas": [
            ("Bhandara", 21.1777, 79.6570),
            ("Tumsar", 21.3792, 79.7347),
            ("Sakoli", 21.0882, 80.0029),
            ("Pauni", 20.7931, 79.6335),
        ],
    },
    {
        "code": "VID-GND",
        "name": "Gondia",
        "division": "Nagpur Division",
        "headquarters": "Gondia",
        "latitude": 21.4624,
        "longitude": 80.2210,
        "elevation_m": 300.0,
        "area_sqkm": 5234.0,
        "major_aquifer": "Crystalline Archean / Wainganga Alluvium",
        "dominant_soil": "Red & Yellow Sandy Loam (Inceptisol)",
        "land_use": "Paddy Belt & Forest-Fringe Tanks (Malguzari)",
        "normal_annual_rain_mm": 1390.0,
        "historical_drought_freq_pct": 10.5,
        "talukas": [
            ("Gondia", 21.4624, 80.2210),
            ("Tirora", 21.4103, 79.9325),
            ("Amgaon", 21.3700, 80.3820),
            ("Deori", 21.0641, 80.3690),
        ],
    },
    {
        "code": "VID-CHD",
        "name": "Chandrapur",
        "division": "Nagpur Division",
        "headquarters": "Chandrapur",
        "latitude": 19.9615,
        "longitude": 79.2961,
        "elevation_m": 189.0,
        "area_sqkm": 11443.0,
        "major_aquifer": "Gondwana Sedimentary Sandstone & Basalt",
        "dominant_soil": "Clay Loam & Gondwana Sandy Loam",
        "land_use": "Paddy, Cotton, Soybean & Mining/Thermal Belt",
        "normal_annual_rain_mm": 1240.0,
        "historical_drought_freq_pct": 13.5,
        "talukas": [
            ("Chandrapur", 19.9615, 79.2961),
            ("Warora", 20.2314, 79.0020),
            ("Brahmapuri", 20.6140, 79.8584),
            ("Rajura", 19.7768, 79.3646),
        ],
    },
    {
        "code": "VID-GAD",
        "name": "Gadchiroli",
        "division": "Nagpur Division",
        "headquarters": "Gadchiroli",
        "latitude": 20.1849,
        "longitude": 80.0031,
        "elevation_m": 217.0,
        "area_sqkm": 14412.0,
        "major_aquifer": "Crystalline Archean Gneiss & Alluvial Riverine Valleys",
        "dominant_soil": "Red Sandy Loam / Forest Alfisol",
        "land_use": "Rainfed Paddy & Dense Forest Cover",
        "normal_annual_rain_mm": 1420.0,
        "historical_drought_freq_pct": 9.5,
        "talukas": [
            ("Gadchiroli", 20.1849, 80.0031),
            ("Armori", 20.4718, 79.9675),
            ("Aheri", 19.4139, 80.0036),
            ("Desaiganj", 20.6258, 79.9610),
        ],
    },
]

# Name aliases in external/integrated CSV files -> canonical Vidarbha district name
DISTRICT_NAME_ALIASES: Dict[str, str] = {
    "Amravati": "Amravati",
    "Akola": "Akola",
    "Buldana": "Buldhana",
    "Buldhana": "Buldhana",
    "Washim": "Washim",
    "Yavatmal": "Yavatmal",
    "Nagpur": "Nagpur",
    "Wardha": "Wardha",
    "Bhandara": "Bhandara",
    "Gondia": "Gondia",
    "Gondiya": "Gondia",
    "Chandrapur": "Chandrapur",
    "Gadchiroli": "Gadchiroli",
    "Garhchiroli": "Gadchiroli",
}


def canonical_vidarbha_district(name: str) -> str | None:
    return DISTRICT_NAME_ALIASES.get(name.strip())


def seed_vidarbha_geography_and_sources(db: Session) -> Dict[str, int]:
    """Idempotently seed all 11 Vidarbha districts, talukas, resolution-flagged villages, and data sources."""
    settings = get_settings()
    counts = {"districts": 0, "talukas": 0, "villages": 0, "locations": 0, "data_sources": 0}

    for d_info in VIDARBHA_DISTRICTS:
        dist = db.execute(select(District).where(District.name == d_info["name"])).scalar_one_or_none()
        if dist is None:
            dist = District(
                code=d_info["code"],
                name=d_info["name"],
                division=d_info["division"],
                headquarters=d_info["headquarters"],
                latitude=d_info["latitude"],
                longitude=d_info["longitude"],
                elevation_m=d_info["elevation_m"],
                area_sqkm=d_info["area_sqkm"],
                major_aquifer=d_info["major_aquifer"],
                dominant_soil=d_info["dominant_soil"],
                land_use=d_info["land_use"],
                normal_annual_rain_mm=d_info["normal_annual_rain_mm"],
                historical_drought_freq_pct=d_info["historical_drought_freq_pct"],
                boundary_status="District centroid + verified taluka registry; village-level boundary shapefile not loaded",
            )
            db.add(dist)
            db.flush()
            counts["districts"] += 1

        loc_dist = db.execute(
            select(GeographicLocation).where(GeographicLocation.location_code == d_info["code"])
        ).scalar_one_or_none()
        if loc_dist is None:
            db.add(
                GeographicLocation(
                    location_code=d_info["code"],
                    name=f"{d_info['name']} District",
                    level="district",
                    division=d_info["division"],
                    district_name=d_info["name"],
                    latitude=d_info["latitude"],
                    longitude=d_info["longitude"],
                    elevation_m=d_info["elevation_m"],
                    aquifer_type=d_info["major_aquifer"],
                    soil_type=d_info["dominant_soil"],
                    land_use=d_info["land_use"],
                    spatial_resolution_label="District / Gridded Satellite (0.05°-0.5°)",
                )
            )
            counts["locations"] += 1

        for t_name, t_lat, t_lon in d_info["talukas"]:
            t_code = f"{d_info['code']}-{t_name[:4].upper()}"
            tal = db.execute(select(Taluka).where(Taluka.code == t_code)).scalar_one_or_none()
            if tal is None:
                tal = Taluka(
                    code=t_code,
                    name=t_name,
                    district_id=dist.id,
                    district_name=d_info["name"],
                    latitude=t_lat,
                    longitude=t_lon,
                    aquifer_type=d_info["major_aquifer"],
                    soil_type=d_info["dominant_soil"],
                    land_use=d_info["land_use"],
                )
                db.add(tal)
                db.flush()
                counts["talukas"] += 1

            loc_tal = db.execute(
                select(GeographicLocation).where(GeographicLocation.location_code == t_code)
            ).scalar_one_or_none()
            if loc_tal is None:
                db.add(
                    GeographicLocation(
                        location_code=t_code,
                        name=f"{t_name} Taluka ({d_info['name']})",
                        level="taluka",
                        parent_code=d_info["code"],
                        division=d_info["division"],
                        district_name=d_info["name"],
                        taluka_name=t_name,
                        latitude=t_lat,
                        longitude=t_lon,
                        elevation_m=d_info["elevation_m"],
                        aquifer_type=d_info["major_aquifer"],
                        soil_type=d_info["dominant_soil"],
                        land_use=d_info["land_use"],
                        spatial_resolution_label="Taluka Anchor (Gridded climate; station-level GW if co-located)",
                    )
                )
                counts["locations"] += 1

            # Register representative block-headquarters reference village only with explicit coarse-proxy disclosure
            v_code = f"{t_code}-HQV"
            vil = db.execute(select(Village).where(Village.code == v_code)).scalar_one_or_none()
            if vil is None:
                db.add(
                    Village(
                        code=v_code,
                        name=f"{t_name} Revenue Circle",
                        taluka_id=tal.id,
                        district_name=d_info["name"],
                        taluka_name=t_name,
                        latitude=t_lat,
                        longitude=t_lon,
                        boundary_verified=False,
                        station_coverage_available=False,
                        source_provenance="Block anchor point only — coarse 0.1°-0.5° climate grid (no fabricated village GWL)",
                    )
                )
                counts["villages"] += 1

    # Register the 7 required public data source integrations + integrated archive
    sources_seed = [
        {
            "source_key": "integrated_chirps_modis_gldas",
            "name": "Integrated Vidarbha Archive (CHIRPS + MODIS + GLDAS)",
            "category": "rainfall",
            "provider_url": "https://www.chc.ucsb.edu/data/chirps3",
            "access_mode": "local_archive",
            "auth_required": False,
            "is_configured": True,
            "status": "READY",
            "spatial_resolution": "0.05°-0.25° District-aggregated (~5-25 km)",
            "spatial_coverage": "All 11 Vidarbha Districts (2015–2024)",
            "update_cadence": "Monthly historical baseline + continuous",
            "historical_coverage": "2015-06 to 2024-06 (10-year climate archive)",
            "license_notes": "Public domain CHIRPS / NASA MODIS / GLDAS composite archive bundled in data/drought_prediction/",
        },
        {
            "source_key": "nasa_power",
            "name": "NASA POWER Agroclimatology Daily API",
            "category": "rainfall",
            "provider_url": "https://power.larc.nasa.gov/docs/services/api/temporal/daily/",
            "access_mode": "public_api",
            "auth_required": False,
            "is_configured": True,
            "status": "READY",
            "spatial_resolution": "0.5° x 0.625° MERRA-2 Global Grid (~55 km)",
            "spatial_coverage": "All 11 Vidarbha Districts (live daily)",
            "update_cadence": "Daily (2-3 day satellite/reanalysis lag)",
            "historical_coverage": "1981-present",
            "license_notes": "NASA Langley Research Center POWER open API (no registration key required)",
        },
        {
            "source_key": "era5_land_open_meteo",
            "name": "Copernicus ERA5-Land Soil Moisture & ET (Archive API)",
            "category": "soil_moisture_climate",
            "provider_url": "https://cds.climate.copernicus.eu/en/how-to-api",
            "access_mode": "public_api",
            "auth_required": False,
            "is_configured": True,
            "status": "READY",
            "spatial_resolution": "0.1° x 0.1° ERA5-Land (~9 km)",
            "spatial_coverage": "All 11 Vidarbha Districts (live reanalysis)",
            "update_cadence": "Daily (5-day ERA5-Land latency)",
            "historical_coverage": "1950-present via CDS / 1940-present Archive",
            "license_notes": "Copernicus C3S ERA5-Land variables (Layer 1 & 2 soil water, ET0, Tmax, Tmin, Precip); supports CDS_API_KEY",
        },
        {
            "source_key": "gsda_wris_groundwater",
            "name": "Maharashtra GSDA / CGWB NWDP & India-WRIS Telemetry",
            "category": "groundwater",
            "provider_url": "https://nwdp.nwic.gov.in/",
            "access_mode": "manual_upload",
            "auth_required": False,
            "is_configured": True,
            "status": "READY",
            "spatial_resolution": "Point piezometer (Station-level only)",
            "spatial_coverage": "Nagpur, Wardha & Amravati verified DWLR stations (partial Vidarbha)",
            "update_cadence": "6-hourly local DWLR + NWDP/India-WRIS CSV upload",
            "historical_coverage": "Verified local stations + manual NWDP CSV imports",
            "license_notes": "Uses validated local CGWB/GSDA station records and manual CSV upload workflow; never fabricates stations",
        },
        {
            "source_key": "chirps_v3",
            "name": "UCSB CHIRPS v3 Satellite Precipitation (GEE / Direct)",
            "category": "rainfall",
            "provider_url": "https://www.chc.ucsb.edu/data/chirps3",
            "access_mode": "keyed_api",
            "auth_required": True,
            "is_configured": bool(settings.CHIRPS_V3_BASE_URL or settings.GEE_SERVICE_ACCOUNT_JSON),
            "status": "READY" if (settings.CHIRPS_V3_BASE_URL or settings.GEE_SERVICE_ACCOUNT_JSON) else "AUTH_REQUIRED",
            "spatial_resolution": "0.05° x 0.05° (~5.5 km)",
            "spatial_coverage": "Vidarbha 0.05° grid (when CHIRPS_V3_BASE_URL or GEE credentials configured)",
            "update_cadence": "Daily / Pentadal / Monthly",
            "historical_coverage": "1981-present (CHIRPS v3 recommended)",
            "license_notes": "Set CHIRPS_V3_BASE_URL or GEE_SERVICE_ACCOUNT_JSON in .env for direct raster/GEE ingestion",
            "error_details": "" if (settings.CHIRPS_V3_BASE_URL or settings.GEE_SERVICE_ACCOUNT_JSON) else "Awaiting CHIRPS_V3_BASE_URL or GEE_SERVICE_ACCOUNT_JSON credentials.",
        },
        {
            "source_key": "imd_india",
            "name": "India Meteorological Department (IMD Public API & DSP)",
            "category": "rainfall",
            "provider_url": "https://api.imd.gov.in/public/index.php",
            "access_mode": "keyed_api",
            "auth_required": True,
            "is_configured": bool(settings.IMD_API_KEY),
            "status": "READY" if settings.IMD_API_KEY else "AUTH_REQUIRED",
            "spatial_resolution": "District & AWS station level",
            "spatial_coverage": "All 11 Vidarbha Districts (requires IMD registration)",
            "update_cadence": "Daily observations + 5-day district forecast",
            "historical_coverage": "Operational forecasts + AWS",
            "license_notes": "Requires IMD API portal registration & IP whitelisting (set IMD_API_KEY in .env)",
            "error_details": "" if settings.IMD_API_KEY else "IMD_API_KEY not configured in environment.",
        },
        {
            "source_key": "modis_mod13q1",
            "name": "NASA MODIS MOD13Q1 v061 Vegetation (NDVI / EVI)",
            "category": "vegetation",
            "provider_url": "https://ladsweb.modaps.eosdis.nasa.gov/missions-and-measurements/products/MOD13Q1/",
            "access_mode": "keyed_api",
            "auth_required": True,
            "is_configured": bool(settings.NASA_EARTHDATA_TOKEN or settings.GEE_SERVICE_ACCOUNT_JSON),
            "status": "READY" if (settings.NASA_EARTHDATA_TOKEN or settings.GEE_SERVICE_ACCOUNT_JSON) else "AUTH_REQUIRED",
            "spatial_resolution": "250m 16-day composite",
            "spatial_coverage": "Vidarbha Agricultural Cropland (with cloud pixel QA)",
            "update_cadence": "16-day composite",
            "historical_coverage": "2000-present",
            "license_notes": "Requires NASA Earthdata Bearer token (NASA_EARTHDATA_TOKEN) or GEE; historical NDVI synced via integrated archive",
            "error_details": "" if (settings.NASA_EARTHDATA_TOKEN or settings.GEE_SERVICE_ACCOUNT_JSON) else "NASA_EARTHDATA_TOKEN not configured; using archived MODIS NDVI until token provided.",
        },
    ]

    for src_def in sources_seed:
        existing = db.execute(select(DataSource).where(DataSource.source_key == src_def["source_key"])).scalar_one_or_none()
        if existing is None:
            db.add(DataSource(**src_def))
            counts["data_sources"] += 1
        else:
            # Refresh credential configuration flags dynamically from env
            existing.is_configured = src_def["is_configured"]
            if src_def["auth_required"] and not src_def["is_configured"] and existing.status not in {"FAILED"}:
                existing.status = "AUTH_REQUIRED"
                existing.error_details = src_def.get("error_details", "")

    db.flush()
    return counts
