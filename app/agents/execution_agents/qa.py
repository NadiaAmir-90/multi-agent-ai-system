"""Offline checks for the static files produced by website_generator."""

import asyncio
import json
import re
from collections import Counter, defaultdict
from html.parser import HTMLParser
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlsplit

from app.renderer.stock import resolve_assets, check_file
from app.schemas.content_schema import ContentOutput
from app.schemas.design_schema import DesignOutput
from app.renderer.theme import stylesheet
from app.utils.usage import metered
from app.schemas.image_schema import ImageOutput
from app.schemas.qa_schema import QAReport
from app.schemas.wireframe_schema import WireframeOutput
from app.graphs.state import WebsiteBuilderState


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = defaultdict(list)
        self.ids = Counter()
        self.section = None
        self.figure = None
        self.images = []
        self.text = defaultdict(list)
        self.links = defaultdict(list)
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        self.tags[tag].append(a)
        if "id" in a:
            self.ids[a["id"]] += 1
        if tag == "section":
            self.section = a.get("id")
        elif tag == "figure":
            self.figure = a.get("data-asset-id")
        elif tag == "img":
            self.images.append((self.section, self.figure, a))
        elif tag == "a":
            self.links[self.section].append(a.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "section":
            self.section = None
        elif tag == "figure":
            self.figure = None

    def handle_data(self, data):
        if data.strip():
            self.text[self.section].append(data)


def _read(root, name, report):
    try:
        file = (root / name).resolve()
        if not file.is_relative_to(root):
            raise ValueError
        return file.read_text(encoding="utf-8")
    except (OSError, ValueError, RuntimeError):
        report.errors.append(f"Missing or unreadable file: {name}")
        return ""


def _valid_link(href, current, pages):
    try:
        url = urlsplit(href.strip())
    except ValueError:
        return False
    if not href.strip():
        return False
    if url.scheme:
        return url.scheme in {"https", "http", "tel", "mailto"}
    target = (
        unquote(url.path).removeprefix("./").removeprefix("/") if url.path else current
    )
    target = target or "index.html"
    return (
        not url.netloc
        and target in pages
        and (not url.fragment or unquote(url.fragment) in pages[target].ids)
    )


def inspect_website(state: WebsiteBuilderState) -> QAReport:
    report = QAReport()
    site = state["generated_website"]
    root = Path(site["directory"]).resolve()
    routes = site["pages"]
    wire = WireframeOutput.model_validate(state["wireframe"])
    results = state["generation_results"]
    content = ContentOutput.model_validate(results["content"])
    images = ImageOutput.model_validate(results["image"])
    photos = site.get("photos", {})
    sources = resolve_assets(images, photos)
    if "photos" in site:
        try:
            if json.loads(_read(root, "data/photos.json", report)) != photos:
                report.errors.append("Incorrect photo manifest")
        except json.JSONDecodeError:
            report.errors.append("Invalid photo manifest")
    copies = {s.section_id: s for p in content.pages for s in p.sections}
    metadata = {p.page_id: p for p in content.pages}
    assets = {a.asset_id: a for a in images.assets}
    sections = {
        p.page_id: [s.section_id for s in p.sections] for p in wire.page_wireframes
    }
    gaps = [
        *wire.missing_information,
        *content.missing_information,
        *state.get("generation_missing_information", []),
    ]
    for gap in dict.fromkeys(gaps):
        report.warnings.append(f"Missing business information: {gap}")
    for feature in site.get("unimplemented_features", []):
        report.warnings.append(f"Unsupported feature: {feature}")
    for asset in images.assets:
        if asset.source == "placeholder":
            src = sources[asset.asset_id][0]
            if src.startswith("assets/images/"):
                photo = photos[asset.asset_id]
                try:
                    check_file(root, photo)
                except (OSError, ValueError, KeyError):
                    report.errors.append(f"Missing or damaged photo: {asset.asset_id}")
                if photo.get("origin") == "local":
                    # The image belongs to the user's local photo directory.
                    continue
                if photo["topic"] == "general":
                    report.warnings.append(
                        f"Generic photo for {asset.asset_id}. Replace it with a subject-specific image."
                    )
                else:
                    report.warnings.append(
                        f"Illustrative Picsum photo: {asset.asset_id} ({photo['topic']})"
                    )
            else:
                report.warnings.append(f"Placeholder image: {asset.asset_id}")

    if set(routes) != set(sections) or len(set(routes.values())) != len(routes):
        report.errors.append("Page routes do not match the sitemap or are duplicated")
    try:
        manifest = json.loads(_read(root, "data/website.json", report))
        if manifest != dict(
            pages=routes,
            sections=sections,
            assets={k: v[0] for k, v in sources.items()},
        ):
            report.errors.append(
                "Manifest references disagree with the generation data"
            )
    except json.JSONDecodeError:
        report.errors.append("Invalid website manifest")
    css = _read(root, "assets/css/styles.css", report)
    system = DesignOutput.model_validate(results["design"]).design_system
    if (
        state.get("global_design_system")
        and system.model_dump(mode="json") != state["global_design_system"]
    ):
        report.errors.append("Design tokens diverged from the shared plan")
    if css != stylesheet(system, state.get("style_overrides")):
        report.errors.append(
            "Shared colors, typography, button, width or responsive CSS changed"
        )
    try:
        if json.loads(_read(root, "data/design.json", report)) != system.model_dump(
            mode="json"
        ):
            report.errors.append("Incorrect design manifest")
        registry = json.loads(_read(root, "data/elements.json", report))
        if not isinstance(registry, dict) or not all(
            isinstance(v, dict) for v in registry.values()
        ):
            raise ValueError
    except ValueError:
        registry = {}
        report.errors.append("Invalid design or element manifest")
    shared = {}
    if not re.search(
        r"@media\s*\(max-width:[^)]*\).*?grid-template-columns:\s*1fr", css, re.S
    ):
        report.errors.append("Missing mobile grid rule")

    pages = {}
    for name in routes.values():
        if not re.fullmatch(r"[a-z0-9-]+\.html", name):
            report.errors.append(f"Invalid page filename: {name}")
            continue
        html = _read(root, name, report)
        if html:
            pages[name] = Page(html)
            for tag in ("header", "footer"):
                matches = re.findall(rf"<{tag}\b.*?</{tag}>", html, re.S)
                if len(matches) == 1:
                    fragment = matches[0].replace(' aria-current="page"', "")
                    if shared.setdefault(tag, fragment) != fragment:
                        report.errors.append(f"{name}: Inconsistent {tag}")
        else:
            report.errors.append(f"Empty or missing page: {name}")
    report.pages_checked = len(pages)

    for pid, expected in sections.items():
        name = routes.get(pid)
        if name not in pages:
            continue
        page = pages[name]
        tags = page.tags

        def error(message):
            report.errors.append(f"{name}: {message}")

        if any(len(tags[t]) > 1 for t in ("header", "footer", "main", "title")):
            error("Duplicate shared component")
        if (
            tags["style"]
            or any("style" in a for group in tags.values() for a in group)
            or sum(
                "stylesheet" in a.get("rel", "").lower().split() for a in tags["link"]
            )
            != 1
        ):
            error("Conflicting page styles")
        observed = {
            a["data-element-id"]
            for group in tags.values()
            for a in group
            if "data-element-id" in a
        }
        expected_ids = {
            key for key, meta in registry.items() if meta.get("page") in (pid, "site")
        }
        if observed != expected_ids or any(
            page.ids[
                (
                    registry[key]["section"]
                    if registry[key]["kind"] == "section"
                    else "el-" + key
                )
            ]
            != 1
            for key in observed
        ):
            error("Editable element manifest mismatch")
        for tag in ("header", "nav", "main", "footer", "title"):
            if not tags[tag]:
                error(f"Missing {tag}")
        if len(tags["h1"]) != 1 or not any(a.get("lang") for a in tags["html"]):
            error("Expected one h1 and a document language")
        meta = metadata.get(pid)
        if not meta or f"<title>{escape(meta.meta_title)}</title>" not in _read(
            root, name, report
        ):
            error("SEO title differs from the page content")
        if not meta or not any(
            a.get("name") == "description" and a.get("content") == meta.meta_description
            for a in tags["meta"]
        ):
            error("SEO description differs from the page content")
        if not any(a.get("data-page-id") == pid for a in tags["body"]):
            error("Incorrect page ID")
        if any(n > 1 for n in page.ids.values()):
            error("Duplicate HTML ID")
        if not any(
            a.get("name") == "viewport" and "width=device-width" in a.get("content", "")
            for a in tags["meta"]
        ):
            error("Missing mobile viewport")
        if not any(
            a.get("href") == "assets/css/styles.css" and a.get("rel") == "stylesheet"
            for a in tags["link"]
        ):
            error("Missing stylesheet reference")
        for links in page.links.values():
            for href in links:
                if not _valid_link(href, name, pages):
                    error(f"Broken link: {href}")
        seen = Counter()
        for sid, key, attrs in page.images:
            seen[key] += 1
            asset = assets.get(key)
            if not asset or (asset.page_id, asset.section_id) != (pid, sid):
                error(f"Incorrect asset reference: {key}")
            elif attrs.get("src") != sources[key][0]:
                error(f"Missing or incorrect image source: {key}")
            if key in photos and attrs.get("alt") != photos[key]["alt"]:
                error(f"Incorrect photo alt text: {key}")
            if not attrs.get("alt", "").strip():
                error(f"Missing alt text: {key}")
        for asset in images.assets:
            if asset.page_id == pid and seen[asset.asset_id] != 1:
                error(f"Missing or duplicate image: {asset.asset_id}")
        actual = [a.get("id") for a in tags["section"]]
        for sid in expected:
            copy = copies[sid]
            for gap in copy.missing_information:
                report.warnings.append(f"{sid}: {gap}")
            if sid not in actual:
                if copy.missing_information and not (
                    copy.heading
                    or copy.subheading
                    or copy.items
                    or copy.paragraphs
                    or copy.ctas
                    or any(a.section_id == sid for a in images.assets)
                ):
                    report.warnings.append(
                        f"{sid}: omitted pending business information"
                    )
                    continue
                error(f"Missing section: {sid}")
            required = [copy.heading, copy.subheading, *copy.paragraphs]
            for item in copy.items:
                required.extend([item.title, item.description])
            for cta in copy.ctas:
                if cta.destination_page_id is None:
                    report.warnings.append(f"{sid}: unresolved CTA")
                    continue
                required.append(cta.label)
                if routes.get(cta.destination_page_id) not in page.links[sid]:
                    error(f"{sid}: missing CTA destination")
            if Counter(t for t in required if t) - Counter(page.text[sid]):
                error(f"{sid}: missing content")
        if actual != [sid for sid in expected if sid in actual]:
            error("Unexpected or misordered sections")
    return report


@metered("qa")
async def qa_agent(state: WebsiteBuilderState) -> WebsiteBuilderState:
    report = await asyncio.to_thread(inspect_website, state)
    return {"qa_report": report.model_dump(mode="json")}
