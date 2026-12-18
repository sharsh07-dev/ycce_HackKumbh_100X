"""Pytest configuration and isolated test database fixture."""

import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture
def temp_db_session(tmp_path):
    db_file = tmp_path / "test_aquasentinel.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    from app.core.config import get_settings
    from app.db.base import Base
    from app.db.seed import seed_core_entities
    from app.db.session import get_engine, reset_engine, session_scope

    get_settings.cache_clear()
    reset_engine()
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    with session_scope() as db:
        seed_core_entities(db)
        yield db
    reset_engine()
