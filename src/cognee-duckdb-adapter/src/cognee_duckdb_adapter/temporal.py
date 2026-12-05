"""Bounded daily facts read from an existing DuckDB relation."""

import os
from datetime import date
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from .database import open_database, quote_identifier, quote_relation


def _date_columns(database, relation: str) -> list[str]:
    schema = database.execute(f"SELECT * FROM {quote_relation(relation)} LIMIT 0")
    return [
        name
        for name, kind, *_ in schema.description
        if str(kind)
        in {
            "DATE",
            "TIMESTAMP",
            "TIMESTAMP_S",
            "TIMESTAMP_MS",
            "TIMESTAMP_NS",
            "TIMESTAMP WITH TIME ZONE",
        }
    ]


def event_date_columns(source: Path | str, relation: str) -> list[str]:
    """Discover the source columns suitable for business-date grouping."""
    with open_database(source) as database:
        return _date_columns(database, relation)


def daily_counts(
    source: Path | str,
    relation: str,
    event_column: str,
    start: date,
    end: date,
) -> list[tuple[date, int]]:
    """Return exact daily counts for an inclusive interval, including zero days."""
    if start > end:
        raise ValueError("Choose a valid event date interval.")
    maximum = int(os.environ.get("DUCKDB_MAX_TEMPORAL_DAYS", "3660"))
    if maximum < 1:
        raise ValueError("DUCKDB_MAX_TEMPORAL_DAYS must be positive.")
    if (end - start).days + 1 > maximum:
        raise ValueError(
            f"The event date interval exceeds the maximum of {maximum} days."
        )
    with open_database(source) as database:
        if event_column not in _date_columns(database, relation):
            raise ValueError("Choose a date or timestamp column.")
        column = quote_identifier(event_column)
        table = quote_relation(relation)
        return database.execute(
            f"""
            WITH days AS (
                SELECT CAST(generate_series AS DATE) AS period
                FROM generate_series(?::DATE, ?::DATE, INTERVAL 1 DAY)
            ), counts AS (
                SELECT CAST({column} AS DATE) AS period, count(*) AS daily_count
                FROM {table}
                WHERE CAST({column} AS DATE) BETWEEN ? AND ?
                GROUP BY 1
            )
            SELECT days.period, coalesce(counts.daily_count, 0)
            FROM days LEFT JOIN counts USING (period)
            ORDER BY days.period
            """,
            [start, end, start, end],
        ).fetchall()


def series_name(dataset_id: UUID, relation: str, event_column: str) -> str:
    """Stable series identity over the structured dataset/relation/column tuple.

    A UUID and a canonical, percent-encoded relation contain no colons.
    Joining these with the event column is unambiguous and preserves existing
    materialized series identities for ordinary relation names.
    """
    identity = (str(dataset_id), relation, event_column)
    return f"duckdb_daily_{sha256(':'.join(identity).encode()).hexdigest()[:32]}"
