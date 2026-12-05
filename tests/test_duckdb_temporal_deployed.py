"""Native Dataset/Recall test against an isolated three-day fixture."""

import json
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

BASE = os.getenv("DUCKDB_TEMPORAL_UAT_URL")
SOURCE = os.getenv("DUCKDB_TEMPORAL_UAT_SOURCE")
pytestmark = pytest.mark.skipif(
    not BASE or not SOURCE, reason="requires deployed temporal fixture"
)


def call(path, method="GET", body=None):
    request = Request(
        BASE.rstrip("/") + "/api/v1" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urlopen(request, timeout=120) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def test_build_temporal_facts_from_saved_table():
    status, saved = call(
        "/integrations/duckdb/connect",
        "POST",
        {"source": SOURCE, "tables": ["main.payments"]},
    )
    assert status == 200, saved
    dataset_id = saved["dataset_id"]
    path = f"/datasets/{dataset_id}/duckdb/temporal"
    assert call(f"/datasets/{dataset_id}/data")[1] == []
    assert call(path + "?relation=main.payments") == (200, {"columns": ["event_date"]})
    status, result = call(
        path,
        "POST",
        {
            "relation": "main.payments",
            "event_column": "event_date",
            "start": "2026-09-01",
            "end": "2026-09-03",
        },
    )
    assert status == 200, result
    assert result["status"] == "completed"
    assert result["facts"] == 3
    status, graph = call(f"/datasets/{dataset_id}/graph")
    assert status == 200, graph
    assert sum(node["type"] == "Timestamp" for node in graph["nodes"]) == 3
    status, results = call(
        "/recall",
        "POST",
        {
            "query": "Daily counts for payments September 1–3, 2026.",
            "datasetIds": [dataset_id],
            "scope": ["graph"],
            "searchType": "TEMPORAL",
            "onlyContext": True,
            "topK": 3,
            "stream": False,
        },
    )
    assert status == 200, results
    text = "\n".join(row["text"] for row in results)
    counts = {
        day: int(count)
        for day, count in re.findall(
            r"period:\s*(\d{4}-\d{2}-\d{2})\s*\n\s*daily_count:\s*(\d+)", text
        )
    }
    assert counts == {"2026-09-01": 120, "2026-09-02": 150, "2026-09-03": 135}
    assert "main.payments" in text
