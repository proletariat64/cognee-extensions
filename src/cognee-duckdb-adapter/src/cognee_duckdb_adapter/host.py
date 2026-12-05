"""Cognee Dataset connection endpoints for the local DuckDB extension."""

import asyncio
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Annotated
from uuid import UUID

from cognee.modules.data.methods.create_authorized_dataset import (
    create_authorized_dataset,
)
from cognee.modules.data.methods.get_dataset import get_dataset
from cognee.modules.data.methods.get_unique_dataset_id import get_unique_dataset_id
from cognee.modules.integrations.credentials import (
    CrossUserConflictError,
    get_active_credential_for_user,
    upsert_credential,
)
from cognee.modules.users.methods import get_authenticated_user
from cognee.modules.users.methods.get_default_user import get_default_user
from cognee.modules.users.models import User
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from .database import available_sources, discover, source_path
from .selections import (
    PROVIDER,
    Selection,
    credential_selection,
    owned_selections,
    selection_lock,
)

PREFIX = "/api/v1/integrations/duckdb"
DATASET_PREFIX = "/api/v1/datasets/{dataset_id}/duckdb"
CurrentUser = Annotated[User, Depends(get_authenticated_user)]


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


async def get_selection(user: User, dataset_id: UUID) -> Selection:
    """Resolve only the current owner's saved DuckDB Dataset selection."""
    async for selection in owned_selections(user.id):
        if selection.dataset_id == dataset_id:
            return selection
    raise HTTPException(404, "DuckDB Dataset not found.")


def _source_or_error(source: str) -> Path:
    try:
        return source_path(source)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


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
    path = _source_or_error(source)
    async with selection_lock(path):
        return await _save_locked(user, path, tables, existing_id)


async def _save_locked(
    user: User, path: Path, tables: list[str], existing_id: UUID | None
):
    inventory = await _inventory(path)
    selected = _validate_tables(tables, inventory)
    account = _source_id(path)
    name = f"duckdb_{path.stem}_{account[:8]}"
    credential = await get_active_credential_for_user(user.id, PROVIDER, account)
    prior = credential_selection(credential) if credential else None
    dataset = await get_dataset(user.id, prior.dataset_id) if prior else None
    dataset_id = dataset.id if dataset else await get_unique_dataset_id(name, user)
    if not dataset and await get_dataset(user.id, dataset_id):
        raise HTTPException(409, "The DuckDB Dataset name is already in use.")
    if existing_id is not None and dataset_id != existing_id:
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
                "dataset_id": str(dataset_id),
            },
        )
    except CrossUserConflictError as error:
        raise HTTPException(
            409, "Another Cognee owner has connected this source."
        ) from error
    # Save the connection before creating the native Dataset. If that creation
    # fails, the unresolved credential is invisible to normal selection and can
    # be retried without leaving an empty Dataset or losing an existing graph.
    if dataset is None:
        created = await create_authorized_dataset(name, user)
        if created.id != dataset_id:
            raise HTTPException(409, "DuckDB Dataset identity changed.")
    if dataset is not None:
        from .temporal_host import reconcile_removed_relations

        await reconcile_removed_relations(user, Selection(path, selected, dataset_id))
    return {
        "source": str(path),
        "dataset_id": str(dataset_id),
        "selected": selected,
        "tables": inventory,
    }


def install(app: FastAPI) -> None:
    @app.get(PREFIX + "/sources", tags=["integrations"])
    async def sources(user: CurrentUser):
        await _require_owner(user)
        return {"sources": await asyncio.to_thread(available_sources)}

    @app.get(PREFIX + "/saved-datasets", tags=["integrations"])
    async def connections(user: CurrentUser):
        return {
            "dataset_ids": [
                str(item.dataset_id) async for item in owned_selections(user.id)
            ]
        }

    @app.post(PREFIX + "/discover", tags=["integrations"])
    async def inventory(request: SourceRequest, user: CurrentUser):
        await _require_owner(user)
        path = _source_or_error(request.source)
        tables = await _inventory(path)
        credential = await get_active_credential_for_user(
            user.id, PROVIDER, _source_id(path)
        )
        selection = credential_selection(credential) if credential else None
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
