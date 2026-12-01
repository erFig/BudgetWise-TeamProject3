import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["BUDGETWISE_AI"] = "off"  # tests never call a real model
os.environ["BUDGETWISE_TODAY"] = "2026-11-26"


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("BUDGETWISE_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("BUDGETWISE_AI", "off")
    monkeypatch.setenv("BUDGETWISE_TODAY", "2026-11-26")
    yield


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from bw.api import app

    return TestClient(app)
