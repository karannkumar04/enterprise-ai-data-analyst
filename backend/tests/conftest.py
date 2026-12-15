import os
import tempfile

# Tests use throwaway storage and SQLite. Set TEST_DB_ENGINE=mysql (with the MYSQL_* variables pointing
# at an EMPTY test database) to run the same tests against MySQL.
_tmp = tempfile.mkdtemp(prefix="analyst-tests-")
os.environ["DB_ENGINE"] = os.getenv("TEST_DB_ENGINE", "sqlite")
if os.environ["DB_ENGINE"] == "mysql":
    os.environ["MYSQL_DATABASE"] = os.getenv("TEST_MYSQL_DATABASE", "ai_data_analyst_test")
os.environ["SQLITE_PATH"] = os.path.join(_tmp, "test.db")
os.environ["STORAGE_DIR"] = os.path.join(_tmp, "storage")
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["DATE_DAYFIRST"] = "true"

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import migrate
from app.main import app

SAMPLE = Path(__file__).resolve().parents[2] / "sample_data" / "sales_orders_sample.csv"


@pytest.fixture(scope="session")
def api():
    migrate.run()
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def upload(api):
    def send(text, name="data.csv", **form):
        content = text.encode() if isinstance(text, str) else text
        return api.post("/api/datasets", files={"file": (name, content)}, data=form)

    return send


@pytest.fixture
def sample(upload):
    return upload(SAMPLE.read_bytes(), "sales_orders_sample.csv").json()
