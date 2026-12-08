import sys
import types

import pytest

from mde.migrate import use_app_credentials

PG_VARS = ("PGPASSWORD", "PGUSER", "PGSSLMODE", "DATABRICKS_CLIENT_ID")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in PG_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def fake_sdk(monkeypatch):
    class Config:
        def authenticate(self):
            return {"Authorization": "Bearer tok123"}

    class WorkspaceClient:
        config = Config()

    module = types.ModuleType("databricks.sdk")
    module.WorkspaceClient = WorkspaceClient
    monkeypatch.setitem(sys.modules, "databricks.sdk", module)


def test_sets_credentials_on_databricks_apps(monkeypatch, fake_sdk):
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "sp-id")
    use_app_credentials()
    import os

    assert os.environ["PGPASSWORD"] == "tok123"
    assert os.environ["PGUSER"] == "sp-id"
    assert os.environ["PGSSLMODE"] == "require"


def test_keeps_existing_password(monkeypatch, fake_sdk):
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "sp-id")
    monkeypatch.setenv("PGPASSWORD", "mine")
    use_app_credentials()
    import os

    assert os.environ["PGPASSWORD"] == "mine"
    assert "PGUSER" not in os.environ


def test_noop_outside_databricks_apps(fake_sdk):
    use_app_credentials()
    import os

    assert "PGPASSWORD" not in os.environ
