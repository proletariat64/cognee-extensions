"""Cognee host app with the DuckDB extension."""

from cognee.api.client import app

from .host import install

install(app)
