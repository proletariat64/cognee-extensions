"""Run against a dedicated deployed fixture, never the production source."""

import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

BASE = os.getenv("DUCKDB_UAT_URL")
SOURCE = os.getenv("DUCKDB_UAT_SOURCE")

pytestmark = pytest.mark.skipif(
    not BASE or not SOURCE, reason="requires a deployed DuckDB fixture"
)


def call(path, method="GET", body=None):
    request = Request(
        BASE.rstrip("/") + "/api/v1" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def test_select_reopen_and_revise_dataset():
    _, inventory = call("/integrations/duckdb/discover", "POST", {"source": SOURCE})
    assert {table["id"] for table in inventory["tables"]} == {
        "main.history",
        "main.payments",
    }
    assert all(table["columns"] == 3 for table in inventory["tables"])
    status, saved = call(
        "/integrations/duckdb/connect",
        "POST",
        {"source": SOURCE, "tables": ["main.payments"]},
    )
    assert status == 200
    dataset_id = saved["dataset_id"]
    path = f"/datasets/{dataset_id}/duckdb"
    assert call(path)[1]["selected"] == ["main.payments"]
    assert (
        call(path, "PUT", {"tables": ["main.history"]})[1]["dataset_id"] == dataset_id
    )
    assert call(path)[1]["selected"] == ["main.history"]
    assert call(path, "PUT", {"tables": ["main.unknown"]})[0] == 422
    assert call(f"/datasets/{dataset_id}/data")[1] == []
    assert sum(d["id"] == dataset_id for d in call("/datasets/")[1]) == 1
