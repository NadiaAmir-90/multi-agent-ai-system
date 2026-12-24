"""A separate LangGraph for approved projects. No analysis or build nodes."""

import asyncio
import json
from pathlib import Path
from copy import deepcopy
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from app.agents.edit_agents.edit_manager import Site
from app.agents.edit_agents import edit_specialists
from app.agents.edit_agents.edit_structure import apply_structure
from app.agents.execution_agents.website_generator import render_incremental
from app.agents.execution_agents.qa import inspect_website
from app.schemas.edit_schema import EditPlan, EditResult, EditRequest, Clarify, Rejected
from app.web import versions
from app.graphs.execution_graphs.intake import Brief
from app.graphs.generation_graphs.generation_validation import validate_generation_outputs


class State(TypedDict, total=False):
    job: dict
    doc: dict
    request: EditRequest
    site: Site
    plan: EditPlan
    proposals: list
    result: EditResult


def result(state, outcome, message, **details):
    request, job = state["request"], state["job"]
    pid = details.pop("page_id", request.active_page_id)
    return EditResult(
        request_id=request.request_id,
        revision=job["revision"],
        outcome=outcome,
        message=message,
        page_id=pid,
        preview_route=job["pages"].get(pid),
        **details,
    )


async def manager(state):
    site = Site(state["job"], deepcopy(state["doc"]), state["request"])
    plan = await site.plan_request()
    if plan.intent != "change":
        outcome = "answer" if plan.intent == "question" else plan.intent
        return {
            "result": result(
                state,
                outcome,
                plan.clarification,
                evidence=plan.evidence,
                retrieval=site.mode,
                scores=site.scores,
            )
        }
    return {"site": site, "plan": plan}


async def propose(state):
    changes = state["plan"].operations
    outputs = await asyncio.gather(
        *(edit_specialists.propose(state["site"], c) for c in changes),
        return_exceptions=True,
    )
    for output in outputs:
        if isinstance(output, BaseException):
            raise output
    return {"proposals": outputs}


def candidate(state):
    site, plan = state["site"], state["plan"]
    job = dict(site.job)
    previous = job.get("_version", {}).get("hashes") or versions.digest(site.root)
    if previous != versions.digest(site.root):
        raise Rejected(
            "The approved files changed after QA. Restore a checked version."
        )
    dirty = set()
    replace = {}
    subjects = set()
    alt = {}
    navigation = False
    styles = deepcopy(job.get("_styles") or {})
    targets = plan.targets
    page = site.active
    updates = []
    accepted = []
    for change, proposal in zip(plan.operations, state["proposals"], strict=True):
        before = len(updates)
        if change.kind == "undo":
            earlier = [
                v["revision"]
                for v in versions.history(job)
                if v["revision"] < job["revision"]
            ]
            if not earlier:
                raise Clarify("There is no earlier version to restore.")
            versions.restore(job, max(earlier))
            page = site.active if site.active in job["pages"] else site.home
            updates.append(f"Restored revision {max(earlier)}")
        elif change.kind in ("copy", "rewrite"):
            parent, field = site.field(change.target)
            value = proposal.text if proposal else change.value
            if parent[field] != value:
                parent[field] = value
                dirty.add(change.page)
                updates.append(f"Updated {change.target}")
                page = change.page
        elif change.kind == "style":
            old = styles.get(change.target, {})
            rule = {**old, **proposal} if proposal else {}
            if old != rule:
                if rule:
                    styles[change.target] = rule
                else:
                    styles.pop(change.target, None)
                updates.append(f"Updated the style of {change.target}")
                if change.page != "site":
                    page = change.page
        elif change.kind == "theme":
            design = proposal.model_dump(mode="json")
            if design != site.results["design"]["design_system"]:
                site.doc["global_design_system"] = site.results["design"][
                    "design_system"
                ] = design
                updates.append("Updated the shared website theme")
        elif change.kind == "layout":
            page = change.page
            section = site.section(page, change.section, "design")
            spec = site.section(page, change.section, "wire")
            if proposal.layout in ("image-left", "image-right") and not section.get(
                "image_placements"
            ):
                raise Clarify("That section has no image. Choose stacked or centered.")
            if section["layout_type"] != proposal.layout:
                section.update(
                    layout_type=proposal.layout,
                    desktop_columns=2 if proposal.layout == "columns" else 1,
                    mobile_columns=1,
                    responsive_behavior="Stack on mobile",
                )
                spec["design_requirements"].update(
                    layout_type=proposal.layout,
                    component_arrangement=proposal.layout,
                    responsive_behavior="Stack on mobile",
                )
                dirty.add(page)
                updates.append(f"Changed the layout of {change.section}")
        elif change.kind == "seo":
            page = change.page
            meta = site.page(page)
            if any(meta[k] != getattr(proposal, k) for k in change.fields):
                meta.update({k: getattr(proposal, k) for k in change.fields})
                dirty.add(page)
                updates.append(f"Updated {site.pages[page]} metadata")
        elif change.kind in (
            "add_page",
            "add_section",
            "remove_section",
            "move_section",
        ):
            page = change.page
            navigation = change.kind == "add_page"
            summary = apply_structure(site, change, proposal, styles)
            if site.doc != state["doc"]:
                updates.append(summary)
                dirty.add(page)
        elif change.kind == "alt":
            page = change.page
            asset = site.asset(change.target)
            key = asset["asset_id"]
            text = edit_specialists.safe_text(change.value)
            if key not in site.photos and not asset.get("source_url"):
                raise Clarify("This is a placeholder. Choose an actual image first.")
            if text != site.photos.get(key, {}).get("alt", asset["alt_text"]):
                asset["alt_text"] = alt[key] = text
                dirty.add(page)
                updates.append(f"Updated the alt text of {change.target}")
        elif change.kind == "image":
            page = change.page
            asset = site.asset(change.target)
            if proposal.asset_id != asset["asset_id"]:
                raise Rejected("The requested image no longer matches the selection.")
            if proposal.explicit_subject:
                subjects.add(proposal.asset_id)
                asset["search_keywords"] = proposal.keywords
            replace[asset["asset_id"]] = asset
            dirty.add(page)
            updates.append(f"Replaced {change.target}")
        else:
            raise Rejected("Unsupported operation.")
        if len(updates) > before:
            accepted.append(change)
    if not updates:
        return {
            "result": result(
                state, "unchanged", "That value is already in place.", targets=targets
            )
        }
    if job["revision"] == plan.base_revision:
        job["_styles"] = styles
        model = dict(
            site.doc,
            business_id=job["id"],
            brand_approved=True,
            business_information=Brief(**job["brief"]).information(),
            style_overrides=job.get("_styles") or {},
            photo_alt=alt,
            photo_subjects=subjects,
        )
        model.update(validate_generation_outputs(model))
        if not model["generation_validated"]:
            raise Rejected(
                "The proposed changes conflict with the page structure or links."
            )
        build = model["generated_website"] = render_incremental(
            model,
            site.root,
            dirty,
            replace=replace,
            navigation=navigation,
            photo_mode="offline" if job["mode"] == "demo" else None,
        )
        for key, asset in replace.items():
            photo = build["photos"].get(key)
            if not photo or photo["id"] == site.photos.get(key, {}).get("id"):
                raise Rejected(
                    "No different matching photo is available. Add a local photo and retry."
                )
            asset.update(alt_text=photo["alt"], description=photo["alt"])
        registry = json.loads(
            (Path(build["directory"]) / "data/elements.json").read_text(
                encoding="utf-8"
            )
        )
        if set(styles) - registry.keys():
            raise Rejected("A saved style no longer points to an element.")
        report = inspect_website(model)
        if not report.passed:
            raise Rejected(
                "The edit failed quality checks. The previous preview is unchanged."
            )
        job.update(
            _document=site.doc,
            _directory=build["directory"],
            pages=build["pages"],
            revision=plan.base_revision + 1,
            qa=report.model_dump(mode="json"),
        )
        if plan.operations[0].kind in ("layout", "add_section", "move_section"):
            targets = [
                k
                for k, row in registry.items()
                if row["kind"] == "section"
                and row["section"] == plan.operations[0].section
            ]
        job["_last_target"] = next(
            (k for k in reversed(targets) if k in registry), None
        )
        from app.database.memory import record_decision

        for change in accepted:
            record_decision(
                job, job["revision"], change.kind,
                change.target or change.section or change.page, change.section, change.page,
            )
        versions.remember(job, ", ".join(updates))
    current = job["_version"]["hashes"]
    changed = sorted(
        k for k in previous.keys() | current.keys() if previous.get(k) != current.get(k)
    )
    return {
        "job": job,
        "result": result(
            dict(state, job=job),
            "applied",
            ". ".join(updates) + ".",
            targets=targets,
            page_id=page,
            changed_files=changed,
            qa_passed=True,
            agents=plan.specialists,
            evidence=plan.evidence,
            retrieval=site.mode,
            scores=site.scores,
        ),
    }


def build_edit_graph():
    graph = StateGraph(State)
    graph.add_node("manager", manager)
    graph.add_node("specialists", propose)
    graph.add_node("writer", candidate)
    graph.add_edge(START, "manager")
    graph.add_conditional_edges(
        "manager",
        lambda s: END if s.get("result") else "specialists",
        ["specialists", END],
    )
    graph.add_edge("specialists", "writer")
    graph.add_edge("writer", END)
    return graph.compile()


edit_graph = build_edit_graph()
