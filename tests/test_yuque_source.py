from cognee_yuque_connector.client import Repository
from cognee_yuque_connector.source import discover, document_rows


def test_refresh_ingests_published_last_page_with_its_source_link():
    class Source:
        def repositories(self):
            return [Repository("7", "Design", "example/design")]

        def run(self, *args):
            if args[:2] == ("list", "docs"):
                assert args[2] == "example/design"
                offset = int(args[args.index("--offset") + 1])
                pages = [
                    [{"id": 11, "published_at": None}],
                    [
                        {
                            "id": 12,
                            "published_at": "2026-12-01",
                            "title": "Latest design",
                            "url": "https://example.org/design/latest",
                        }
                    ],
                ]
                return pages[offset] if offset < len(pages) else []
            assert args == ("show", "doc", "--id", "12", "--format", "md")
            return {
                "id": 12,
                "published_at": "2026-12-01",
                "body": "The chosen route is cobalt.",
            }

    client = Source()
    inventory = discover(client, ["7"])
    assert list(document_rows(client, inventory, {}, {})) == [
        {
            "id": "12",
            "title": "Latest design",
            "url": "https://example.org/design/latest",
            "content": "The chosen route is cobalt.",
            "_deleted": False,
        }
    ]
