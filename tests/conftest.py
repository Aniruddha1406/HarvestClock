import os
import tempfile
from pathlib import Path

import pytest

_dir = Path(tempfile.mkdtemp(prefix="harvestclock-tests-"))
os.environ["HARVESTCLOCK_REPOSITORY"] = "sqlite"
os.environ["HARVESTCLOCK_SQLITE_PATH"] = str(_dir / "api.sqlite")
os.environ["CORS_ORIGINS"] = "http://localhost:5173"
os.environ["LOG_LEVEL"] = "WARNING"

os.environ["LLM_PROVIDER"] = "mock"
os.environ["HARVESTCLOCK_WORKFLOW_DB"] = str(_dir / "planning.sqlite")


@pytest.fixture
def internal_repository_http():
    from backend.app.api.auth import authorized_repository
    from backend.app.database.factory import get_repository
    from backend.app.main import app

    app.dependency_overrides[authorized_repository] = get_repository
    try:
        yield
    finally:
        del app.dependency_overrides[authorized_repository]
