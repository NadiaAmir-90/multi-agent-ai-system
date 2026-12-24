import unittest
from unittest.mock import AsyncMock, patch

from app.graphs.generation_graphs import website_generation as graph
from app.graphs.generation_graphs.generation_validation import (
    SCHEMAS,
    validate_generation_outputs,
)


from generation_fixture import SiteFixture, mock_plan


class GenerationValidation(SiteFixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.prepare_site()
        self.models = {
            n: schema.model_validate(self.results[n]) for n, schema in SCHEMAS.items()
        }
        self.agents = {n: AsyncMock(return_value=m) for n, m in self.models.items()}
        self.planner = mock_plan(self)
        self.enterContext(patch.dict(graph.AGENT_REGISTRY, self.agents))

    def check(self):
        return validate_generation_outputs(
            dict(self.initial, generation_results=self.results)
        )

    def test_references(self):
        self.copy["ctas"][0]["destination_page_id"] = "unknown"
        self.design["image_placements"] = []
        self.asset["section_id"] = "other"
        self.assertEqual(self.check()["pending_generation_workers"], list(SCHEMAS))

    def test_duplicates_and_schema(self):
        self.results["content"]["pages"] *= 2
        self.results["design"] = {}
        self.results["image"]["assets"] *= 2
        self.assertEqual(self.check()["pending_generation_workers"], list(SCHEMAS))

    def test_required_copy_and_gaps(self):
        del self.copy["heading"]
        self.assertEqual(self.check()["pending_generation_workers"], ["content"])
        self.copy["missing_information"] = ["name"]
        report = self.check()
        self.assertTrue(report["generation_validated"])
        self.assertEqual(
            report["generation_missing_information"], ["price", "intro: name"]
        )
        self.assertEqual(report["generation_placeholders"], ["cover"])

    async def test_automatic_recovery(self):
        self.asset["asset_id"] = "wrong"
        self.agents["image"].side_effect = [
            SCHEMAS["image"].model_validate(self.results["image"]),
            self.models["image"],
        ]
        state = await graph.build_generation_graph().ainvoke(self.initial)
        self.assertTrue(state["generation_validated"])
        self.assertEqual(
            state["generation_attempts"], dict(content=1, design=1, image=2)
        )
        self.assertIn("previous_error", self.agents["image"].await_args.args[0])

    async def test_exhaustion(self):
        self.agents["design"].side_effect = RuntimeError("private")
        state = await graph.build_generation_graph().ainvoke(self.initial)
        self.assertFalse(state["generation_validated"])
        self.assertEqual(state["failed_generation_workers"], ["design"])
        self.assertEqual(
            state["generation_attempts"], dict(content=1, design=3, image=1)
        )
        self.assertEqual(set(state["generation_results"]), {"content", "image"})
