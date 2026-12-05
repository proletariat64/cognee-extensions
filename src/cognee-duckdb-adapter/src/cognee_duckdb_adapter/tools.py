"""Expose saved DuckDB Dataset selections as native Cognee tool connections."""

from uuid import UUID

from cognee.modules.data.methods.get_dataset import get_dataset
from cognee.modules.integrations.credentials import list_active_credentials_for_provider
from cognee.modules.tools.errors import ToolConnectionNotFoundError
from cognee.modules.users.methods.get_default_user import get_default_user

PREFIX = "duckdb:"


async def _saved_connections(user_id: UUID):
    # Use the same ownership boundary as the Integrations connection. Resolve
    # the current selection on every Recall; deleting the native Dataset also
    # makes its Tool Connection unavailable.
    if (await get_default_user()).id != user_id:
        return
    for credential in await list_active_credentials_for_provider(user_id, "duckdb"):
        metadata = credential.provider_metadata
        dataset_id = UUID(metadata["dataset_id"])
        if await get_dataset(user_id, dataset_id):
            yield (
                {
                    "name": PREFIX + str(dataset_id),
                    "provider": "duckdb",
                    "allowed_tables": metadata["tables"],
                    "max_rows": None,
                    "allow_writes": False,
                    "description": credential.account_label,
                    "origin": "dataset",
                },
                metadata["source"],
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
