"""Verify native graph reconciliation against a writable synthetic UAT fixture."""

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import duckdb
import pytest

BASE = os.getenv("DUCKDB_REFRESH_UAT_URL")
ROOT = os.getenv("DUCKDB_REFRESH_UAT_ROOT")
pytestmark = pytest.mark.skipif(
    not BASE or not ROOT, reason="requires an isolated deployed refresh fixture root"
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


def facts(dataset_id, series, relation="main.payments"):
    status, graph = call(f"/datasets/{dataset_id}/graph")
    assert status == 200, graph
    timestamps = {
        node["id"]: node["label"]
        for node in graph["nodes"]
        if node["type"] == "Timestamp"
    }
    result = {}
    for node in graph["nodes"]:
        if node["type"] != "DltRow" or not node["label"].startswith(series + ":"):
            continue
        date, count = re.search(
            r"period:\s*(\d{4}-\d{2}-\d{2})\s*\n\s*daily_count:\s*(\d+)",
            node["properties"]["text"],
        ).groups()
        assert date not in result, "duplicate fact for the same logical period"
        assert node["label"] == series + ":" + date
        assert f"source_relation: {relation}" in node["properties"]["text"]
        assert "event_column: event_date" in node["properties"]["text"]
        assert any(
            {edge["source"], edge["target"]} == {node["id"], timestamp_id}
            for edge in graph["edges"]
            for timestamp_id, label in timestamps.items()
            if label == date
        ), f"missing Event Time edge: {date}"
        result[date] = (int(count), node["id"])
    return result


def test_refresh_corrects_one_day_preserves_other_facts_and_recovers_from_lock():
    source = Path(ROOT) / f"refresh_{uuid4().hex}.duckdb"
    with duckdb.connect(str(source)) as db:
        db.execute("""
            CREATE TABLE payments AS
            SELECT i AS id, DATE '2026-09-01' +
              CASE WHEN i<=120 THEN 0 WHEN i<=270 THEN 1 ELSE 2 END AS event_date
            FROM range(1,406) t(i)
        """)
    status, saved = call(
        "/integrations/duckdb/connect",
        "POST",
        {"source": str(source), "tables": ["main.payments"]},
    )
    assert status == 200, saved
    dataset_id = saved["dataset_id"]
    path = f"/datasets/{dataset_id}/duckdb/temporal"
    payload = {
        "relation": "main.payments",
        "event_column": "event_date",
        "start": "2026-09-01",
        "end": "2026-09-03",
    }
    status_path = path + "/status?relation=main.payments&event_column=event_date"
    status, state = call(status_path)
    assert status == 200 and state["status"] == "not_built", state
    status, initial = call(path, "POST", payload)
    assert status == 200, initial
    assert initial["start"] == payload["start"] and initial["end"] == payload["end"]
    assert initial["refreshed_at"]
    series = initial["series"]
    status, state = call(status_path)
    assert status == 200 and state["status"] == "ready" and state["facts"] == 3
    assert state["series"] == series and state["imported_at"]
    initial_state = state
    original = facts(dataset_id, series)
    assert {day: row[0] for day, row in original.items()} == {
        "2026-09-01": 120,
        "2026-09-02": 150,
        "2026-09-03": 135,
    }

    refresh = dict(payload, end="2026-09-01")
    with duckdb.connect(str(source)) as writer:
        writer.execute(
            "INSERT INTO payments SELECT i, DATE '2026-09-01' FROM range(406,411) t(i)"
        )
        writer.execute("INSERT INTO payments VALUES (411, DATE '2026-09-03')")
        failed, error = call(path, "POST", refresh)
        assert failed >= 400 and "lock" in json.dumps(error).lower(), error
    assert facts(dataset_id, series) == original
    assert call(status_path) == (200, initial_state)

    for _ in range(2):
        status, current = call(path, "POST", refresh)
        assert status == 200, current
        assert current["series"] == series and current["facts"] == 1
        assert current["start"] == refresh["start"] and current["end"] == refresh["end"]
        assert current["refreshed_at"]
        status, state = call(status_path)
        assert status == 200 and state["status"] == "ready" and state["facts"] == 3
        graph = facts(dataset_id, series)
        assert {day: row[0] for day, row in graph.items()} == {
            "2026-09-01": 125,
            "2026-09-02": 150,
            "2026-09-03": 135,
        }
        assert graph["2026-09-02"] == original["2026-09-02"]
        assert graph["2026-09-03"] == original["2026-09-03"]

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
    assert "period: 2026-09-01\n  daily_count: 125" in text
    assert "period: 2026-09-01\n  daily_count: 120" not in text


def test_deselection_removes_only_its_facts_and_reselect_builds_requested_scope():
    source = Path(ROOT) / f"select_{uuid4().hex}.duckdb"
    with duckdb.connect(str(source)) as db:
        db.execute("create table payments(event_date date)")
        db.execute("insert into payments values ('2026-09-01'), ('2026-09-02')")
        db.execute("create table other(event_date date)")
        db.execute("insert into other values ('2026-09-01')")
    status, saved = call(
        "/integrations/duckdb/connect",
        "POST",
        {"source": str(source), "tables": ["main.payments", "main.other"]},
    )
    assert status == 200, saved
    dataset_id = saved["dataset_id"]
    selection_path = f"/datasets/{dataset_id}/duckdb"
    path = selection_path + "/temporal"
    payload = {"event_column": "event_date", "start": "2026-09-01", "end": "2026-09-02"}
    status, first = call(path, "POST", dict(payload, relation="main.payments"))
    assert status == 200, first
    status, retained = call(path, "POST", dict(payload, relation="main.other"))
    assert status == 200, retained
    assert len(facts(dataset_id, first["series"])) == 2
    other = facts(dataset_id, retained["series"], "main.other")
    assert len(other) == 2
    status, result = call(selection_path, "PUT", {"tables": ["main.other"]})
    assert status == 200, result
    assert facts(dataset_id, first["series"]) == {}
    assert facts(dataset_id, retained["series"], "main.other") == other
    status, result = call(
        selection_path, "PUT", {"tables": ["main.other", "main.payments"]}
    )
    assert status == 200, result
    status, rebuilt = call(
        path, "POST", dict(payload, relation="main.payments", end="2026-09-01")
    )
    assert status == 200, rebuilt
    assert rebuilt["series"] == first["series"]
    assert set(facts(dataset_id, first["series"])) == {"2026-09-01"}
