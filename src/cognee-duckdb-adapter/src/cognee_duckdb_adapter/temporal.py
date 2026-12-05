"""Bounded daily facts read from an existing DuckDB relation."""

from datetime import date
from pathlib import Path

from .database import open_database, quote_identifier, quote_relation


def _date_columns(database, relation: str) -> list[str]:
    schema = database.execute(f"SELECT * FROM {quote_relation(relation)} LIMIT 0")
    return [
        name
        for name, kind, *_ in schema.description
        if str(kind).startswith(("DATE", "TIMESTAMP"))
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
                GROUP BY period
            )
            SELECT days.period, coalesce(counts.daily_count, 0)
            FROM days LEFT JOIN counts USING (period)
            ORDER BY days.period
            """,
            [start, end, start, end],
        ).fetchall()
