import datetime as dt

import duckdb
import pytest
from cognee_duckdb_adapter.temporal import daily_counts, event_date_columns


def test_daily_counts_use_business_date_and_inclusive_bounds(tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    source = tmp_path / "facts.duckdb"
    with duckdb.connect(str(source)) as db:
        db.execute("create table payments(event_time timestamp, amount decimal(12,2))")
        db.execute("""
            insert into payments values
              ('2026-08-31 23:59:59', 1),
              ('2026-09-01 00:00:00', 1),
              ('2026-09-01 15:00:00', 1),
              ('2026-09-02 23:59:59', 1),
              ('2026-09-03 00:00:00', 1)
        """)
    start, end = dt.date(2026, 9, 1), dt.date(2026, 9, 2)
    assert event_date_columns(source, "main.payments") == ["event_time"]
    assert daily_counts(source, "main.payments", "event_time", start, end) == [
        (start, 2),
        (end, 1),
    ]
    with pytest.raises(ValueError, match="date"):
        daily_counts(source, "main.payments", "amount", start, end)
    with pytest.raises(ValueError, match="interval"):
        daily_counts(source, "main.payments", "event_time", end, start)


def test_daily_counts_scalar_dates_and_bounded_intervals(tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    monkeypatch.setenv("DUCKDB_MAX_TEMPORAL_DAYS", "2")
    source = tmp_path / "facts.duckdb"
    with duckdb.connect(str(source)) as db:
        db.execute(
            "create table payments(period int, event_date date, array_dates date[], array_times timestamp[])"
        )
        db.execute(
            "insert into payments values (42, '2026-09-01', ['2026-09-01'], ['2026-09-01'])"
        )
    start, end = dt.date(2026, 9, 1), dt.date(2026, 9, 2)
    assert event_date_columns(source, "main.payments") == ["event_date"]
    assert daily_counts(source, "main.payments", "event_date", start, end) == [
        (start, 1),
        (end, 0),
    ]
    with pytest.raises(ValueError, match="maximum"):
        daily_counts(source, "main.payments", "event_date", start, dt.date(2026, 9, 3))


def test_series_identity_remains_distinct_for_quoted_relations():
    from uuid import UUID

    from cognee_duckdb_adapter.database import relation_id
    from cognee_duckdb_adapter.temporal import series_name

    dataset = UUID("11111111-2222-3333-4444-555555555555")
    first = series_name(dataset, relation_id("main", "table:a"), "b")
    second = series_name(dataset, relation_id("main", "table"), "a:b")
    assert first != second
