import sys

import pytest
from cognee_yuque_connector.client import Repository, YuqueCLI, YuqueError
from cognee_yuque_connector.source import discover, document_rows


class DesignRepositories:
    def __init__(self):
        self.ids = {"owner/a": [1, 2], "owner/b": [3]}
        self.fail = False

    def repositories(self):
        return [
            Repository("a", "Product design", "owner/a"),
            Repository("b", "Architecture", "owner/b"),
        ]

    def run(self, *args):
        if args[:2] == ("show", "doc"):
            return {
                "id": int(args[3]),
                "body": f"Published design {args[3]}",
                "published_at": "2026-12-01T10:00:00Z",
            }
        namespace = args[2]
        offset = int(args[args.index("--offset") + 1])
        if self.fail and (namespace, offset) == ("owner/b", 1):
            raise YuqueError("Later page unavailable")
        return [
            {
                "id": doc,
                "title": f"Design {doc}",
                "url": f"https://example.org/{namespace}/{doc}",
                "published_at": "2026-12-01T10:00:00Z",
            }
            for doc in self.ids[namespace][offset : offset + 1]
        ]


def test_failed_later_page_preserves_knowledge_until_a_successful_refresh():
    cli = DesignRepositories()
    state, knowledge = {}, {}

    def refresh(selection):
        documents = discover(cli, selection)
        for row in document_rows(cli, documents, state, {}):
            if row["_deleted"]:
                del knowledge[row["id"]]
            else:
                knowledge[row["id"]] = row["content"]

    refresh(["a", "b"])
    expected = {
        "1": "Published design 1",
        "2": "Published design 2",
        "3": "Published design 3",
    }
    assert knowledge == expected

    cli.ids["owner/a"] = [1]
    cli.fail = True
    with pytest.raises(YuqueError, match="Later page unavailable"):
        refresh(["a", "b"])
    assert knowledge == expected

    cli.fail = False
    refresh(["a", "b"])
    assert knowledge == {"1": "Published design 1", "3": "Published design 3"}
    refresh([])
    assert knowledge == {}
    refresh(["b"])
    assert knowledge == {"3": "Published design 3"}


def test_repeated_repository_page_aborts_discovery(tmp_path):
    executable = tmp_path / "yuque"
    executable.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "offset = int(sys.argv[sys.argv.index('--offset') + 1])\n"
        "if offset > 1: sys.exit(1)\n"
        'print(\'[{"id":1,"name":"Design","namespace":"owner/a"}]\')\n'
    )
    executable.chmod(0o755)
    with pytest.raises(YuqueError, match="repeated a repository"):
        discover(YuqueCLI(str(executable)), ["1"])
