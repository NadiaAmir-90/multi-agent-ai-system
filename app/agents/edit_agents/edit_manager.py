"""Precise edits never need a model. Resolve references against the current registry."""

import asyncio
import json
import re
from pathlib import Path

from app.schemas.edit_schema import Change, Clarify, EditPlan, Rejected
from app.graphs.execution_graphs.page_plan import page_key
from app.graphs.execution_graphs.photo_plan import wants_photos
from app.database import retrieval
from app.agents.edit_agents import edit_specialists as workers
from app.agents.edit_agents.edit_structure import page_request, section_request


def find(rows, field, value):
    matches = [r for r in rows if r[field] == value]
    if len(matches) != 1:
        raise Clarify("That target is missing or ambiguous. Please select it again.")
    return matches[0]


def words(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def mentions(text, name):
    label = words(name)
    return bool(label and f" {label} " in f" {words(text)} ")


def unquote(text):
    value = text.strip()
    if value.endswith(('".', "”.", "’.", "'.")):
        value = value[:-1]
    for left, right in [('"', '"'), ("'", "'"), ("‘", "’"), ("“", "”")]:
        if value.startswith(left) and value.endswith(right):
            return value[1:-1].strip()
    return value


class Site:
    def __init__(self, job, doc, request):
        self.job, self.doc, self.request = job, doc, request
        self.mode, self.scores, self.records = "direct", {}, {}
        self.root = Path(job["_directory"]).resolve()
        if not self.root.is_relative_to(Path("generated_sites").resolve()):
            raise Rejected("The approved export is unavailable.")
        self.registry = json.loads(
            (self.root / "data/elements.json").read_text(encoding="utf-8")
        )
        self.photos = json.loads(
            (self.root / "data/photos.json").read_text(encoding="utf-8")
        )
        self.wire = doc["wireframe"]
        self.results = doc["generation_results"]
        self.pages = {p["page_id"]: p["page_name"] for p in self.wire["sitemap"]}
        self.home = next(p for p, r in job["pages"].items() if r == "index.html")
        self.selected = request.selected_element_id
        selected_page = self.registry.get(self.selected, {}).get("page")
        self.active = request.active_page_id or (
            selected_page if selected_page in self.pages else self.home
        )
        self.last = job.get("_last_target")
        if self.last not in self.registry:
            self.last = None
        if self.active not in self.pages:
            raise Clarify("This page is unavailable. Choose a current page.")
        if self.selected:
            row = self.registry.get(self.selected)
            if not row or row["page"] not in ("site", self.active):
                raise Clarify(
                    "This selection is no longer on the active page. Select it again."
                )

    def page(self, pid, role="content"):
        rows = (
            self.results[role]["pages"]
            if role != "wire"
            else self.wire["page_wireframes"]
        )
        return find(rows, "page_id", pid)

    def section(self, pid, sid, role="content"):
        return find(self.page(pid, role)["sections"], "section_id", sid)

    def named_page(self, text):
        matches = set()
        for pid, name in self.pages.items():
            aliases = [name, pid]
            if pid == self.home:
                aliases += ["homepage", "home page", "home"]
            if page_key(name) in ("about", "contact", "faq"):
                aliases.append(page_key(name))
            if any(mentions(text, k) for k in aliases):
                matches.add(pid)
        if len(matches) > 1:
            raise Clarify(
                "Which page do you mean? "
                + " or ".join(self.pages[p] for p in sorted(matches))
            )
        return next(iter(matches), None)

    def named_section(self, pid, text):
        specs = self.page(pid, "wire")["sections"]
        if not specs:
            return None
        if re.search(r"\b(hero|cover)\b", text, re.I):
            hero = next(
                (
                    s
                    for s in specs
                    if mentions(s["section_id"], "hero")
                    or mentions(s["section_name"], "hero")
                ),
                None,
            )
            if hero:
                return hero["section_id"]
            return specs[0]["section_id"]
        matches = [
            s["section_id"]
            for s in specs
            if any(
                mentions(text, t)
                for t in (
                    s["section_name"],
                    s["section_id"],
                    self.section(pid, s["section_id"]).get("heading") or "",
                )
            )
        ]
        if len(matches) > 1:
            raise Clarify("Which section do you mean? Select one in the preview.")
        return next(iter(matches), None)

    def target(self, text, kind="text"):
        pid = self.named_page(text)
        if (
            not pid
            and re.search(r"\bpage\b", text, re.I)
            and not re.search(r"\b(this|current|active) page\b", text, re.I)
        ):
            raise Clarify("I couldn't find that page. Choose a page from the preview.")
        role = next(
            (
                r
                for r in ("subheading", "heading", "paragraph", "cta")
                if mentions(text, r)
            ),
            None,
        )
        if not role and mentions(text, "headline"):
            role = "heading"
        key = self.selected
        if (
            not key
            and not pid
            and re.search(
                r"\b(it|this|that|same|smaller|larger|bigger|reset)\b", text, re.I
            )
        ):
            key = self.last
        row = self.registry.get(key, {})
        page = pid or row.get("page") or self.active
        sid = self.named_section(page, text) if page != "site" else None
        if not key and not sid and re.search(r"\bsection\b", text, re.I):
            raise Clarify("I couldn't identify that section. Select it in the preview.")
        if row and (row["page"] != page or (sid and row["section"] != sid)):
            raise Clarify(
                "Your selection and the named target differ. Clear the selection or choose the intended element."
            )
        if key and row["kind"] == kind:
            if role and not row["role"].startswith(role):
                raise Clarify(
                    "The selected element has a different role. Please select the requested one."
                )
            return key
        if key and row["kind"] != "section":
            raise Clarify(
                "Select the requested type of element or clear the selection."
            )
        if not key and not pid and not sid and not role:
            raise Clarify("Select a target or name a page and section.")
        sid = sid or row.get("section")
        if not sid and not role and kind == "text":
            raise Clarify("Select a text element or name the page, section and field.")
        if kind == "text" and not role:
            role = "heading"
        matches = [
            k
            for k, r in self.registry.items()
            if r["kind"] == kind
            and r["page"] == page
            and (not sid or r["section"] == sid)
            and (not role or r["role"] == role or r["role"].startswith(role + "-"))
        ]
        if kind == "image" and sid and mentions(text, "cover") and matches:
            placements = self.section(page, sid, "design")["image_placements"]
            matches = [
                k
                for k in matches
                if self.asset(k)["asset_id"] == placements[0]["asset_id"]
            ]
        if len(matches) != 1:
            raise Clarify("Please select the exact element in the preview.")
        return matches[0]

    def asset(self, key):
        row = self.registry[key]
        for asset in self.results["image"]["assets"]:
            if (
                asset["page_id"] == row["page"]
                and asset["section_id"] == row["section"]
                and "image-" + asset["asset_id"] == row["role"]
            ):
                return asset
        raise Clarify("Please select the image again.")

    def field(self, key):
        row = self.registry[key]
        role, pid, sid = row["role"], row["page"], row["section"]
        if pid == "site" or role == "page-heading" or row["kind"] != "text":
            raise Clarify(
                "That label is shared or generated. Select section copy to change its wording."
            )
        section = self.section(pid, sid)
        if role in ("heading", "subheading") and section.get(role):
            return section, role
        for i, value in enumerate(section.get("paragraphs", [])):
            if role == f"paragraph-{i}":
                return section["paragraphs"], i
        for i, cta in enumerate(section.get("ctas", [])):
            if role == f"cta-{i}":
                return cta, "label"
        for i, item in enumerate(section.get("items", [])):
            for name in ("title", "description"):
                if role == f"item-{item.get('item_id') or i}-{name}":
                    return item, name
        raise Clarify("That field is unavailable. Select it again.")

    def plan(self, *changes, **kwargs):
        return EditPlan(
            intent=kwargs.pop("intent", "change"),
            base_revision=self.job["revision"],
            operations=list(changes),
            targets=[
                c.target or c.section or c.page
                for c in changes
                if c.target or c.section or c.page
            ],
            **kwargs,
        )

    def element(self, kind, text, value=""):
        key = self.target(text, "image" if kind in ("image", "alt") else "text")
        row = self.registry[key]
        return Change(
            kind=kind, target=key, page=row["page"], section=row["section"], value=value
        )

    async def retrieve(self, text, page="", preferred=()):
        doc = self.doc
        if self.job["mode"] == "live" and "research" not in doc:
            from app.database.memory import summaries

            doc = dict(doc, research=summaries(self.job.get("_outputs", {})))
        self.records = retrieval.sources(
            doc, self.job.get("_styles"), self.photos, self.job.get("_decisions")
        )
        self.mode, self.scores = await asyncio.to_thread(
            retrieval.search, self.job, self.records, text, page, preferred
        )
        return {key: self.records[key].text for key in self.scores}

    async def question(self, text):
        if re.search(
            r"\b(heading|headline|subheading|paragraph|cta)\b", text, re.I
        ) or (
            self.selected
            and "this" in text.lower()
            and self.registry[self.selected]["kind"] == "text"
        ):
            key = self.target(text)
            if re.search(r"\b(colors?|fonts?|size|style)\b", text, re.I):
                styles = (self.job.get("_styles") or {}).get(key, {})
                return self.plan(
                    intent="question",
                    evidence=[key, "design"],
                    clarification=f"{key} · {json.dumps(styles) if styles else 'Uses the shared theme.'}",
                )
            parent, field = self.field(key)
            row = self.registry[key]
            return self.plan(
                intent="question",
                evidence=[key],
                clarification=f'{self.pages[row["page"]]} · {row["section"]} · {row["role"]} — {parent[field]}',
            )
        pid = self.named_page(text)
        row = self.registry.get(self.selected, {})
        if row and pid and row["page"] not in (pid, "site"):
            raise Clarify("Clear the selection or choose the named page.")
        pid = pid or (row.get("page") if row.get("page") != "site" else None)
        low = text.casefold()
        preferred = []
        if re.search(r"\b(previous edits?|changes|decisions|edit history)\b", low):
            actions = self.job.get("_decisions") or {}
            preferred = [
                "decision:" + key for key in sorted(
                    actions, key=lambda key: actions[key]["revision"], reverse=True
                )
                if not pid or actions[key].get("page") == pid
            ][:5]
            if not preferred:
                return self.plan(intent="question", clarification="No current edit decisions found.")
        elif re.search(r"\b(audience|competitors?|research|positioning|keywords?)\b", low):
            pid = None
            role = next((name for name in ("audience", "competitor", "seo") if name in low), "niche")
            if "keyword" in low:
                role = "seo"
            preferred = ["research:" + role]
        elif re.search(r"\b(seo|meta|title|description)\b", low):
            pid = pid or self.active
            preferred = ["page:" + pid]
        elif re.search(r"\b(palette|colors?|fonts?|typography|theme)\b", low):
            preferred = ["design", "brand"]
            pid = None
        elif re.search(r"\b(pages|navigation|sitemap)\b", low):
            preferred = ["navigation"]
            pid = None
        elif pid and re.search(
            r"\b(dishes|menu items|foods?|copy|say|listed|mentions?|mentioned|show|offers?)\b",
            low,
        ):
            preferred = ["copy:" + s["section_id"] for s in self.page(pid)["sections"]]
        elif row:
            preferred = ["copy:" + row["section"]]
        hits = await self.retrieve(text, pid or "", preferred)
        labels = set(retrieval.tokens(self.pages.get(pid, "")))
        wanted = set(retrieval.tokens(text)) - labels
        keys = [
            k
            for k, v in hits.items()
            if (
                k in preferred
                or (not preferred and wanted.intersection(retrieval.tokens(v)))
            )
        ]
        if re.search(
            r"\b(phone|email|hours|address|prices?|rating|revenue|sales)\b", low
        ):
            field = re.search(
                r"\b(phone|email|hours|address|prices?|rating|revenue|sales)\b", low
            )[1]
            keys = [
                k
                for k, v in hits.items()
                if field in v.casefold() or (field == "email" and "@" in v)
            ]
        if keys:
            lines = []
            for k in keys[:5]:
                r = self.records[k]
                label = self.pages.get(r.page, "Site")
                lines.append(f"{label} [{k}] — {r.text[:600]}")
            return self.plan(
                intent="question", clarification="\n".join(lines), evidence=keys[:5]
            )
        return self.plan(
            intent="question",
            clarification="I couldn't find that information on the approved website.",
        )

    def page_target(self, text):
        pid = self.named_page(text)
        if (
            not pid
            and mentions(text, "page")
            and not re.search(r"\b(this|current|active) page\b", text, re.I)
        ):
            raise Clarify("Which existing page should I use?")
        pid = pid or self.active
        if self.selected and self.registry[self.selected]["page"] != pid:
            raise Clarify(
                "The selected element is on a different page. Please clear it first."
            )
        return pid

    def section_target(self, text):
        pid = self.page_target(text)
        sid = self.named_section(pid, text)
        row = self.registry.get(self.selected, {})
        if row and sid and row["section"] != sid:
            raise Clarify("Your selection conflicts with the requested section.")
        sid = sid or row.get("section")
        if not sid:
            raise Clarify(
                "Which section should I change? Please select it or give its name."
            )
        self.section(pid, sid)
        return pid, sid

    async def plan_request(self):
        text = self.request.message
        if re.match(
            r"^(?:what|which|where|when|who|why|how|is|are|does|do|show|list|tell me|can you (?:show|tell))\b",
            text,
            re.I,
        ) or (
            text.endswith("?")
            and not re.match("^(set|change|replace|update) ", text, re.I)
        ):
            return await self.question(text)
        if re.fullmatch(
            r"undo(?: (?:the )?(?:last|previous) (?:edit|change))?[.!]?", text, re.I
        ):
            return self.plan(Change(kind="undo"), scope="site")
        parts = (
            [text]
            if re.search(r'\b(?:to|with)\s+["“‘\x27]', text, re.I)
            else re.split(
                r"(?:;\s*|\s+and\s+)(?=(?:set|change|rewrite|make|improve|update|replace)\s)",
                text,
                flags=re.I,
            )
        )
        if len(parts) > 6:
            raise Clarify("Please request up to six independent edits at once.")
        changes = [await self.operation(part) for part in parts]
        if any(isinstance(c, EditPlan) for c in changes):
            if len(changes) > 1:
                raise Clarify(
                    "Please resolve the existing page before combining these changes."
                )
            return changes[0]
        fields = set()
        for c in changes:
            field = {"rewrite": "copy", "alt": "image"}.get(c.kind, c.kind)
            key = (field, c.target or c.section or c.page)
            if (
                key in fields
                or len(changes) > 1
                and c.kind
                in {
                    "theme",
                    "add_page",
                    "add_section",
                    "move_section",
                    "remove_section",
                }
            ):
                raise Clarify("These changes overlap. Please send them one at a time.")
            fields.add(key)
        roles = {
            "rewrite": "content",
            "theme": "design",
            "layout": "design",
            "image": "image",
            "seo": "seo",
        }
        specialists = [
            roles[c.kind]
            for c in changes
            if c.kind in roles and not (c.kind == "seo" and c.value)
        ]
        first = changes[0]
        if first.kind in ("add_section", "add_page"):
            specialists = ["content", "design"]
            if (
                first.kind == "add_page" or "gallery" in first.value.lower()
            ) and wants_photos(self.job["brief"]["description"]):
                specialists.append("image")
        if specialists and not self.records:
            preferred = ["copy:" + c.section for c in changes if c.section]
            preferred += ["page:" + c.page for c in changes if c.page]
            await self.retrieve(
                text,
                preferred=preferred + ["brand", "design", "navigation", "business"],
            )
        scope = {"theme": "site", "seo": "page", "layout": "section"}.get(
            changes[0].kind, "element"
        )
        if first.kind.endswith("_section"):
            scope = "section"
        if first.kind == "add_page":
            scope = "page"
        return self.plan(
            *changes,
            scope="multiple" if len(changes) > 1 else scope,
            evidence=list(self.scores),
            specialists=specialists,
        )

    async def operation(self, text):
        low = text.casefold()
        structural = page_request(self, text) or section_request(self, text)
        if structural:
            return structural
        match = re.match(
            r"^(?:please\s+)?(?:set|change|update|replace)\s+(.+?)\s+(?:to|with)\s+(.+)$",
            text,
            re.I | re.S,
        )
        subject = match[1] if match else text
        if re.search(r"\balt(?:ernative)? (?:text|description)\b", subject, re.I):
            if not match:
                raise Clarify("What should the replacement alt text say?")
            return self.element("alt", subject, unquote(match[2]))
        if re.search(r"\b(seo|meta (?:title|description))\b", subject, re.I):
            pid = self.page_target(subject)
            fields = [
                f
                for f in ("meta_title", "meta_description")
                if f.split("_")[1] in subject.lower()
            ]
            if match and len(fields) != 1:
                raise Clarify("Please name the metadata field to replace.")
            return Change(
                kind="seo",
                page=pid,
                fields=fields or ["meta_title", "meta_description"],
                value=unquote(match[2]) if match else "",
            )
        if re.search(
            r"\b(whole (?:web)?site|entire (?:web)?site|theme|sitewide|global|color scheme|website (?:look|feel))\b",
            subject,
            re.I,
        ):
            return Change(kind="theme", value=text)
        if re.search(r"\b(photo|image|picture)\b", subject, re.I) and not re.search(
            r"\b(layout|left|right|stack)\b", low
        ):
            if not re.match(
                r"^(?:please\s+)?(?:replace|change|swap|update|set|refresh|choose|find)\b",
                text,
                re.I,
            ):
                raise Clarify("Would you like a replacement image or a layout change?")
            return self.element("image", subject, unquote(match[2]) if match else "")
        if re.search(
            r"\b(layout|stacked|stack|columns?|centered|centred|side by side)\b",
            subject,
            re.I,
        ):
            pid, sid = self.section_target(subject)
            layout = next(
                (
                    value
                    for token, value in (
                        ("left", "image-left"),
                        ("right", "image-right"),
                        ("side by side", "image-right"),
                        ("stack", "stack"),
                        ("center", "centered"),
                        ("centr", "centered"),
                        ("column", "columns"),
                    )
                    if token in low
                ),
                None,
            )
            if not layout:
                raise Clarify(
                    "Choose stacked, centered, image left, image right or two columns."
                )
            return Change(kind="layout", page=pid, section=sid, value=layout)
        if (
            not match or re.search("color|font|size|style", subject, re.I)
        ) and workers.STYLE.search(text):
            return self.element("style", subject, text)
        if re.search(r"\b(color|font|size|style)\b", subject, re.I):
            raise Clarify(
                "Please choose a hex color, supported font or a size from 12px to 72px."
            )
        if re.search(
            r"\b(rewrite|improve|attractive|catchier|engaging|shorter|concise|friendlier|exciting)\b",
            low,
        ) and (
            not match
            or match[2].lower().startswith(("something ", "be more ", "more "))
        ):
            return self.element("rewrite", subject, text)
        if match:
            value = unquote(match[2])
            if not value:
                raise Clarify("What text should replace the current wording?")
            if (
                self.selected
                and self.registry[self.selected]["kind"] == "image"
                and mentions(subject, "this")
            ):
                return self.element("image", subject, value)
            return self.element("copy", match[1], value)
        if self.job["mode"] == "live":
            await self.retrieve(text)
            intent = await workers.request(
                self,
                "manager",
                workers.Intent,
                dict(active_page=self.active, selected=self.selected, last=self.last),
            )
            if intent.intent == "question":
                return await self.question(text)
            if intent.intent == "unchanged":
                return self.plan(
                    intent="unchanged", clarification="No changes requested."
                )
            if intent.intent in ("rewrite", "image"):
                return self.element(
                    intent.intent, subject, text if intent.intent == "rewrite" else ""
                )
            if intent.intent == "seo":
                return Change(
                    kind="seo",
                    page=self.page_target(text),
                    fields=["meta_title", "meta_description"],
                )
        raise Clarify(
            "Please name the page and field to change, or select the element in the preview."
        )
