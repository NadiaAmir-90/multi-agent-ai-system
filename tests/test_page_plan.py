import unittest
from unittest.mock import AsyncMock, patch
from app.web import demo
from app.graphs.execution_graphs.intake import Brief
from app.graphs.execution_graphs.page_plan import read_pages
from app.schemas.wireframe_schema import WireframeOutput


class PagePlanning(unittest.IsolatedAsyncioTestCase):
    def test_niche_and_explicit_pages(self):
        for niche, page in [
            ("Restaurant", "menu"),
            ("Hotel", "rooms"),
            ("Real Estate", "listings"),
            ("Travel", "destinations"),
        ]:
            brief = Brief(name="Sample", niche=niche, description="Local business.")
            wire = demo.template("biz", brief, demo.draft(brief))["wireframe"]
            self.assertIn(page, [p["page_id"] for p in wire["sitemap"]])
        pages, _, notes = read_pages(
            "Create three pages: Home, Menu and About Us. Use green."
        )
        self.assertEqual(list(pages), ["home", "menu", "about"])
        self.assertEqual(notes, "Use green.")
        self.assertEqual(
            list(read_pages("Build a site with Home, Menu and Contact Us pages.")[0]),
            ["home", "menu", "contact"],
        )
        with self.assertRaises(ValueError):
            read_pages("Pages: About Us, About")

    async def test_missed_page_retried_before_cache(self):
        from app.graphs.execution_graphs import manager

        brief = Brief(
            name="Sample", niche="Restaurant", description="Pages: Home, Menu"
        )
        brand = demo.draft(brief)
        correct = WireframeOutput(**demo.template("biz", brief, brand)["wireframe"])
        wrong = WireframeOutput(
            **demo.template("biz", demo.EXAMPLE, brand)["wireframe"]
        )
        state = dict(
            business_id="biz",
            business_information=brief.information(),
            niche_analysis={},
            audience_analysis={},
            competitor_analysis={},
            seo_analysis={},
            brand_guidelines=brand,
            brand_approved=True,
        )
        with (
            patch.object(
                manager,
                "get_cached_agent_result",
                AsyncMock(return_value=(None, "key", False)),
            ),
            patch.object(
                manager, "wireframe_agent", AsyncMock(side_effect=[wrong, correct])
            ) as agent,
            patch.object(manager, "save_agent_result", AsyncMock()) as save,
        ):
            result = await manager.wireframe_node(state)
        self.assertEqual(agent.await_count, 2)
        self.assertEqual(
            [p.page_id for p in result["wireframe"].sitemap], ["home", "menu"]
        )
        save.assert_awaited_once()
        self.assertIs(save.await_args.kwargs["result"], correct)
