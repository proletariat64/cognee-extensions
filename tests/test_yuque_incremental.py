from dataclasses import replace

import pytest
from cognee_yuque_connector.client import YuqueError
from cognee_yuque_connector.source import Document, document_rows


class Documents:
    def __init__(self):
        self.content = {"12": "The route is cobalt."}
        self.fetched = []
        self.published = {"12": "2026-12-01"}

    def run(self, *args):
        doc_id = args[3]
        self.fetched.append(doc_id)
        return {
            "id": int(doc_id),
            "body": self.content[doc_id],
            "published_at": self.published[doc_id],
        }


def test_repeated_refresh_fetches_only_the_new_publication():
    cli = Documents()
    first = Document("12", "Review", "https://example.org/review", "2026-12-01")
    cursor = {}
    (first_row,) = document_rows(cli, [first], cursor, {})
    assert first_row["content"] == "The route is cobalt."
    counts = {}
    assert list(document_rows(cli, [first], cursor, counts)) == []
    assert counts["skipped"] == 1
    assert cli.fetched == ["12"]

    cli.content["12"] = "The route is jade."
    edit = replace(first, published_at="2026-12-02")
    cli.published["12"] = edit.published_at
    assert list(document_rows(cli, [edit], cursor, {})) == [
        {
            "id": "12",
            "title": "Review",
            "url": "https://example.org/review",
            "content": "The route is jade.",
            "_deleted": False,
        }
    ]
    assert cli.fetched == ["12", "12"]


def test_publication_changes_during_body_fetch_retry_the_entire_delta():
    stable = Document("12", "Review", "https://example.org/review", "2026-12-01")
    later = Document("13", "Decision", "https://example.org/decision", "2026-12-02")
    cli = Documents()
    cli.content["13"] = "Decision."
    cli.published["13"] = "2026-12-03"
    cursor = {}
    with pytest.raises(YuqueError, match="Retry Refresh"):
        list(document_rows(cli, [stable, later], cursor, {}))
    assert cursor == {}
    assert [
        row["id"]
        for row in document_rows(
            cli, [stable, replace(later, published_at="2026-12-03")], cursor, {}
        )
    ] == ["12", "13"]
    assert cli.fetched == ["12", "13", "12", "13"]
