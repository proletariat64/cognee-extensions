from cognee_yuque_connector.client import Repository, YuqueError
from cognee_yuque_connector.source import discover, document_rows

PUBLISHED = "2026-12-01T10:00:00Z"


class Books:
    def __init__(self, ids):
        self.ids = ids
        self.unpublished = set()
        self.fail = False
        self.fetched = []

    def repositories(self):
        return [
            Repository(book, f"Book {book}", f"owner/{book}")
            for book in sorted(self.ids)
        ]

    def run(self, *args):
        if args[:2] == ("show", "doc"):
            self.fetched.append(args[3])
            return {
                "id": int(args[3]),
                "body": f"Body {args[3]}",
                "published_at": PUBLISHED,
            }
        offset = int(args[args.index("--offset") + 1])
        if self.fail and offset > 0:
            raise YuqueError("Listing page unavailable")
        book = args[2].split("/")[1]
        return [
            {
                "id": doc,
                "title": f"Doc {doc}",
                "url": f"https://example.org/{book}/{doc}",
                "published_at": None if doc in self.unpublished else PUBLISHED,
            }
            for doc in self.ids[book][offset : offset + 1]
        ]


def test_include_then_exclude_imports_only_the_remainder():
    cli = Books({"1": [11, 12, 13], "2": [21]})
    rules = {"1": {"include": ["11", "12"], "exclude": ["12"]}}
    inventory = discover(cli, ["1", "2"], rules=rules)
    assert {doc.id for doc in inventory} == {"11", "21"}
    rows = list(document_rows(cli, inventory, {}, {}))
    assert [row["id"] for row in rows] == ["11", "21"]
    assert cli.fetched == ["11", "21"]


def test_empty_include_admits_all_published_documents_and_exclude_subtracts():
    cli = Books({"1": [11, 12, 13]})
    rules = {"1": {"include": [], "exclude": ["12"]}}
    inventory = discover(cli, ["1"], rules=rules)
    assert {doc.id for doc in inventory} == {"11", "13"}


def test_unfiltered_subscription_keeps_its_current_scope():
    cli = Books({"1": [11, 12], "2": [21]})
    inventory = discover(cli, ["1", "2"], rules={"3": {"include": ["99"]}})
    assert {doc.id for doc in inventory} == {"11", "12", "21"}


def test_include_never_admits_unpublished_documents():
    cli = Books({"1": [11, 12]})
    cli.unpublished = {12}
    rules = {"1": {"include": ["11", "12"], "exclude": []}}
    inventory = discover(cli, ["1"], rules=rules)
    assert [doc.id for doc in inventory] == ["11"]


def test_narrowing_rules_leave_scope_on_the_next_successful_refresh():
    cli = Books({"1": [11, 12, 13]})
    state, knowledge = {}, {}

    def refresh(rules):
        inventory = discover(cli, ["1"], rules=rules)
        for row in document_rows(cli, inventory, state, {}):
            if row["_deleted"]:
                del knowledge[row["id"]]
            else:
                knowledge[row["id"]] = row["content"]

    refresh(None)
    assert knowledge == {"11": "Body 11", "12": "Body 12", "13": "Body 13"}

    cli.fail = True
    try:
        refresh({"1": {"include": [], "exclude": ["12"]}})
        raise AssertionError("an incomplete discovery must not change knowledge")
    except YuqueError:
        pass
    assert knowledge == {"11": "Body 11", "12": "Body 12", "13": "Body 13"}

    cli.fail = False
    cli.fetched.clear()
    refresh({"1": {"include": [], "exclude": ["12"]}})
    assert knowledge == {"11": "Body 11", "13": "Body 13"}
    assert cli.fetched == []
