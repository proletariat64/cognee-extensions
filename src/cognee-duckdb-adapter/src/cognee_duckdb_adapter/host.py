"""Cognee Dataset connection endpoints for the local DuckDB extension."""

import asyncio
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated
from uuid import UUID

from cognee.modules.data.methods.create_authorized_dataset import (
    create_authorized_dataset,
)
from cognee.modules.data.methods.get_dataset import get_dataset
from cognee.modules.integrations.credentials import (
    CrossUserConflictError,
    get_active_credential_for_user,
    list_active_credentials_for_provider,
    upsert_credential,
)
from cognee.modules.users.methods import get_authenticated_user
from cognee.modules.users.methods.get_default_user import get_default_user
from cognee.modules.users.models import User
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from .database import available_sources, discover, source_path

PROVIDER = "duckdb"
PREFIX = "/api/v1/integrations/duckdb"
DATASET_PREFIX = "/api/v1/datasets/{dataset_id}/duckdb"
CurrentUser = Annotated[User, Depends(get_authenticated_user)]


@dataclass(frozen=True)
class Selection:
    source: Path
    tables: tuple[str, ...]
    dataset_id: UUID


class SourceRequest(BaseModel):
    source: str


class SaveRequest(SourceRequest):
    tables: list[str]


class TablesRequest(BaseModel):
    tables: list[str]


async def _require_owner(user: User):
    if user.id != (await get_default_user()).id:
        raise HTTPException(403, "DuckDB sources belong to the local Cognee owner.")


def _source_id(source: Path) -> str:
    return sha256(str(source).encode()).hexdigest()


def _configuration(credential) -> Selection:
    metadata = credential.provider_metadata
    try:
        source = source_path(metadata["source"])
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return Selection(source, tuple(metadata["tables"]), UUID(metadata["dataset_id"]))


async def get_selection(user: User, dataset_id: UUID) -> Selection:
    """Resolve only the current owner's saved DuckDB Dataset selection."""
    if not await get_dataset(user.id, dataset_id):
        raise HTTPException(404, "Dataset not found.")
    for credential in await list_active_credentials_for_provider(user.id, PROVIDER):
        if credential.provider_metadata.get("dataset_id") == str(dataset_id):
            await _require_owner(user)
            return _configuration(credential)
    raise HTTPException(404, "DuckDB Dataset not found.")


async def _inventory(source: Path | str) -> list[dict]:
    try:
        return [
            dict(asdict(table), id=table.id)
            for table in await asyncio.to_thread(discover, source)
        ]
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


def _validate_tables(tables: list[str], inventory: list[dict]) -> tuple[str, ...]:
    available = {table["id"] for table in inventory}
    if any(table not in available for table in tables):
        raise HTTPException(422, "Choose tables from the discovered relations.")
    return tuple(dict.fromkeys(tables))


async def _save(
    user: User, source: str, tables: list[str], existing_id: UUID | None = None
):
    await _require_owner(user)
    inventory = await _inventory(source)
    path = source_path(source)
    selected = _validate_tables(tables, inventory)
    account = _source_id(path)
    name = f"duckdb_{path.stem}_{account[:8]}"
    dataset = await create_authorized_dataset(name, user)
    if existing_id is not None and dataset.id != existing_id:
        raise HTTPException(409, "DuckDB Dataset connection changed.")
    try:
        await upsert_credential(
            provider=PROVIDER,
            user_id=user.id,
            provider_account_id=account,
            account_label=path.name,
            auth_type="local",
            token_payload={},
            provider_metadata={
                "source": str(path),
                "tables": list(selected),
                "dataset_id": str(dataset.id),
            },
        )
    except CrossUserConflictError as error:
        raise HTTPException(
            409, "Another Cognee owner has connected this source."
        ) from error
    return {
        "source": str(path),
        "dataset_id": str(dataset.id),
        "selected": selected,
        "tables": inventory,
    }


def install(app: FastAPI) -> None:
    @app.get(PREFIX + "/sources", tags=["integrations"])
    async def sources(user: CurrentUser):
        await _require_owner(user)
        return {"sources": await asyncio.to_thread(available_sources)}

    @app.post(PREFIX + "/discover", tags=["integrations"])
    async def inventory(request: SourceRequest, user: CurrentUser):
        await _require_owner(user)
        tables = await _inventory(request.source)
        path = source_path(request.source)
        credential = await get_active_credential_for_user(
            user.id, PROVIDER, _source_id(path)
        )
        selection = _configuration(credential) if credential else None
        if selection and not await get_dataset(user.id, selection.dataset_id):
            selection = None
        return {
            "source": str(path),
            "tables": tables,
            "dataset_id": str(selection.dataset_id) if selection else None,
            "selected": selection.tables if selection else [],
        }

    @app.post(PREFIX + "/connect", tags=["integrations"])
    async def connect(request: SaveRequest, user: CurrentUser):
        return await _save(user, request.source, request.tables)

    @app.get(DATASET_PREFIX, tags=["datasets"])
    async def dataset(dataset_id: UUID, user: CurrentUser):
        selection = await get_selection(user, dataset_id)
        return {
            "source": str(selection.source),
            "dataset_id": str(dataset_id),
            "selected": selection.tables,
            "tables": await _inventory(selection.source),
        }

    @app.put(DATASET_PREFIX, tags=["datasets"])
    async def update(dataset_id: UUID, request: TablesRequest, user: CurrentUser):
        selection = await get_selection(user, dataset_id)
        return await _save(user, str(selection.source), request.tables, dataset_id)

    from .temporal_host import install as install_temporal

    install_temporal(app)
