import subprocess
import sys

import duckdb
import pytest
from cognee_duckdb_adapter.database import discover, open_database, quote_relation


def test_discover_tables_and_parquet_views(tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    path = tmp_path / "sample.duckdb"
    parquet = tmp_path / "sample.parquet"
    with duckdb.connect(str(path)) as db:
        db.execute("create schema billing")
        db.execute("create table billing.payments(id integer, amount decimal(12,2))")
        db.execute("insert into billing.payments values (1, 1.25), (2, 2.75)")
        db.execute(f"copy billing.payments to '{parquet}' (format parquet)")
        db.execute(
            f"create view billing.history as select * from read_parquet('{parquet}')"
        )
    relations = {table.id: table for table in discover(path)}
    assert [(r.records, r.columns) for r in relations.values()] == [(2, 2), (2, 2)]
    assert set(relations) == {"billing.history", "billing.payments"}
    assert relations["billing.history"].latest_update is None
    with duckdb.connect(str(path)) as writer:
        writer.execute("insert into billing.payments values (3, 3.25)")
    assert {r.id: r.records for r in discover(path)}["billing.payments"] == 3


def test_database_path_and_read_only(tmp_path, monkeypatch):
    root = tmp_path / "allowed"
    root.mkdir()
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(root))
    path = root / "demo.duckdb"
    with duckdb.connect(str(path)) as writer:
        writer.execute("create table x(i int)")
    with pytest.raises(ValueError, match="read-only"), open_database(path) as db:
        db.execute("insert into x values (1)")
    with pytest.raises(ValueError, match="outside"):
        discover(tmp_path / "outside.duckdb")
    with pytest.raises(ValueError, match="missing"):
        discover(root / "missing.duckdb")
    assert quote_relation("main.x") == '"main"."x"'


def test_di_import_time_is_labeled_as_import(tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    path = tmp_path / "di.duckdb"
    with duckdb.connect(str(path)) as db:
        db.execute("create table facts(id int)")
        db.execute("create table _diimporter_dataset(table_name varchar)")
        db.execute("insert into _diimporter_dataset values ('facts')")
        db.execute(
            "create table _diimporter_batches(state varchar, committed_at timestamptz)"
        )
        db.execute(
            "insert into _diimporter_batches values ('committed', '2026-01-01T00:00:00Z'), ('failed', '2026-01-03T00:00:00Z')"
        )
    tables = {r.id: r for r in discover(path)}
    assert tables["main.facts"].latest_update.startswith("2026-01-01")
    assert tables["main.facts"].update_kind == "Latest import"
    assert tables["main._diimporter_batches"].latest_update is None


def test_missing_parquet_view_names_source(tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    path = tmp_path / "sample.duckdb"
    parquet = tmp_path / "history.parquet"
    with duckdb.connect(str(path)) as db:
        db.execute(f"copy (select 1 as id) to '{parquet}' (format parquet)")
        db.execute(f"create view history as select * from read_parquet('{parquet}')")
    parquet.unlink()
    with pytest.raises(ValueError, match="sample.duckdb"):
        discover(path)


def test_writer_lock_is_reported_and_reader_releases_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    path = tmp_path / "sample.duckdb"
    with duckdb.connect(str(path)) as db:
        db.execute("create table sample(id int)")
    assert discover(path)[0].records == 0
    writer = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import duckdb, sys; db = duckdb.connect(sys.argv[1]); print('ready', flush=True); sys.stdin.read()",
            str(path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert writer.stdout.readline().strip() == "ready"
        with pytest.raises(ValueError, match="sample.duckdb.*[Ll]ock"):
            discover(path)
    finally:
        writer.stdin.close()
        writer.wait(timeout=10)
    assert discover(path)[0].records == 0


def test_available_sources_skips_invalid_symlink(tmp_path, monkeypatch):
    from cognee_duckdb_adapter.database import available_sources

    monkeypatch.setenv("DUCKDB_SOURCE_ROOTS", str(tmp_path))
    source = tmp_path / "valid.duckdb"
    with duckdb.connect(str(source)) as db:
        db.execute("create table sample(id int)")
    wrong = tmp_path / "wrong.txt"
    wrong.write_text("not a database")
    (tmp_path / "invalid.duckdb").symlink_to(wrong)
    assert available_sources() == [str(source)]
