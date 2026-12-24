import unittest

from pydantic import ValidationError

from app.schemas.content_schema import ContentOutput, SectionContent
from app.schemas.design_schema import DesignOutput
from app.schemas.image_schema import ImageOutput


class GenerationSchemas(unittest.TestCase):
    def test_content(self):
        section = dict(section_id="intro", heading="Hello")
        page = dict(
            page_id="home",
            meta_title="Home",
            meta_description="Welcome",
            sections=[section],
        )
        ContentOutput(pages=[page])
        SectionContent(section_id="prices", missing_information=["Prices"])
        for invalid in (
            dict(section_id="intro"),
            dict(section_id=" ", heading="Hello"),
            dict(section_id="intro", heading=" "),
        ):
            with self.assertRaises(ValidationError):
                SectionContent(**invalid)

    def test_design(self):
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
        section = dict(
            section_id="intro",
            layout_type="grid",
            component_order=["card"],
            desktop_columns=3,
            mobile_columns=1,
            responsive_behavior="Stack",
        )
        pages = [dict(page_id="home", sections=[section])]
        DesignOutput(design_system=system, pages=pages)
        section["mobile_columns"] = 0
        with self.assertRaises(ValidationError):
            DesignOutput(design_system=system, pages=pages)

    def test_images(self):
        ImageOutput(assets=[])
        data = dict(
            page_id="home",
            section_id="intro",
            asset_id="a/b",
            description="Garden",
            search_keywords=["tree"],
            alt_text="Oak",
            width=800,
            height=600,
        )
        asset = ImageOutput(assets=[data]).assets[0]
        self.assertEqual(
            asset.resolved_url, "https://picsum.photos/seed/asset-a%2Fb/800/600"
        )
        self.assertEqual(asset.rendered_alt, "Placeholder image")
        with self.assertRaises(ValidationError):
            ImageOutput(assets=[dict(data, source="uploaded")])

    def test_json_schemas(self):
        for model in (ContentOutput, DesignOutput, ImageOutput):
            self.assertTrue(model.model_json_schema()["required"])
