"""FastAPI entry point for AquaSentinel AI: Real-Time Groundwater Intelligence & Crisis Decision OS."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analytics, auth, events, governance, jalrakshak, jalsankat, stations, telemetry
from app.core.config import get_settings
from app.db.base import Base
from app.db.seed import seed_core_entities
from app.db.session import get_engine, session_scope
import app.models  # noqa: F401
from app.services.forecasting.forecaster import load_model_bundle, sync_model_registry_db
from app.services.jalrakshak.bootstrap import ensure_jalrakshak_bootstrapped
from app.services.jalsankat import ensure_jalsankat_demo_seeded
from app.services.policy_rag.rag_engine import PolicyRAGEngine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    with session_scope() as db:
        seed_core_entities(db)
        PolicyRAGEngine().index_policy_corpus(db)
        sync_model_registry_db(db)
        ensure_jalrakshak_bootstrapped(db)
        ensure_jalsankat_demo_seeded(db)
    # Warm ML models into memory so live stage requests run in <1s
    load_model_bundle()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Real-time DWLR groundwater resource evaluation, sensor QC, multi-horizon forecasting, grounded RAG, and crisis governance OS.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["System"])
def root_info():
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "health": "/health",
        "docs": "/docs",
        "api_prefix": "/api/v1",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon_no_content():
    return Response(status_code=204)


@app.get("/health", tags=["System"])
def health_check():
    bundle = load_model_bundle()
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": "postgresql" if settings.is_postgres else "sqlite",
        "models_preloaded": bundle.get("loaded", False),
    }


app.include_router(auth.router, prefix="/api/v1")
app.include_router(stations.router, prefix="/api/v1")
app.include_router(telemetry.router, prefix="/api/v1")
app.include_router(governance.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")
app.include_router(jalrakshak.router, prefix="/api/v1")
app.include_router(jalsankat.router, prefix="/api/jalsankat")
