"""Read published documents in the repositories selected for a connection."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .client import YuqueCLI, YuqueError
from .subscriptions import document_filter


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    url: str
    published_at: str


def discover(
    cli: YuqueCLI,
    selected: list[str],
    check_active: Callable[[], None] | None = None,
    rules: dict | None = None,
) -> list[Document]:
    """Finish the whole filtered inventory before allowing any knowledge to change."""
    if not selected:
        return []
    repositories = {repo.id: repo for repo in cli.repositories()}
    inventory = []
    seen_ids = set()
    for repo_id in selected:
        include, exclude = document_filter(rules, repo_id)
        if repo_id not in repositories:
            raise YuqueError(
                "A selected Yuque repository is unavailable. Check access and retry."
            )
        offset = 0
        while True:
            if check_active:
                check_active()
            page = cli.run(
                "list",
                "docs",
                repositories[repo_id].namespace,
                "--offset",
                str(offset),
                "--limit",
                "20",
            )
            if not isinstance(page, list):
                raise YuqueError("Expected a document list from Yuque.")
            if not page:
                break
            for item in page:
                if not isinstance(item, dict) or type(item.get("id")) is not int:
                    raise YuqueError("Invalid document identity in Yuque inventory.")
                doc_id = str(item["id"])
                if doc_id in seen_ids:
                    raise YuqueError(
                        "Yuque inventory repeated a document. Retry Refresh."
                    )
                seen_ids.add(doc_id)
                if "published_at" not in item:
                    raise YuqueError(
                        "Missing publication information in Yuque inventory."
                    )
                if item["published_at"] is None:
                    continue
                if (include is not None and doc_id not in include) or (
                    doc_id in exclude
                ):
                    continue
                if not all(
                    isinstance(item.get(k), str) and item[k]
                    for k in ("published_at", "title", "url")
                ):
                    raise YuqueError(
                        "Missing published document metadata in Yuque inventory."
                    )
                inventory.append(
                    Document(doc_id, item["title"], item["url"], item["published_at"])
                )
            offset += len(page)
    return inventory


def document_rows(
    cli: YuqueCLI, inventory: list[Document], state: dict, stats: dict[str, int]
) -> Iterator[dict]:
    previous = state.get("documents", {})
    current = {}
    for doc in inventory:
        signature = {
            "published_at": doc.published_at,
            "title": doc.title,
            "url": doc.url,
        }
        current[doc.id] = signature
        if previous.get(doc.id) == signature:
            stats["skipped"] = stats.get("skipped", 0) + 1
            continue
        detail = cli.run("show", "doc", "--id", doc.id, "--format", "md")
        if not isinstance(detail, dict) or str(detail.get("id")) != doc.id:
            raise YuqueError("Yuque returned a different document. Retry Refresh.")
        if detail.get("published_at") != doc.published_at:
            raise YuqueError("Yuque publication changed during sync. Retry Refresh.")
        body = detail.get("body")
        if not isinstance(body, str):
            raise YuqueError("Yuque did not return the published Markdown body.")
        yield {
            "id": doc.id,
            "title": doc.title,
            "url": doc.url,
            "content": body,
            "_deleted": False,
        }
    for doc_id in sorted(previous.keys() - current.keys()):
        stats["deleted"] = stats.get("deleted", 0) + 1
        yield {"id": doc_id, "_deleted": True}
    state["documents"] = current


def yuque_source(cli, inventory, resource_name, check_active, *, account_id: str):
    """Build a native merge resource for the connection's complete published inventory."""
    import dlt
    from cognee.tasks.ingestion import dlt_utils

    stats = {"scanned": len(inventory)}

    @dlt.resource(
        name=resource_name,
        primary_key="id",
        write_disposition="merge",
        columns={"_deleted": {"data_type": "bool", "hard_delete": True}},
    )
    def documents():
        state = dlt.current.resource_state()
        yield from dlt_utils.guarded_rows(
            document_rows(cli, inventory, state, stats), check_active
        )

        # An exception raised before DLT finishes extraction discards the staged
        # rows, tombstones and cursor together.
        cli.require_account(account_id)

    resource = documents()
    setattr(resource, dlt_utils.DOCUMENT_SOURCE_ATTR, "yuque")
    setattr(resource, dlt_utils.PIPELINE_SCOPE_ATTR, resource_name)
    resource.cognee_sync_stats = stats
    return resource
