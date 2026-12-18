import os
import tempfile
from pathlib import Path

_dir = Path(tempfile.mkdtemp(prefix="harvestclock-tests-"))
os.environ["HARVESTCLOCK_REPOSITORY"] = "sqlite"
os.environ["HARVESTCLOCK_SQLITE_PATH"] = str(_dir / "api.sqlite")
os.environ["CORS_ORIGINS"] = "http://localhost:5173"
os.environ["LOG_LEVEL"] = "WARNING"

os.environ["LLM_PROVIDER"] = "mock"
os.environ["HARVESTCLOCK_WORKFLOW_DB"] = str(_dir / "planning.sqlite")
