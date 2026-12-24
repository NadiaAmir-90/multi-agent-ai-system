"""Deterministic static website export from validated generation state."""

import asyncio
import json
import re
from shutil import copyfile
from hashlib import sha256
from html import escape
from pathlib import Path
from uuid import uuid4

from app.renderer.components import Elements, header, footer, section
from app.renderer.theme import stylesheet
from app.renderer.stock import resolve_assets, source_photos
from app.schemas.content_schema import ContentOutput
from app.schemas.design_schema import DesignOutput
from app.schemas.image_schema import ImageOutput
from app.schemas.wireframe_schema import WireframeOutput
from app.graphs.generation_graphs.context_builder import to_dict
from app.graphs.generation_graphs.generation_validation import (
    validate_generation_outputs,
)
from app.graphs.state import WebsiteBuilderState


def _routes(pages):
    home = next((p for p in pages if p.url_slug.strip("/") == ""), None)
    home = home or next((p for p in pages if p.page_id.lower() == "home"), pages[0])
    routes = {home.page_id: "index.html"}
    used = {"index"}
    for i, page in enumerate(pages, 1):
        if page == home:
            continue
        slug = re.sub("[^a-z0-9]+", "-", page.url_slug.lower()).strip("-")[:60]
        if not slug or re.fullmatch("con|prn|aux|nul|com[0-9]|lpt[0-9]", slug):
            slug = f"page-{i}"
        while slug in used:
            slug += "-2"
        used.add(slug)
        routes[page.page_id] = slug + ".html"
    return routes


def render_website(
    state, output_root=Path("generated_sites"), *, previous=None, photo_mode=None
):
    return _render(state, output_root, previous=previous, photo_mode=photo_mode)


def render_incremental(
    state, previous, changed_pages, *, navigation=False, replace=(), photo_mode=None
):
    """Rebuild only dirty bodies. Each candidate owns all its files."""
    return _render(
        state,
        Path("generated_sites"),
        previous=Path(previous),
        changed_pages=set(changed_pages),
        navigation=navigation,
        replace=set(replace),
        photo_mode=photo_mode,
    )


def _render(
    state: WebsiteBuilderState,
    output_root=Path("generated_sites"),
    *,
    previous=None,
    photo_mode=None,
    changed_pages=None,
    navigation=False,
    replace=(),
) -> dict:
    """Write a fresh build, leaving previous exports intact."""
    if not state.get("generation_validated") or not state.get("brand_approved"):
        raise ValueError("Validated results and approved branding required")
    if not validate_generation_outputs(state)["generation_validated"]:
        raise ValueError("Generation results no longer match the wireframe")
    business = state["business_id"]
    if not business.strip():
        raise ValueError("Missing business ID")
    brand = escape(to_dict(state["brand_guidelines"])["brand_name"])
    wire = WireframeOutput.model_validate(state["wireframe"])
    results = state["generation_results"]
    content = ContentOutput.model_validate(results["content"])
    design = DesignOutput.model_validate(results["design"])
    images = ImageOutput.model_validate(results["image"])
    routes = _routes(wire.sitemap)
    metadata = {p.page_id: p for p in content.pages}
    copies = {s.section_id: s for p in content.pages for s in p.sections}
    layouts = {s.section_id: s for p in design.pages for s in p.sections}
    assets = {a.asset_id: a for a in images.assets}
    ids = Elements()
    copies_on_disk = []
    if changed_pages is not None:
        old = json.loads((previous / "data/website.json").read_text(encoding="utf-8"))
        if any(routes.get(pid) != route for pid, route in old["pages"].items()):
            raise ValueError("Existing page routes changed.")
        registry = json.loads(
            (previous / "data/elements.json").read_text(encoding="utf-8")
        )
        ids.rows = {
            key: row
            for key, row in registry.items()
            if row["page"] not in changed_pages
            and not (navigation and row["page"] == "site")
        }
    photos, photo_files = source_photos(
        state, images, previous, photo_mode, replace=replace
    )
    for key, text in state.get("photo_alt", {}).items():
        if key in photos:
            photos[key]["alt"] = text
    sources = resolve_assets(images, photos)
    links = [(p.page_id, p.page_name) for p in wire.sitemap]
    menu = [
        (n.page_id, n.label) for n in sorted(wire.navigation, key=lambda n: n.order)
    ] or links

    # Keep secondary pages available in the footer of existing wireframes.
    secondary = {
        "testimonials",
        "reviews",
        "customerreviews",
        "faq",
        "faqs",
        "privacy",
        "privacypolicy",
        "terms",
        "termsandconditions",
        "blog",
        "legal",
        "cookies",
        "cookiepolicy",
    }
    primary = [
        (key, label)
        for key, label in menu
        if not any(
            re.sub("[^a-z]", "", value.lower()) in secondary for value in (key, label)
        )
    ]
    menu = list(
        dict((pid, label) for pid, label in reversed(primary or menu[:1])).items()
    )[::-1][:4]
    selected = {x for x, _ in menu}
    for pid, label in links:
        if len(menu) >= min(4, len(links)) or len(menu) >= 3:
            break
        if pid not in selected and pid not in secondary:
            menu.append((pid, label))
    files = {
        "assets/css/styles.css": stylesheet(
            design.design_system, state.get("style_overrides")
        )
    }
    for page in wire.page_wireframes:
        if changed_pages is not None and page.page_id not in changed_pages:
            name = routes[page.page_id]
            if not navigation:
                copies_on_disk.append(name)
            else:
                html = (previous / name).read_text(encoding="utf-8")
                for tag, snippet in (
                    ("header", header(brand, menu, page.page_id, routes, ids)),
                    ("footer", footer(brand, links, routes, ids)),
                ):
                    html = re.sub(
                        rf"<{tag}\b.*?</{tag}>",
                        lambda _: snippet,
                        html,
                        count=1,
                        flags=re.S,
                    )
                files[name] = html
            continue
        meta = metadata[page.page_id]
        hero = routes[page.page_id] == "index.html" and bool(
            copies[page.sections[0].section_id].heading
        )
        title = (
            ""
            if hero
            else f'<div class="wrap page-title"><h1 {ids.attrs(page.page_id,"title","page-heading")}>{escape(page.page_name)}</h1></div>'
        )
        body = "".join(
            section(
                page.page_id,
                copies[spec.section_id],
                layouts[spec.section_id],
                assets,
                sources,
                routes,
                ids,
                hero and i == 0,
            )
            for i, spec in enumerate(page.sections)
        )
        files[routes[page.page_id]] = f"""<!doctype html>
<html lang="{('bn' if re.search('[ঀ-৿]', meta.meta_title) else 'en')}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(meta.meta_title)}</title>
<meta name="description" content="{escape(meta.meta_description)}">
<link rel="stylesheet" href="assets/css/styles.css"></head>
<body data-page-id="{escape(page.page_id)}">
{header(brand,menu,page.page_id,routes,ids)}
<main>{title}{body}</main>
{footer(brand,links,routes,ids)}
</body></html>"""
    manifest = dict(
        pages=routes,
        sections={
            p.page_id: [s.section_id for s in p.sections] for p in wire.page_wireframes
        },
        assets={key: src for key, (src, _) in sources.items()},
    )
    files["data/design.json"] = design.design_system.model_dump_json(indent=2)
    files["data/website.json"] = json.dumps(manifest, ensure_ascii=False, indent=2)
    files["data/elements.json"] = json.dumps(ids.rows, ensure_ascii=False, indent=2)
    files["data/photos.json"] = json.dumps(photos, ensure_ascii=False, indent=2)
    root = Path(output_root).resolve()
    folder = root / sha256(business.encode()).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve().parent != root or folder.is_symlink():
        raise ValueError("Invalid business directory")
    build = folder / f"site-{uuid4().hex}"
    build.mkdir()
    for name in copies_on_disk:
        copyfile(previous / name, build / name)
    for src, data in photo_files.items():
        target = build / src
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for name, contents in files.items():
        target = build / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if changed_pages is not None and name.startswith("data/"):
            prior = previous / name
            if json.loads(prior.read_text(encoding="utf-8")) == json.loads(contents):
                copyfile(prior, target)
                continue
        target.write_text(contents, encoding="utf-8")
    return {
        "directory": str(build),
        "photos": photos,
        "pages": routes,
        "unimplemented_features": [f.feature_id for f in wire.functional_requirements],
    }


async def website_generator(state: WebsiteBuilderState) -> WebsiteBuilderState:
    return {"generated_website": await asyncio.to_thread(render_website, state)}
