"""DuckDB provider operations used by Cognee's native Text-to-SQL loop."""

import base64
import json
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from threading import Timer
from uuid import UUID

from .database import (
    identifier_key,
    open_database,
    quote_relation,
    relation_parts,
    sql_relation_label,
)


def _check_relations(node, allowed, local_functions, ctes=frozenset()):
    """Validate source references in DuckDB's own SELECT syntax tree.

    CTE names are lexical: only previous CTEs in the current scope and
    inherited CTEs are visible to a CTE definition.
    """
    if isinstance(node, list):
        for value in node:
            _check_relations(value, allowed, local_functions, ctes)
        return
    if not isinstance(node, dict):
        return

    visible = set(ctes)
    for definition in node.get("cte_map", {}).get("map", []):
        _check_relations(definition["value"], allowed, local_functions, visible)
        visible.add(identifier_key(definition["key"]))

    if node.get("type") == "TABLE_FUNCTION":
        raise ValueError("Query selected tables or views instead of table functions.")
    if (
        node.get("class") == "FUNCTION"
        and identifier_key(node.get("function_name", "")) in local_functions
    ):
        raise ValueError(
            "Query selected tables or views instead of source-defined functions."
        )
    if node.get("type") == "BASE_TABLE":
        schema = identifier_key(node["schema_name"])
        name = identifier_key(node["table_name"])
        if (
            node["catalog_name"]
            or (schema or name not in visible)
            and (schema or "main", name) not in allowed
        ):
            raise ValueError(
                f"Relation {schema or 'main'}.{name} is not a selected table or view."
            )

    for key, value in node.items():
        if key != "cte_map":
            _check_relations(value, allowed, local_functions, visible)


def _json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    return value


@dataclass(frozen=True)
class DuckdbQuery:
    source: Path
    tables: tuple[str, ...]

    def schema(self, max_tables: int) -> dict:
        """Expose exactly the selected relation schema to Cognee's SQL prompt."""
        result = {}
        with open_database(self.source) as db:
            for table in self.tables[:max_tables]:
                columns = db.execute(
                    f"describe select * from {quote_relation(table)}"
                ).fetchall()
                result[sql_relation_label(table)] = {
                    "columns": [
                        {"name": name, "type": kind} for name, kind, *_ in columns
                    ],
                    "primary_key": [],
                    "foreign_keys": [],
                }
        return result

    def execute(
        self, sql: str, max_rows: int, timeout_ms: int
    ) -> tuple[list[dict], bool]:
        """Execute one bounded SELECT over the saved selection."""
        with open_database(self.source) as db:
            parsed = json.loads(
                db.execute("select json_serialize_sql(?)", [sql]).fetchone()[0]
            )
            if parsed.get("error") or len(parsed["statements"]) != 1:
                raise ValueError("DuckDB requires a single supported SELECT statement.")
            allowed = {
                tuple(identifier_key(part) for part in relation_parts(table))
                for table in self.tables
            }
            source_functions = {
                identifier_key(name)
                for (name,) in db.execute(
                    "select function_name from duckdb_functions() where not internal"
                ).fetchall()
            }
            _check_relations(parsed["statements"], allowed, source_functions)

            timer = Timer(timeout_ms / 1000, db.interrupt)
            timer.start()
            try:
                result = db.sql(sql).limit(max_rows + 1)
                names = result.columns
                if len(set(names)) != len(names):
                    raise ValueError("Use unique result column names or aliases.")
                records = result.fetchall()
            finally:
                timer.cancel()
                timer.join()
            rows = [
                dict(zip(names, (_json_value(value) for value in values)))
                for values in records[:max_rows]
            ]
            return rows, len(records) > max_rows
