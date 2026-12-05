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

    def test_scope_save_precedes_pruning_and_retry_converges(self):
        from cognee.modules.integrations.credentials import CrossUserConflictError
        from cognee.modules.users.methods import get_authenticated_user
        from cognee_duckdb_adapter.host import install
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        user = SimpleNamespace(id=uuid4())
        dataset = SimpleNamespace(id=uuid4())
        app = FastAPI()
        install(app)
        app.dependency_overrides[get_authenticated_user] = lambda: user
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.duckdb"
            with duckdb.connect(str(path)) as writer:
                writer.execute("create table facts(id int)")
                writer.execute("create table old(id int)")
                writer.execute("create table stale(id int)")
            credential = SimpleNamespace(
                provider_metadata={
                    "source": str(path),
                    "tables": ["main.facts", "main.old", "main.stale"],
                    "dataset_id": str(dataset.id),
                }
            )
            items = {
                relation: SimpleNamespace(
                    id=uuid4(),
                    raw_data_location=relation,
                    system_metadata={
                        "source": "dlt_source",
                        "source_name": "duckdb_daily_series",
                    },
                )
                for relation in ("main.old", "main.stale", "main.facts")
            }
            save_fails, cleanup_fails = True, True

            async def save(**kwargs):
                if save_fails:
                    raise CrossUserConflictError("conflict")
                credential.provider_metadata = kwargs["provider_metadata"]

            async def delete(dataset_id, item_id, owner):
                relation = next(
                    name for name, item in items.items() if item.id == item_id
                )
                self.assertEqual(credential.provider_metadata["tables"], ["main.facts"])
                if cleanup_fails and relation == "main.stale":
                    return {"status": "failed", "data_remaining": True}
                del items[relation]
                return {"status": "success", "data_remaining": False}

            async def manifest(relation):
                return {"source_label": f"{path.name} / {relation}"}

            with (
                patch.dict("os.environ", {"DUCKDB_SOURCE_ROOTS": folder}),
                patch(
                    "cognee_duckdb_adapter.host.get_default_user",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "cognee_duckdb_adapter.host.get_active_credential_for_user",
                    AsyncMock(return_value=credential),
                ),
                patch(
                    "cognee_duckdb_adapter.host.get_dataset",
                    AsyncMock(return_value=dataset),
                ),
                patch(
                    "cognee_duckdb_adapter.host.upsert_credential",
                    AsyncMock(side_effect=save),
                ),
                patch(
                    "cognee_duckdb_adapter.temporal_host.get_dataset_data",
                    AsyncMock(side_effect=lambda _: list(items.values())),
                ),
                patch(
                    "cognee_duckdb_adapter.temporal_host.load_dlt_manifest",
                    AsyncMock(side_effect=manifest),
                ),
                patch(
                    "cognee_duckdb_adapter.temporal_host.datasets.delete_data",
                    AsyncMock(side_effect=delete),
                ) as remove,
                TestClient(app) as client,
            ):

                def submit():
                    return client.post(
                        "/api/v1/integrations/duckdb/connect",
                        json={"source": str(path), "tables": ["main.facts"]},
                    )

                self.assertEqual(submit().status_code, 409)
                remove.assert_not_awaited()
                self.assertEqual(set(items), {"main.old", "main.stale", "main.facts"})
                save_fails = False
                self.assertEqual(submit().status_code, 502)
                self.assertEqual(set(items), {"main.stale", "main.facts"})
                cleanup_fails = False
                self.assertEqual(submit().status_code, 200)
                self.assertEqual(set(items), {"main.facts"})
