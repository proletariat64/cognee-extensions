"""Expose saved DuckDB Dataset selections as native Cognee tool connections."""

from uuid import UUID

from cognee.modules.tools.errors import ToolConnectionNotFoundError

from .selections import owned_selections

PREFIX = "duckdb:"


async def _saved_connections(user_id: UUID):
    async for selection in owned_selections(user_id):
        yield (
            {
                "name": PREFIX + str(selection.dataset_id),
                "provider": "duckdb",
                "allowed_tables": list(selection.tables),
                "max_rows": None,
                "allow_writes": False,
                "description": selection.source.name,
                "origin": "dataset",
            },
            str(selection.source),
        )


async def list_connections(user_id: UUID) -> list[dict]:
    """List only active, owned Dataset connections without local file paths."""
    return [connection async for connection, _ in _saved_connections(user_id)]


async def get_connection(user_id: UUID, name: str) -> dict:
    """Resolve the live scope; the executor validates and opens the source."""
    async for connection, source in _saved_connections(user_id):
        if connection["name"] == name:
            return {**connection, "connection_string": source}
    raise ToolConnectionNotFoundError(f"No authorized DuckDB Dataset named '{name}'.")
