"""Import per-book document filters into the Cognee Yuque connection.

Run inside the Cognee backend container, where the CLI session, Cognee
settings and the connection database are available:

    docker exec <backend> /app/.venv/bin/python \
        -m cognee_yuque_connector.import_subscriptions <subscriptions.toml>
"""

import argparse
import asyncio
import sys
import tomllib
from pathlib import Path

from fastapi import HTTPException

from .client import YuqueCLI, YuqueError
from .host import PROVIDER, _require_owner
from .subscriptions import RULES_KEY, parse_subscriptions, rules_patch


async def import_document_rules(path: Path):
    from cognee.modules.integrations.credentials import (
        change_provider_metadata,
        get_credential_by_account,
    )

    with path.open("rb") as handle:
        parsed = parse_subscriptions(tomllib.load(handle))
    if not parsed:
        raise YuqueError("The TOML file defines no Yuque subscriptions.")
    identity = await asyncio.to_thread(YuqueCLI().identity)
    credential = await get_credential_by_account(PROVIDER, identity.id)
    if credential is None:
        raise YuqueError("Connect Yuque in Cognee before importing document filters.")
    await _require_owner(credential.user_id)
    updated = await change_provider_metadata(
        PROVIDER, identity.id, lambda current: rules_patch(current, parsed)
    )
    if updated is None:
        raise YuqueError("The Cognee Yuque connection disappeared during import.")
    return parsed, updated.provider_metadata or {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "subscriptions", type=Path, help="TOML file with [[subscriptions]] entries"
    )
    args = parser.parse_args()
    try:
        parsed, metadata = asyncio.run(import_document_rules(args.subscriptions))
    except (OSError, ValueError, YuqueError, HTTPException) as error:
        detail = getattr(error, "detail", None) or str(error)
        print(f"Document filter import failed: {detail}", file=sys.stderr)
        return 1
    stored = metadata.get(RULES_KEY, {})
    for book_id in sorted(parsed):
        rule = stored.get(book_id)
        if rule is None:
            print(f"book {book_id}: all published documents")
        else:
            print(
                f"book {book_id}: include={len(rule['include'])}"
                f" exclude={len(rule['exclude'])}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
