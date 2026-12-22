import unittest
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from generation_fixture import SiteFixture
from app.agents.execution_agents.qa import inspect_website, qa_agent
from app.agents.execution_agents.website_generator import render_website


class WebsiteQA(SiteFixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.prepare_site()
        self.root = Path.cwd() / f"qa-test-{uuid4().hex}"
        self.root.mkdir()
        self.addCleanup(rmtree, self.root)
        self.state = dict(self.initial, generation_validated=True, generation_results=self.results)
        site = render_website(self.state, self.root)
        self.state["generated_website"] = site
        self.site = Path(site["directory"])
        self.index = self.site / "index.html"

    def damage(self, *pairs):
        html = self.index.read_text(encoding="utf-8")
        for old, new in pairs:
            self.assertIn(old, html)
            html = html.replace(old, new)
        self.index.write_text(html, encoding="utf-8")
        report = inspect_website(self.state)
        self.assertFalse(report.passed)
        return " ".join(report.errors)

    async def test_intact(self):
        report = (await qa_agent(self.state))["qa_report"]
        self.assertTrue(report["passed"], report["errors"])
        self.assertEqual(report["pages_checked"], 1)
        self.assertIn("Placeholder image: cover", report["warnings"])
        self.assertIn("Missing business information: price", report["warnings"])

    def test_links(self):
        errors = self.damage(('href="index.html"', 'href="missing.html"'))
        self.assertIn("Broken link", errors)
        self.assertIn("missing CTA", errors)

    def test_fragment_and_content(self):
        errors = self.damage(('href="index.html"', 'href="#absent"'), ("Hello", ""))
        self.assertIn("Broken link", errors)
        self.assertIn("missing content", errors)

    def test_images(self):
        errors = self.damage(('alt="Placeholder image"', ''), ('src="data:', 'src="bad:'))
        self.assertIn("alt text", errors)
        self.assertIn("image source", errors)

    def test_components(self):
        errors = self.damage(("<img ", "<removed "), ("<footer>", ""), ('id="intro"', 'id="other"'))
        for issue in ("Missing footer", "Missing section", "Missing or duplicate image"):
            self.assertIn(issue, errors)

    def test_page_and_manifest(self):
        self.index.unlink()
        (self.site / "data/website.json").write_text("{", encoding="utf-8")
        report = inspect_website(self.state)
        self.assertEqual(report.pages_checked, 0)
        self.assertFalse(report.passed)
        self.assertIn("Invalid website manifest", report.errors)

    def test_responsive(self):
        (self.site / "assets/css/styles.css").write_text("", encoding="utf-8")
        errors = self.damage(("width=device-width", "width=960"))
        self.assertIn("mobile viewport", errors)
        self.assertIn("mobile grid", errors)
