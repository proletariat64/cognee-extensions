from pathlib import Path

import duckdb
import pytest
from cognee_duckdb_adapter.query import DuckdbQuery


@pytest.fixture
def source(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    path = tmp_path / "sample.duckdb"
    parquet = tmp_path / "ledger.parquet"
    with duckdb.connect(str(path)) as db:
        db.execute("create table payments(id int, day date, amount decimal(20,2))")
        db.execute(
            "insert into payments values (1, '2026-01-01', 12345678901234567.12), (2, '2026-01-02', 1.23)"
        )
        db.execute(f"copy payments to '{parquet}' (format parquet)")
        db.execute(f"create view ledger as select * from read_parquet('{parquet}')")
        db.execute("create table private(id int)")
        db.execute("insert into private values (42)")
    return path


def test_selected_schema_and_precise_join_query(source):
    query = DuckdbQuery(source, ("main.payments", "main.ledger"))
    assert set(query.schema(20)) == {"main.payments", "main.ledger"}
    rows, truncated = query.execute(
        "select count(*) n, sum(p.amount) amount from main.payments p join main.ledger l on p.id=l.id where p.day >= date '2026-01-01' and p.day < date '2026-01-02'",
        max_rows=100,
        timeout_ms=5000,
    )
    assert rows == [{"n": 1, "amount": "12345678901234567.12"}]
    assert not truncated
    assert query.execute("select * from payments where id=3", 100, 5000) == ([], False)


def test_selection_and_refresh(source):
    query = DuckdbQuery(source, ("main.payments",))
    with pytest.raises(ValueError, match="selected"):
        query.execute("select * from ledger", 100, 5000)
    with duckdb.connect(str(source)) as db:
        db.execute("insert into payments values (3, '2026-01-03', 3.00)")
    rows, _ = query.execute("select count(*) n from payments", 100, 5000)
    assert rows == [{"n": 3}]
    rows, truncated = query.execute("select id from payments order by id", 2, 5000)
    assert rows == [{"id": 1}, {"id": 2}]
    assert truncated


def test_query_cannot_read_unselected_relation(source):
    query = DuckdbQuery(source, ("main.payments",))
    with pytest.raises(ValueError, match="selected"):
        query.execute("select * from private", 100, 5000)
    with pytest.raises(ValueError, match="selected"):
        query.execute(
            "select * from payments where id in (select id from private)", 100, 5000
        )
    assert query.execute(
        "with p as (select * from main.payments) select count(*) n from p", 100, 5000
    )[0] == [{"n": 2}]


def test_quoted_schema_and_table_names_are_distinct(source):
    from cognee_duckdb_adapter.database import discover

    with duckdb.connect(str(source)) as db:
        db.execute('create schema "a.b"')
        db.execute('create schema "a"')
        db.execute('create table "a.b".c(id int)')
        db.execute('insert into "a.b".c values (1)')
        db.execute('create table a."b.c"(id int)')
        db.execute('insert into a."b.c" values (2)')
    relations = {(r.schema, r.name): r.id for r in discover(source)}
    first = relations[("a.b", "c")]
    second = relations[("a", "b.c")]
    assert first != second
    query = DuckdbQuery(source, (first,))
    assert set(query.schema(10)) == {'"a.b".c'}
    assert query.execute('select id from "a.b".c', 10, 5000)[0] == [{"id": 1}]
    with pytest.raises(ValueError, match="selected"):
        query.execute('select id from a."b.c"', 10, 5000)


def test_identifier_matching_uses_duckdb_ascii_rules(source):
    from cognee_duckdb_adapter.database import relation_id

    with duckdb.connect(str(source)) as db:
        db.execute('create table "Ü"(id int)')
        db.execute('insert into "Ü" values (1)')
        db.execute('create table "ü"(id int)')
        db.execute('insert into "ü" values (2)')
    query = DuckdbQuery(source, (relation_id("main", "Ü"),))
    assert query.execute('select id from main."Ü"', 10, 5000)[0] == [{"id": 1}]
    with pytest.raises(ValueError, match="selected"):
        query.execute('select id from main."ü"', 10, 5000)
