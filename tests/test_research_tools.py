"""Research tools keep the two agent-specific response formats."""

import unittest
from unittest.mock import patch


class ResearchToolsTest(unittest.TestCase):
    def test_search_formats_and_limits(self):
        from app.tools.research import niche_search, seo_search, tavily

        item = {"title": "Menu", "url": "https://example.org", "content": "x" * 1300}
        with patch.object(tavily, "search", return_value={"results": [item]}) as search:
            summary = niche_search.invoke({"query": "food"})
            search.assert_called_once_with(
                query="food", search_depth="advanced", max_results=3
            )
            report = seo_search.invoke({"query": "restaurants"})

        self.assertIn("Title: Menu", summary)
        self.assertIn("URL: https://example.org", summary)
        self.assertEqual(summary.split("Content: ")[1].strip(), "x" * 1200)
        self.assertEqual(
            report,
            {
                "query": "restaurants",
                "results": [{**item, "content": "x" * 1200}],
            },
        )

    def test_no_search_results(self):
        from app.tools.research import niche_search, seo_search, tavily

        with patch.object(tavily, "search", return_value={}):
            self.assertEqual(
                niche_search.invoke("food"), "No relevant search results were found."
            )
            self.assertEqual(
                seo_search.invoke("food"), {"query": "food", "results": []}
            )
