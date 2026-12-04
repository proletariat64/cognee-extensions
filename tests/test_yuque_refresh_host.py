"""Exercise the host's actual DLT document contract inside the pinned Cognee image."""

import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("dlt"), "requires the Cognee host")
class FirstRefresh(unittest.TestCase):
    def test_document_source_flows_through_cognee_document_ingestion(self):
        from cognee.tasks.ingestion import dlt_utils
        from cognee_yuque_connector.client import YuqueCLI
        from cognee_yuque_connector.source import Document, yuque_source

        class CLI(YuqueCLI):
            def run(self, *args):
                if args == ("whoami",):
                    return {"id": 1, "name": "Owner"}
                return {
                    "id": 18,
                    "published_at": "2026-11-01",
                    "body": "This milestone is on Friday.",
                }

        documents = [
            Document("18", "设计稿", "https://example.org/design/review", "2026-11-01")
        ]
        source = yuque_source(
            CLI(), documents, "yuque_test_scope", lambda: None, account_id="1"
        )
        self.assertEqual(getattr(source, dlt_utils.DOCUMENT_SOURCE_ATTR), "yuque")
        self.assertEqual(
            getattr(source, dlt_utils.PIPELINE_SCOPE_ATTR), "yuque_test_scope"
        )
        self.assertEqual(
            list(source),
            [
                {
                    "id": "18",
                    "title": "设计稿",
                    "url": "https://example.org/design/review",
                    "content": "This milestone is on Friday.",
                    "_deleted": False,
                }
            ],
        )

    def test_answer_evidence_links_the_yuque_title_for_the_selected_chunk(self):
        from cognee.modules.retrieval.utils.references import format_chunk_references

        chunk = {
            "id": "chunk",
            "document_id": "source",
            "chunk_index": 0,
            "document_name": "text_12.txt",
            "text": "The cobalt milestone is Friday.",
            "document_title": "设计 [A]",
            "document_url": "https://example.org/notes/(18)",
            "yuque_document": True,
        }
        evidence = format_chunk_references([chunk], answer="Cobalt is the milestone.")
        self.assertIn(r"[设计 \[A\]](https://example.org/notes/%2818%29)", evidence)
        self.assertIn("data_id: source, chunk_id: chunk", evidence)
        chunk.pop("yuque_document")
        self.assertIn("text_12.txt", format_chunk_references([chunk], answer="Cobalt"))


@unittest.skipUnless(find_spec("dlt"), "requires the Cognee host")
class IncrementalRefresh(unittest.IsolatedAsyncioTestCase):
    async def test_staged_corpus_replays_replaces_and_removes_published_documents(self):
        from importlib import import_module
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch

        import dlt
        from cognee_yuque_connector.client import YuqueCLI
        from cognee_yuque_connector.source import Document, yuque_source

        ingest = import_module("cognee.tasks.ingestion.ingest_dlt_source")
        factory = dlt.pipeline

        class CLI(YuqueCLI):
            fetched = 0
            account = 1
            switch_after_fetch = False
            published_at = "2026-11-01"
            body = "Cobalt."

            def run(self, *args):
                if args == ("whoami",):
                    return {"id": self.account, "name": "Fixture user"}
                self.fetched += 1
                if self.switch_after_fetch:
                    self.account = 2
                return {"id": 18, "published_at": self.published_at, "body": self.body}

        cli = CLI()

        async def refresh(present=True):
            doc = Document(
                "18", "Review", "https://example.org/review", cli.published_at
            )
            source = yuque_source(
                cli,
                [doc] if present else [],
                "yuque_document_scope",
                lambda: None,
                account_id="1",
            )
            result = await ingest.ingest_dlt_source(
                source,
                "yuque_dataset",
                primary_key="id",
                write_disposition="merge",
                max_rows_per_table=0,
            )
            # After removing the last document, its table must remain in the snapshot
            # so Cognee can forget the orphan and retry a previous cleanup failure.
            self.assertIn("yuque_document_scope", result.loaded_tables)
            return [(row.primary_key_value, row.row_data["content"]) for row in result]

        with TemporaryDirectory() as tmp:
            config = SimpleNamespace(
                db_provider="sqlite",
                db_path=tmp,
                db_host="",
                db_port=0,
                db_username="",
                db_password="",
            )
            with (
                patch.object(ingest, "get_relational_config", return_value=config),
                patch.object(
                    ingest,
                    "get_dlt_destination",
                    lambda dlt_db_name: dlt.destinations.sqlalchemy(
                        credentials={
                            "database": str(Path(tmp) / dlt_db_name),
                            "drivername": "sqlite",
                        }
                    ),
                ),
                patch.object(
                    dlt,
                    "pipeline",
                    lambda **kwargs: factory(
                        pipelines_dir=str(Path(tmp) / "pipelines"), **kwargs
                    ),
                ),
            ):
                self.assertEqual(await refresh(), [("18", "Cobalt.")])
                self.assertEqual(await refresh(), [("18", "Cobalt.")])
                self.assertEqual(cli.fetched, 1)
                cli.published_at, cli.body = "2026-11-02", "Other account body."
                cli.switch_after_fetch = True
                with self.assertRaisesRegex(
                    Exception, "active Yuque CLI account changed"
                ):
                    await refresh()
                cli.account, cli.switch_after_fetch = 1, False
                cli.published_at = "2026-11-01"
                self.assertEqual(await refresh(), [("18", "Cobalt.")])
                self.assertEqual(cli.fetched, 2)
                cli.published_at, cli.body = "2026-11-02", "Jade."
                self.assertEqual(await refresh(), [("18", "Jade.")])
                self.assertEqual(cli.fetched, 3)
                self.assertEqual(await refresh(present=False), [])
                self.assertEqual(await refresh(present=False), [])
                self.assertEqual(cli.fetched, 3)
                self.assertEqual(await refresh(), [("18", "Jade.")])
                self.assertEqual(cli.fetched, 4)
