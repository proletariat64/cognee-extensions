"""Read-only access to configured local sources for the Cognee adapter."""

import os
import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

import duckdb


@dataclass(frozen=True)
class Relation:
    schema: str
    name: str
    records: int
    columns: int
    latest_update: str | None = None
    update_kind: str | None = None

    @property
    def id(self) -> str:
        return relation_id(self.schema, self.name)


def source_roots() -> tuple[Path, ...]:
    return tuple(
        Path(value).resolve()
        for value in os.environ.get("DUCKDB_SOURCE_ROOTS", "").split(os.pathsep)
        if value
    )


def source_path(source: Path | str) -> Path:
    path = Path(source).resolve()
    if not any(path.is_relative_to(root) for root in source_roots()):
        raise ValueError(f"DuckDB source is outside configured roots: {path}")
    if path.suffix != ".duckdb" or not path.is_file():
        raise ValueError(f"DuckDB source is missing or is not a .duckdb file: {path}")
    return path


def available_sources() -> list[str]:
    sources = set()
    for root in source_roots():
        for candidate in root.glob("*.duckdb"):
            try:
                sources.add(str(source_path(candidate)))
            except ValueError:
                # The configured directory can contain unrelated symlinks.
                continue
    return sorted(sources)


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def relation_id(schema: str, name: str) -> str:
    return ".".join(quote(part, safe="").replace(".", "%2E") for part in (schema, name))


def relation_parts(value: str) -> tuple[str, str]:
    schema, name = value.split(".", 1)
    return unquote(schema), unquote(name)


def quote_relation(value: str) -> str:
    return ".".join(quote_identifier(part) for part in relation_parts(value))


def sql_relation_label(value: str) -> str:
    return ".".join(
        part
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", part)
        else quote_identifier(part)
        for part in relation_parts(value)
    )


def identifier_key(value: str) -> str:
    """DuckDB compares identifiers case-insensitively over ASCII characters."""
    return value.translate(
        str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    )


@contextmanager
def open_database(source: Path | str):
    """Use only the configured database and mounted local directory roots."""
    path = source_path(source)
    try:
        with duckdb.connect(str(path), read_only=True) as db:
            db.execute(
                "SET allowed_directories = ?", [[str(root) for root in source_roots()]]
            )
            db.execute("SET enable_external_access = false")
            yield db
    except duckdb.Error as error:
        raise ValueError(f"DuckDB source {path}: {error}") from error


def discover(source: Path | str) -> list[Relation]:
    with open_database(source) as db:
        tables = db.execute("""
            select table_schema, table_name
            from information_schema.tables
            where table_catalog = current_database()
              and table_schema not in ('information_schema', 'pg_catalog')
            order by table_schema, table_name
        """).fetchall()
        table_set = set(tables)
        imported = {}
        if {
            ("main", "_diimporter_dataset"),
            ("main", "_diimporter_batches"),
        } <= table_set:
            metadata = db.execute(
                "select table_name from main._diimporter_dataset"
            ).fetchall()
            if len(metadata) == 1:
                committed = db.execute(
                    "select cast(max(committed_at) as varchar) from main._diimporter_batches where state = 'committed'"
                ).fetchone()[0]
                if committed is not None:
                    imported[("main", metadata[0][0])] = committed
        results = []
        for schema, name in tables:
            relation = f"{quote_identifier(schema)}.{quote_identifier(name)}"
            columns = len(db.execute(f"select * from {relation} limit 0").description)
            records = db.execute(f"select count(*) from {relation}").fetchone()[0]
            latest = imported.get((schema, name))
            results.append(
                Relation(
                    schema,
                    name,
                    records,
                    columns,
                    latest,
                    "Latest import" if latest else None,
                )
            )
    return results
