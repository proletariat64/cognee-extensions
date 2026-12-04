"""Exercise the host's actual DLT document contract inside the pinned Cognee image."""

import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("dlt"), "requires the Cognee host")
class FirstRefresh(unittest.TestCase):
    def test_document_source_flows_through_cognee_document_ingestion(self):
        from cognee.tasks.ingestion import dlt_utils
        from cognee_yuque_connector.source import Document, yuque_source

        class CLI:
            def run(self, *args):
                return {"id": 18, "body": "This milestone is on Friday."}

        documents = [
            Document("18", "设计稿", "https://example.org/design/review", "2026-11-01")
        ]
        source = yuque_source(CLI(), documents, "yuque_test_scope", lambda: None)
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
