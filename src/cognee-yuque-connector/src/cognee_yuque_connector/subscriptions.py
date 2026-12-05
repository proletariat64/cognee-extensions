"""Per-book document filter rules imported from a subscriptions TOML file."""


class InvalidSubscription(TypeError, ValueError):
    """A subscriptions entry or stored rule that cannot be interpreted."""


RULES_KEY = "document_rules"
_ID_FIELDS = ("include", "exclude")


def _document_ids(value, label, field):
    if (
        not isinstance(value, list)
        or any(not isinstance(item, str) or not item.strip() for item in value)
        or len(set(value)) != len(value)
    ):
        raise InvalidSubscription(
            f"{label}: {field} must be a list of unique nonempty strings"
        )
    return sorted(value)


def parse_subscriptions(data: dict) -> dict:
    """Read [[subscriptions]] entries keyed by book_id; non-Yuque types are skipped."""
    rows = data.get("subscriptions")
    if rows is None:
        return {}
    if not isinstance(rows, list):
        raise InvalidSubscription("subscriptions must be an array of tables")
    parsed: dict[str, dict] = {}
    for position, row in enumerate(rows):
        if not isinstance(row, dict):
            raise InvalidSubscription(
                f"subscriptions[{position}]: entry must be a table"
            )
        label = f"subscriptions[{position}]"
        if isinstance(row.get("id"), str) and row["id"].strip():
            label = f"subscription {row['id']}"
        kind = row.get("type", "yuque")
        if not isinstance(kind, str):
            raise InvalidSubscription(f"{label}: type must be a string")
        if kind != "yuque":
            continue
        book_id = row.get("book_id")
        if not isinstance(book_id, str) or not book_id.strip():
            raise InvalidSubscription(
                f"{label}: yuque subscription requires a book_id string"
            )
        if book_id in parsed:
            raise InvalidSubscription(f"{label}: duplicate book_id {book_id}")
        parsed[book_id] = {
            field: _document_ids(row.get(field, []), label, field)
            for field in _ID_FIELDS
        }
    return parsed


def normalize(value) -> dict:
    """Validate stored provider_metadata rules into {book_id: {include, exclude}}."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InvalidSubscription("document rules must be a table keyed by book ID")
    rules: dict[str, dict] = {}
    for book_id, rule in value.items():
        label = f"book {book_id}"
        if not isinstance(book_id, str) or not book_id.strip():
            raise InvalidSubscription("document rule keys must be nonempty book IDs")
        if not isinstance(rule, dict) or not set(rule) <= set(_ID_FIELDS):
            raise InvalidSubscription(
                f"{label}: rule must define only include and exclude"
            )
        rules[book_id] = {
            field: _document_ids(rule.get(field, []), label, field)
            for field in _ID_FIELDS
        }
    return rules


def rules_patch(current: dict, parsed: dict) -> dict | None:
    """Replace rules for the imported books; other books and keys are preserved."""
    stored = normalize(current.get(RULES_KEY))
    updated = dict(stored)
    for book_id, rule in parsed.items():
        if rule["include"] or rule["exclude"]:
            updated[book_id] = rule
        else:
            updated.pop(book_id, None)
    if updated == stored:
        return None
    return {RULES_KEY: updated}


def document_filter(rules: dict | None, book_id: str):
    """Return the (include, exclude) membership sets applied to one book."""
    rule = (rules or {}).get(book_id)
    if not rule:
        return None, frozenset()
    return frozenset(rule["include"]) or None, frozenset(rule["exclude"])
