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
