import json
import unittest
from copy import deepcopy
from pathlib import Path
from uuid import uuid4
from shutil import rmtree

from generation_fixture import SiteFixture
from app.agents.execution_agents.website_generator import render_website


class WebsiteTests(SiteFixture, unittest.TestCase):
    def setUp(self):
        self.prepare_site()
        self.root = Path.cwd() / f"test-site-{uuid4().hex}"
        self.root.mkdir()
        self.addCleanup(rmtree, self.root)
        self.state = dict(
            self.initial, generation_validated=True, generation_results=self.results
        )

    def export(self):
        return Path(render_website(self.state, self.root)["directory"])

    def test_pages(self):
        wire = self.state["wireframe"]
        wire["sitemap"].append(
            dict(wire["sitemap"][0], page_id="shop", url_slug="/shop")
        )
        for pages in (
            wire["page_wireframes"],
            self.results["content"]["pages"],
            self.results["design"]["pages"],
        ):
            page = deepcopy(pages[0])
            page["page_id"] = "shop"
            page["sections"][0]["section_id"] = "products"
            pages.append(page)
        wire["page_wireframes"][1]["sections"][0]["image_requirements"] = []
        self.results["design"]["pages"][1]["sections"][0]["image_placements"] = []
        self.copy["heading"] = "<script>alert(1)</script>"
        root = self.export()
        home = (root / "index.html").read_text(encoding="utf8")
        shop = (root / "shop.html").read_text(encoding="utf8")
        self.assertIn('href="shop.html"', home)
        self.assertIn('id="products"', shop)
        self.assertIn('href="index.html"', shop)
        self.assertIn("&lt;script&gt;", home)
        self.assertIn("Placeholder image", home)
        self.assertNotIn("Placeholder image", shop)
        self.assertIn("@media", (root / "assets/css/styles.css").read_text())
        self.assertEqual(
            json.loads((root / "data/website.json").read_text())["pages"]["shop"],
            "shop.html",
        )

    def test_secondary_navigation_and_offline_image(self):
        self.state["wireframe"]["navigation"] = [
            dict(page_id="home", label="Testimonials", order=1),
            dict(page_id="home", label="Home", order=2),
        ]
        html = (self.export() / "index.html").read_text(encoding="utf8")
        self.assertNotIn("Testimonials", html.split("</header>")[0])
        self.assertIn("data:image/svg+xml", html)
        self.assertNotIn("picsum.photos", html)

    def test_isolation(self):
        first = self.export()
        second = self.export()
        self.assertNotEqual(first, second)
        self.assertEqual(
            (first / "index.html").read_bytes(), (second / "index.html").read_bytes()
        )
        self.state["business_id"] = "../other"
        third = self.export()
        self.assertNotEqual(first.parent, third.parent)
        self.assertEqual(third.parent.parent, self.root.resolve())

    def test_reject_invalid(self):
        self.asset["asset_id"] = "wrong"
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(list(self.root.iterdir()))
