def fields(names):
    return {name: name for name in names.split()}


class SiteFixture:
    def prepare_site(self):
        system = dict(
            palette=dict(background="#FFFFFF", text="#111111", primary="#222222",
                         on_primary="#FFFFFF", accent="#884400"),
            heading_font="Georgia", body_font="Arial", body_size_px=16,
            heading_size_px=32, spacing_scale_px=[8,16], radius_scale_px=[4],
            small_shadow="0 1px 2px #aaa", large_shadow="0 4px 8px #aaa",
            max_width_px=1200, mobile_breakpoint_px=720,
            component_styles=[dict(component="card", background="#FFFFFF",
                foreground="#111111", padding_px=8, radius_px=4, shadow="small")])
        asset = dict(asset_id="cover", search_keywords=["garden"],
                     **fields("purpose subject_description visual_style preferred_aspect_ratio placement alt_text_guidance"))
        spec = dict(section_id="intro", section_name="Intro", purpose="welcome",
                    components=["card"], image_requirements=[asset],
                    cta_requirements=[dict(label="Home", purpose="return", destination_page_id="home")],
                    content_requirements=dict(content_type="text", objective="welcome",
                                              required_elements=["heading"]),
                    design_requirements=fields("layout_type composition component_arrangement responsive_behavior"))
        wireframe = dict(website_overview=fields("website_type website_goal target_audience_summary design_direction"),
                         global_elements={}, missing_information=["price"],
                         sitemap=[dict(page_id="home", **fields("page_name url_slug purpose priority"))],
                         page_wireframes=[dict(page_id="home", page_name="Home",
                                               page_purpose="welcome", sections=[spec])])
        self.initial = dict(business_id="test", wireframe=wireframe,
                            brand_guidelines={"brand_name": "Test"}, brand_approved=True)
        self.copy = dict(section_id="intro", heading="Hello",
                         ctas=[dict(label="Home", destination_page_id="home")])
        self.design = dict(section_id="intro", layout_type="grid", component_order=["card"],
                           desktop_columns=3, mobile_columns=1, responsive_behavior="Stack",
                           image_placements=[dict(asset_id="cover", placement="top")])
        self.asset = dict(page_id="home", section_id="intro", asset_id="cover",
                          description="garden", search_keywords=["tree"], alt_text="Oak",
                          width=800, height=600)
        self.results = dict(
            content=dict(pages=[dict(page_id="home", meta_title="Home",
                                     meta_description="Welcome", sections=[self.copy])]),
            design=dict(design_system=system, pages=[dict(page_id="home", sections=[self.design])]),
            image=dict(assets=[self.asset]))
