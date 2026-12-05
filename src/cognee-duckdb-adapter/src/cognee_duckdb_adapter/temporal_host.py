"""Native Cognee DLT materialization for a selected relation and date range."""

import asyncio
from datetime import UTC, date, datetime
from uuid import UUID

import cognee
import dlt
from cognee.api.v1.datasets.datasets import datasets
from cognee.modules.data.methods.get_dataset_data import get_dataset_data
from cognee.modules.data.methods.publish_updated_data import COGNIFY_PIPELINE_NAME
from cognee.modules.pipelines.models.DataItemStatus import is_item_stamped
from cognee.tasks.ingestion.dlt_utils import SOURCE_LABEL_ATTR, load_dlt_manifest
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .host import DATASET_PREFIX, CurrentUser, Selection, get_selection
from .selections import selection_lock
from .temporal import daily_counts, event_date_columns, series_name


class BuildRequest(BaseModel):
    relation: str
    event_column: str
    start: date
    end: date


async def selected_relation(user: CurrentUser, dataset_id: UUID, relation: str):
    selection = await get_selection(user, dataset_id)
    if relation not in selection.tables:
        raise HTTPException(422, "Choose one of the saved DuckDB tables.")
    return selection


async def reconcile_removed_relations(
    user: CurrentUser, prior: Selection, selected: tuple[str, ...]
):
    """Remove only DLT series for relations leaving this saved scope."""
    removed = set(prior.tables) - set(selected)
    if not removed:
        return
    labels = {f"{prior.source.name} / {relation}" for relation in removed}
    for item in await get_dataset_data(prior.dataset_id):
        metadata = item.system_metadata or {}
        if metadata.get("source") != "dlt_source" or not metadata.get(
            "source_name", ""
        ).startswith("duckdb_daily_"):
            continue
        manifest = await load_dlt_manifest(item.raw_data_location)
        if manifest["source_label"] in labels:
            receipt = await datasets.delete_data(prior.dataset_id, item.id, user)
            if receipt["status"] != "success" or receipt["data_remaining"] is not False:
                raise HTTPException(
                    502, "Could not remove the deselected DuckDB graph series."
                )


async def build_daily_counts(
    user: CurrentUser, selection: Selection, request: BuildRequest
):
    rows = await asyncio.to_thread(
        daily_counts,
        selection.source,
        request.relation,
        request.event_column,
        request.start,
        request.end,
    )
    name = series_name(selection.dataset_id, request.relation, request.event_column)

    # A first materialization (including after deselection) replaces any
    # staging rows left by an earlier series. Existing manifests are refreshed
    # by period so facts outside the requested interval remain unchanged.
    previous = any(
        (item.system_metadata or {}).get("source_name") == name
        for item in await get_dataset_data(selection.dataset_id)
    )
    disposition = "merge" if previous else "replace"

    @dlt.resource(name=name, primary_key="period", write_disposition=disposition)
    def daily():
        for period, count in rows:
            yield {
                "period": period,
                "daily_count": count,
                "source_relation": request.relation,
                "event_column": request.event_column,
                "metric": "daily count",
            }

    resource = daily()
    setattr(
        resource, SOURCE_LABEL_ATTR, f"{selection.source.name} / {request.relation}"
    )
    added = await cognee.add(
        resource,
        dataset_id=selection.dataset_id,
        user=user,
        dlt_config={
            "primary_key": "period",
            "write_disposition": disposition,
            "temporal_columns": {name: ["period"]},
            "column_value_columns": {
                name: ["source_relation", "event_column", "metric"]
            },
        },
        incremental_loading=False,
        data_cache=False,
    )
    if added.status != "PipelineRunCompleted" or added.after_run_error:
        raise HTTPException(502, f"DuckDB fact ingestion failed: {added.status}")
    built = await cognee.cognify(datasets=[selection.dataset_id], user=user)
    run = built[selection.dataset_id]
    if run.status != "PipelineRunCompleted" or run.after_run_error:
        raise HTTPException(502, f"DuckDB graph build failed: {run.status}")
    return {
        "status": "completed",
        "facts": len(rows),
        "series": name,
        "start": request.start,
        "end": request.end,
        "refreshed_at": datetime.now(UTC),
    }


def install(app: FastAPI) -> None:
    path = DATASET_PREFIX + "/temporal"

    @app.get(path, tags=["datasets"])
    async def dates(dataset_id: UUID, relation: str, user: CurrentUser):
        selection = await selected_relation(user, dataset_id, relation)
        try:
            columns = await asyncio.to_thread(
                event_date_columns, selection.source, relation
            )
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return {"columns": columns}

    @app.get(path + "/status", tags=["datasets"])
    async def status(
        dataset_id: UUID, relation: str, event_column: str, user: CurrentUser
    ):
        selection = await selected_relation(user, dataset_id, relation)
        name = series_name(selection.dataset_id, relation, event_column)
        for item in await get_dataset_data(selection.dataset_id):
            metadata = item.system_metadata or {}
            if (
                metadata.get("source") == "dlt_source"
                and metadata.get("source_name") == name
            ):
                ready = is_item_stamped(
                    item, COGNIFY_PIPELINE_NAME, selection.dataset_id
                )
                imported_at = item.updated_at or item.created_at
                if imported_at.tzinfo is None:
                    imported_at = imported_at.replace(tzinfo=UTC)
                return {
                    "status": "ready" if ready else "pending",
                    "series": name,
                    "facts": metadata["row_count"] if ready else None,
                    "imported_at": imported_at if ready else None,
                }
        return {
            "status": "not_built",
            "series": name,
            "facts": None,
            "imported_at": None,
        }

    @app.post(path, tags=["datasets"])
    async def build(dataset_id: UUID, request: BuildRequest, user: CurrentUser):
        selection = await selected_relation(user, dataset_id, request.relation)
        async with selection_lock(selection.source):
            selection = await selected_relation(user, dataset_id, request.relation)
            try:
                return await build_daily_counts(user, selection, request)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
