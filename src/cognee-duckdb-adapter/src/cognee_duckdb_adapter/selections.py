"""Authoritative saved DuckDB selections shared by Dataset and Recall."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from cognee.modules.data.methods.get_dataset import get_dataset
from cognee.modules.integrations.credentials import list_active_credentials_for_provider
from cognee.modules.users.methods.get_default_user import get_default_user

PROVIDER = "duckdb"
_source_locks: dict[Path, asyncio.Lock] = {}


def selection_lock(source: Path) -> asyncio.Lock:
    """Serialize changes to a source's saved scope with explicit graph builds."""
    return _source_locks.setdefault(source, asyncio.Lock())


@dataclass(frozen=True)
class Selection:
    source: Path
    tables: tuple[str, ...]
    dataset_id: UUID


def credential_selection(credential) -> Selection:
    metadata = credential.provider_metadata
    return Selection(
        Path(metadata["source"]),
        tuple(metadata["tables"]),
        UUID(metadata["dataset_id"]),
    )


async def owned_selections(user_id: UUID):
    """Yield saved connections whose native Dataset still belongs to the owner."""
    if (await get_default_user()).id != user_id:
        return
    for credential in await list_active_credentials_for_provider(user_id, PROVIDER):
        selection = credential_selection(credential)
        if await get_dataset(user_id, selection.dataset_id):
            yield selection
