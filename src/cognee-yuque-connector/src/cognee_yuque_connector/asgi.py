"""Gunicorn/Uvicorn application serving Cognee with the Yuque integration."""

from cognee.api.client import app

from .host import install

install(app)
