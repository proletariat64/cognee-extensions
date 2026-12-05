"""Host seam regressions for the pinned Cognee runtime."""

import tempfile
import unittest
from importlib.metadata import packages_distributions
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import duckdb


@unittest.skipUnless("cognee" in packages_distributions(), "requires the Cognee host")
class DatasetConnection(unittest.TestCase):
    def test_credential_conflict_does_not_create_empty_dataset(self):
        from cognee.modules.integrations.credentials import CrossUserConflictError
        from cognee.modules.users.methods import get_authenticated_user
        from cognee_duckdb_adapter.host import install
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        user = SimpleNamespace(id=uuid4())
        app = FastAPI()
        install(app)
        app.dependency_overrides[get_authenticated_user] = lambda: user
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.duckdb"
            with duckdb.connect(str(path)) as writer:
                writer.execute("create table facts(id int)")
            with (
                patch.dict("os.environ", {"DUCKDB_SOURCE_ROOTS": folder}),
                patch(
                    "cognee_duckdb_adapter.host.get_default_user",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "cognee_duckdb_adapter.host.get_active_credential_for_user",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "cognee_duckdb_adapter.host.get_unique_dataset_id",
                    AsyncMock(return_value=uuid4()),
                ),
                patch(
                    "cognee_duckdb_adapter.host.get_dataset",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "cognee_duckdb_adapter.host.upsert_credential",
                    AsyncMock(side_effect=CrossUserConflictError("conflict")),
                ),
                patch(
                    "cognee_duckdb_adapter.host.create_authorized_dataset", AsyncMock()
                ) as create,
            ):
                response = TestClient(app).post(
                    "/api/v1/integrations/duckdb/connect",
                    json={"source": str(path), "tables": ["main.facts"]},
                )
                self.assertEqual(response.status_code, 409)
                create.assert_not_awaited()
