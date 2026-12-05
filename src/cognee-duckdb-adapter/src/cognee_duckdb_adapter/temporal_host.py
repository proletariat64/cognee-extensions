"""Native Cognee DLT materialization for a selected relation and date range."""

import asyncio
from datetime import date
from hashlib import sha256
from uuid import UUID

import cognee
import dlt
from cognee.tasks.ingestion.dlt_utils import SOURCE_LABEL_ATTR
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .host import DATASET_PREFIX, CurrentUser, Selection, get_selection
from .temporal import daily_counts, event_date_columns


class BuildRequest(BaseModel):
    relation: str
    event_column: str
    start: date
    end: date


def series_name(selection: Selection, request: BuildRequest) -> str:
    """Stable native source identity for a daily metric over a relation."""
    identity = f"{selection.dataset_id}:{request.relation}:{request.event_column}"
    return f"duckdb_daily_{sha256(identity.encode()).hexdigest()[:32]}"


async def selected_relation(user: CurrentUser, dataset_id: UUID, relation: str):
    selection = await get_selection(user, dataset_id)
    if relation not in selection.tables:
        raise HTTPException(422, "Choose one of the saved DuckDB tables.")
    return selection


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
    name = series_name(selection, request)

    @dlt.resource(name=name, primary_key="period", write_disposition="replace")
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
            "write_disposition": "replace",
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
    return {"status": "completed", "facts": len(rows), "series": name}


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

    @app.post(path, tags=["datasets"])
    async def build(dataset_id: UUID, request: BuildRequest, user: CurrentUser):
        selection = await selected_relation(user, dataset_id, request.relation)
        try:
            return await build_daily_counts(user, selection, request)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
