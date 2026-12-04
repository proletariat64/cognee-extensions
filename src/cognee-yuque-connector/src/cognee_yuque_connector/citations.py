"""Present selected Yuque citations in the native Cognee answer."""

import re
from urllib.parse import quote, urlsplit


def citation_name(payload: dict | None, stored_name: str) -> str:
    if not payload or not payload.get("yuque_document"):
        return stored_name
    title, url = payload.get("document_title"), payload.get("document_url")
    if not isinstance(title, str) or not isinstance(url, str):
        return stored_name
    try:
        parts = urlsplit(url)
    except ValueError:
        return stored_name
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return stored_name
    title = re.sub(r"([\\\[\]`*_<>])", r"\\\1", " ".join(title.split()))
    destination = quote(url, safe=":/?#@!$&'*+,;=%~-._")
    return f"[{title}]({destination})"
