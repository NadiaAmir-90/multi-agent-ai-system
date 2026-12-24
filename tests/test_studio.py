import io
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, AsyncMock
import zipfile

from fastapi.testclient import TestClient
from app.api import app
from app.web import demo


class Flow:
    def open_client(self, mode):
        self.enterContext(
            patch.dict(os.environ, STUDIO_MODE=mode, STUDIO_EXECUTOR="local")
        )
        self.enterContext(
            patch(
                "app.api.STORE", Path(self.enterContext(tempfile.TemporaryDirectory()))
            )
        )
        self.client = self.enterContext(TestClient(app))
        self.assertEqual(self.client.get("/api/session").json()["mode"], mode)

    def wait(self, response, status):
        self.assertEqual(response.status_code, 202, response.text[:300])
        self.pid = response.json()["id"]
        self.url = "/api/projects/" + self.pid
        for i in range(300):
            self.job = self.client.get(self.url).json()
            if self.job["status"] != "running":
                break
            time.sleep(0.03)
        self.assertEqual(self.job["status"], status, self.job["messages"][-1])
        self.assertNotIn("_owner", self.job)
        self.assertNotIn("_directory", self.job)

    def reply(self, action, text=""):
        return self.client.post(
            self.url + "/reply",
            json=dict(action=action, text=text, revision=self.job["revision"]),
        )


class Demo(Flow, unittest.TestCase):
    def setUp(self):
        self.open_client("demo")

    def test_review_and_export(self):
        self.wait(
            self.client.post(
                "/api/projects", json=dict(text="Name: Rupa Bangles | Niche: Jewelry")
            ),
            "clarify",
        )
        self.wait(self.reply("clarify", "Description: Handmade bangles."), "review")
        self.assertEqual(self.client.get(self.url + "/download").status_code, 409)
        self.assertEqual(self.reply("revise", "  ").status_code, 422)
        old = self.job["revision"]
        self.wait(self.reply("revise", "Please use dark green."), "review")
        self.assertEqual(self.job["brand"]["color_palette"][0]["hex_code"], "#195342")
        self.assertEqual(
            self.client.post(
                self.url + "/reply", json=dict(action="approve", revision=old)
            ).status_code,
            409,
        )
        self.wait(self.reply("approve"), "ready")
        self.assertEqual(self.reply("approve").status_code, 409)
        folder = "/api/sites/" + self.pid + "/"
        self.assertEqual(
            self.client.get(folder + "data/elements.json").status_code, 404
        )
        self.assertEqual(self.client.get(folder + "%2e%2e%2f.env").status_code, 404)
        self.assertIn("home-hero-heading", self.client.get(folder + "index.html").text)
        with zipfile.ZipFile(
            io.BytesIO(self.client.get(self.url + "/download").content)
        ) as z:
            self.assertIn("data/elements.json", z.namelist())
            self.assertIn("#195342", z.read("assets/css/styles.css").decode())
            self.assertFalse(any("document.json" in p for p in z.namelist()))
        self.client.cookies.clear()
        self.client.get("/api/session")
        for path in [self.url, self.url + "/download", folder + "index.html"]:
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_scoped_edit_and_reset(self):
        self.wait(
            self.client.post(
                "/api/projects", json={"text": demo.EXAMPLE.information()}
            ),
            "review",
        )
        self.wait(self.reply("approve"), "ready")

        def style(text, target="home-hero-heading"):
            return self.client.post(
                self.url + "/style",
                json=dict(target=target, text=text, revision=self.job["revision"]),
            )

        css = "/api/sites/" + self.pid + "/assets/css/styles.css"
        original = self.client.get(css).text
        for value in ("9px", "99px", "red;}", "url(external)"):
            self.assertEqual(style(value).status_code, 422)
        self.assertEqual(style("Georgia", "unregistered").status_code, 422)
        response = style("Georgia 42px #322545")
        self.assertEqual(response.status_code, 200, response.text[:100])
        self.assertEqual(style("Arial").status_code, 409)
        self.assertIn(
            "#el-home-hero-heading{color:#322545;font-family:Georgia;font-size:42px}",
            self.client.get(css).text,
        )
        self.job = response.json()
        self.assertEqual(style("reset").status_code, 200)
        self.assertEqual(self.client.get(css).text, original)

    def test_free_text_and_escaping(self):
        self.wait(
            self.client.post(
                "/api/projects",
                json=dict(
                    text="Build a website for Arlo, a coffee shop. We make <script>coffee</script>."
                ),
            ),
            "review",
        )
        self.assertEqual(self.job["brief"]["name"], "Arlo")
        self.wait(self.reply("approve"), "ready")
        self.assertIn(
            "&lt;script&gt;",
            self.client.get("/api/sites/" + self.pid + "/index.html").text,
        )


@unittest.skipUnless(
    os.getenv("TEST_CHECKPOINT_DSN"), "Requires a separate test PostgreSQL database"
)
class Postgres(Flow, unittest.TestCase):
    def test_full_manager(self):
        from app.graphs.execution_graphs import manager
        from app.graphs.generation_graphs.generation_validation import SCHEMAS
        from app.graphs.generation_graphs.website_generation import AGENT_REGISTRY
        from app.schemas.brand_schema import BrandGuidelines
        from app.schemas.wireframe_schema import WireframeOutput

        self.assertEqual(
            os.environ.get("DATABASE_URL"), os.environ["TEST_CHECKPOINT_DSN"]
        )
        self.open_client("live")
        llm = self.enterContext(patch("app.utils.llm.structured_llm"))
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=demo.EXAMPLE
        )
        brief = demo.EXAMPLE
        brand = demo.draft(brief)
        changed = demo.draft(brief, "green", brand)
        site = demo.template("fixture", brief, changed)
        from analysis_fixture import examples

        reports = examples(brief)
        agents = {}
        for name in ("niche", "audience", "competitor", "seo"):
            agents[name] = self.enterContext(
                patch.object(
                    manager,
                    name + "_analyzer",
                    new=AsyncMock(return_value=reports[name]),
                )
            )
        branding = self.enterContext(
            patch.object(
                manager,
                "brand_guidelines_agent",
                new=AsyncMock(
                    side_effect=[BrandGuidelines(**brand), BrandGuidelines(**changed)]
                ),
            )
        )
        wire = self.enterContext(
            patch.object(
                manager,
                "wireframe_agent",
                new=AsyncMock(return_value=WireframeOutput(**site["wireframe"])),
            )
        )
        from generation_fixture import demo_leaves, design_fixture, fixture_system

        workers = demo_leaves(site)
        planner = self.enterContext(
            patch(
                "app.agents.execution_agents.global_design.plan_system",
                return_value=design_fixture(fixture_system()),
            )
        )
        self.enterContext(patch.dict(AGENT_REGISTRY, workers))
        self.wait(
            self.client.post(
                "/api/projects",
                json=dict(
                    text="Create a site for Rupa Bangles, a jewelry brand selling handmade bangles in Dhaka."
                ),
            ),
            "review",
        )
        wire.assert_not_awaited()
        llm.with_structured_output.return_value.ainvoke.assert_awaited_once()
        self.assertEqual(self.job["plan"][5]["status"], "waiting")
        self.wait(self.reply("revise", "green"), "review")
        self.assertEqual(branding.await_args.kwargs["previous_brand"], brand)
        self.wait(self.reply("approve"), "ready")
        self.assertTrue(self.job["qa"]["passed"])
        from app.database import projects

        saved = projects.get(self.pid)
        self.assertIn("audience", saved["_document"]["research"])
        self.assertEqual(len(self.job["page_tasks"]), 3 * len(self.job["pages"]))
        self.assertTrue(all(t["status"] == "done" for t in self.job["page_tasks"].values()))
        self.assertIn("seo", workers["content"].await_args.args[0]["research_notes"])
        self.assertNotIn("seo", workers["design"].await_args.args[0]["research_notes"])
        for agent in (*agents.values(), wire, planner):
            agent.assert_awaited_once()
        rows = self.client.get(self.url + "/agents").json()["checks"]
        self.assertEqual(len(rows), 13)
        for agent in workers.values():
            self.assertEqual(
                agent.await_count, len(site["wireframe"]["page_wireframes"])
            )
        self.assertEqual(
            {row["stage"]: row["detail"] for row in rows if row["status"] != "passed"},
            {},
        )


class VersionTests(Flow, unittest.TestCase):
    def setUp(self):
        self.open_client("demo")
        self.wait(
            self.client.post(
                "/api/projects", json={"text": demo.EXAMPLE.information()}
            ),
            "review",
        )
        self.wait(self.reply("approve"), "ready")

    def test_damaged_backup_and_revision_safety(self):
        from app.api import STORE
        from app.web.store import read

        old = read(STORE, self.pid)
        response = self.client.post(
            self.url + "/style",
            json={"revision": 2, "target": "home-hero-heading", "text": "Verdana 39px"},
        )
        self.assertEqual(response.status_code, 200)
        payload = {"revision": 3, "target_revision": 2}
        self.assertEqual(
            self.client.post(
                self.url + "/rollback", json={**payload, "revision": 2}
            ).status_code,
            409,
        )
        (Path(old["_directory"]) / "index.html").write_text("changed")
        self.assertEqual(
            self.client.post(self.url + "/rollback", json=payload).status_code, 422
        )
        self.assertEqual(self.client.get(self.url).json()["revision"], 3)
        self.client.cookies.clear()
        self.assertEqual(self.client.get(self.url + "/usage").status_code, 401)
        self.assertEqual(self.client.get(self.url + "/versions").status_code, 401)
