import os
import unittest
from uuid import uuid4
from unittest.mock import patch
from app.database import projects, retrieval
from app.web import demo, versions
from app.graphs.execution_graphs.intake import Brief
from test_edits import SPICE


@unittest.skipUnless(
    os.getenv("TEST_CHECKPOINT_DSN"), "Requires a disposable PostgreSQL instance"
)
class LiveSearch(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                DATABASE_URL=os.environ["TEST_CHECKPOINT_DSN"],
                STUDIO_EMBEDDING_API_KEY="fixture",
            )
        )
        with projects.connection() as conn:
            if not conn.execute(
                "SELECT 1 FROM pg_available_extensions WHERE name='vector'"
            ).fetchone():
                self.skipTest("Test server lacks pgvector")
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        projects.setup()
        self.calls = []

        def embed(data):
            self.calls.extend(data)
            return [[1.0] + [0.0] * 1535 for _ in data]

        self.embed = self.enterContext(
            patch.object(retrieval, "embed", side_effect=embed)
        )

    def project(self, name):
        bid = uuid4().hex
        brief = Brief(
            name=name,
            niche="Restaurant",
            description="We serve " + name + ". Pages: Home, Menu",
        )
        site = demo.build(bid, brief, demo.draft(brief))
        job = dict(
            id=bid,
            _owner=uuid4().hex,
            mode="live",
            revision=1,
            status="ready",
            _directory=site["generated_website"]["directory"],
            qa=site["qa_report"],
            pages=site["generated_website"]["pages"],
            _document={
                k: site[k]
                for k in ["wireframe", "generation_results", "brand_guidelines"]
            },
        )
        versions.remember(job, "build")
        projects.upsert(job)
        return job

    def test_versioned_search(self):
        one, two = self.project("Sylhet"), self.project("Dhaka")

        def lookup(job):
            doc = job["_document"]
            rows = retrieval.sources(doc, {}, job["_outputs"]["render"]["photos"])
            mode, scores = retrieval.search(job, rows, "menu")
            self.assertLessEqual(len(scores), 5)
            return mode, {k: rows[k].text for k in scores}

        self.assertEqual(lookup(one)[0], "hybrid")
        self.assertNotIn("Sylhet", str(lookup(two)))
        self.calls.clear()
        self.assertNotIn("Dhaka", str(lookup(one)))
        self.assertEqual(self.calls, ["menu"])
        one["_document"]["generation_results"]["content"]["pages"][0]["sections"][0][
            "heading"
        ] = "New heading"
        one["revision"] = 2
        versions.remember(one, "edit")
        projects.upsert(one, expected=1)
        self.calls.clear()
        lookup(one)
        self.assertEqual(len(self.calls), 2)
        self.assertIn("New heading", self.calls[0])
        self.embed.side_effect = ConnectionError("fixture")
        self.assertEqual(lookup(one)[0], "lexical")
        with projects.connection() as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT count(*) FROM studio_edit_sources WHERE project_id=%s AND owner_hash=%s",
                    (one["id"], retrieval.scope(two)[0]),
                ).fetchone()[0],
                0,
            )
