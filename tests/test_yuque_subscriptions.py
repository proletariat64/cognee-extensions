import pytest
from cognee_yuque_connector.subscriptions import (
    RULES_KEY,
    document_filter,
    normalize,
    parse_subscriptions,
    rules_patch,
)


def test_parse_reads_book_entries_and_skips_other_subscription_types():
    parsed = parse_subscriptions(
        {
            "subscriptions": [
                {"id": "main", "book_id": "340695", "include": ["2", "1"]},
                {"id": "notes", "type": "directory", "path": "/srv/notes"},
                {"id": "wide", "book_id": "42", "include": [], "exclude": ["7"]},
            ]
        }
    )
    assert parsed == {
        "340695": {"include": ["1", "2"], "exclude": []},
        "42": {"include": [], "exclude": ["7"]},
    }


def test_parse_rejects_malformed_entries():
    with pytest.raises(ValueError, match="book_id"):
        parse_subscriptions({"subscriptions": [{"id": "x", "include": ["1"]}]})
    with pytest.raises(ValueError, match="unique"):
        parse_subscriptions(
            {"subscriptions": [{"book_id": "1", "include": ["7", "7"]}]}
        )
    with pytest.raises(ValueError, match="duplicate book_id"):
        parse_subscriptions(
            {"subscriptions": [{"book_id": "1"}, {"book_id": "1", "exclude": ["7"]}]}
        )


def test_patch_replaces_only_imported_books_and_keeps_other_metadata():
    current = {
        "selected_repositories": ["1", "2"],
        RULES_KEY: {
            "1": {"include": ["9"], "exclude": []},
            "2": {"include": [], "exclude": ["5"]},
        },
    }
    parsed = {"2": {"include": ["3", "4"], "exclude": []}}
    patch = rules_patch(current, parsed)
    assert patch == {
        RULES_KEY: {
            "1": {"include": ["9"], "exclude": []},
            "2": {"include": ["3", "4"], "exclude": []},
        }
    }
    assert {**current, **patch}["selected_repositories"] == ["1", "2"]


def test_patch_clears_a_book_rule_with_empty_lists_and_skips_unchanged_writes():
    current = {RULES_KEY: {"1": {"include": [], "exclude": ["5"]}}}
    assert rules_patch(current, {"1": {"include": [], "exclude": []}}) == {
        RULES_KEY: {}
    }
    unchanged = rules_patch(current, {"1": {"include": [], "exclude": ["5"]}})
    assert unchanged is None


def test_normalize_rejects_malformed_stored_rules():
    with pytest.raises(ValueError, match="table keyed by book"):
        normalize(["not", "a", "table"])
    with pytest.raises(ValueError, match="only include and exclude"):
        normalize({"1": {"keep": ["7"]}})
    assert normalize(None) == {}


def test_document_filter_apply_include_then_exclude():
    rules = {"1": {"include": ["7", "8"], "exclude": ["8"]}}
    include, exclude = document_filter(rules, "1")
    assert include == frozenset({"7", "8"})
    assert exclude == frozenset({"8"})
    assert document_filter(rules, "2") == (None, frozenset())
    empty_include, empty_exclude = document_filter(
        {"3": {"include": [], "exclude": ["4"]}}, "3"
    )
    assert empty_include is None
    assert empty_exclude == frozenset({"4"})
