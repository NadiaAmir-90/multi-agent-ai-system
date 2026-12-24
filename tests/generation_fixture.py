def fields(names):
    return {name: name for name in names.split()}


class SiteFixture:
    def prepare_site(self):
        system = dict(
            palette=dict(
                background="#FFFFFF",
                text="#111111",
                primary="#222222",
                on_primary="#FFFFFF",
                accent="#884400",
            ),
            heading_font="Georgia",
            body_font="Arial",
            body_size_px=16,
            heading_size_px=32,
            spacing_scale_px=[8, 16],
            radius_scale_px=[4],
            small_shadow="0 1px 2px #aaa",
            large_shadow="0 4px 8px #aaa",
            max_width_px=1200,
            mobile_breakpoint_px=720,
            component_styles=[
                dict(
                    component="card",
                    background="#FFFFFF",
                    foreground="#111111",
                    padding_px=8,
                    radius_px=4,
                    shadow="small",
                )
            ],
        )
        asset = dict(
            asset_id="cover",
            search_keywords=["garden"],
            **fields(
                "purpose subject_description visual_style preferred_aspect_ratio placement alt_text_guidance"
            ),
        )
        spec = dict(
            section_id="intro",
            section_name="Intro",
            purpose="welcome",
            components=["card"],
            image_requirements=[asset],
            cta_requirements=[
                dict(label="Home", purpose="return", destination_page_id="home")
            ],
            content_requirements=dict(
                content_type="text", objective="welcome", required_elements=["heading"]
            ),
            design_requirements=fields(
                "layout_type composition component_arrangement responsive_behavior"
            ),
        )
        wireframe = dict(
            website_overview=fields(
                "website_type website_goal target_audience_summary design_direction"
            ),
            global_elements={},
            missing_information=["price"],
            sitemap=[
                dict(page_id="home", **fields("page_name url_slug purpose priority"))
            ],
            page_wireframes=[
                dict(
                    page_id="home",
                    page_name="Home",
                    page_purpose="welcome",
                    sections=[spec],
                )
            ],
        )
        self.initial = dict(
            business_id="test",
            wireframe=wireframe,
            brand_guidelines={"brand_name": "Test"},
            brand_approved=True,
        )
        self.copy = dict(
            section_id="intro",
            heading="Hello",
            ctas=[dict(label="Home", destination_page_id="home")],
        )
        self.design = dict(
            section_id="intro",
            layout_type="grid",
            component_order=["card"],
            desktop_columns=3,
            mobile_columns=1,
            responsive_behavior="Stack",
            image_placements=[dict(asset_id="cover", placement="top")],
        )
        self.asset = dict(
            page_id="home",
            section_id="intro",
            asset_id="cover",
            description="garden",
            search_keywords=["tree"],
            alt_text="Oak",
            width=800,
            height=600,
        )
        self.results = dict(
            content=dict(
                pages=[
                    dict(
                        page_id="home",
                        meta_title="Home",
                        meta_description="Welcome",
                        sections=[self.copy],
                    )
                ]
            ),
            design=dict(
                design_system=system,
                pages=[dict(page_id="home", sections=[self.design])],
            ),
            image=dict(assets=[self.asset]),
        )


def design_fixture(system):
    from copy import deepcopy
    from app.schemas.design_schema import GlobalDesignSystem

    plan = deepcopy(system)
    plan["palette"].update(secondary="#884400", surface="#FFFFFF")
    plan.update(
        heading_size_px=48,
        subheading_size_px=30,
        card_title_size_px=20,
        responsive=dict(
            tablet_breakpoint_px=980,
            mobile_gutter_px=20,
            tablet_columns=2,
            section_gap_px=56,
        ),
    )
    plan["component_styles"] += [
        dict(plan["component_styles"][0], component=role)
        for role in ("header", "button", "footer")
    ]
    return GlobalDesignSystem.model_validate(plan)


def mock_plan(test):
    from unittest.mock import patch
    from app.schemas.design_schema import PageDesign

    test.agents["design"].return_value = PageDesign.model_validate(
        test.results["design"]["pages"][0]
    )
    return test.enterContext(
        patch(
            "app.agents.execution_agents.global_design.plan_system",
            return_value=design_fixture(test.results["design"]["design_system"]),
        )
    )


def fixture_system():
    fixture = SiteFixture()
    fixture.prepare_site()
    return fixture.results["design"]["design_system"]


def demo_leaves(site):
    from unittest.mock import AsyncMock
    from app.schemas.design_schema import PageDesign
    from app.graphs.generation_graphs.generation_validation import SCHEMAS

    def leaf(role):
        async def run(context):
            pid = context["pages"][0]["page_id"]
            result = site["generation_results"][role]
            if role == "image":
                return SCHEMAS[role](
                    assets=[a for a in result["assets"] if a["page_id"] == pid]
                )
            (page,) = [page for page in result["pages"] if page["page_id"] == pid]
            if role == "content":
                return SCHEMAS[role](pages=[page])
            return PageDesign.model_validate(page)

        return AsyncMock(side_effect=run)

    return {r: leaf(r) for r in SCHEMAS}
