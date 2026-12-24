"""Page-level Send payloads, deterministic validation and a single ordered join."""

import logging
from types import SimpleNamespace

from langgraph.types import Send
from pydantic import ValidationError

from app.schemas.design_schema import PageDesign, DesignOutput
from app.schemas.wireframe_schema import PageWireframe, WireframeOutput
from app.utils.usage import agent_scope
from app.graphs.generation_graphs.context_builder import page_contexts
from app.graphs.generation_graphs.generation_validation import (
    MAX_ATTEMPTS,
    SCHEMAS,
    _check,
    validate_generation_outputs,
)
from app.graphs.state import WebsiteBuilderState

log = logging.getLogger(__name__)


def dispatch_pages(state, *, only=None):
    tasks = []
    for page, role, context in page_contexts(state, only=only):
        pid = page["page_id"]
        key = f"{role}:{pid}"
        previous = state.get("page_tasks", {}).get(key, {})
        if previous.get("plan") != state["design_plan_key"]:
            previous = {}
        if "result" in previous or previous.get("round_attempt", 0) >= MAX_ATTEMPTS:
            continue
        if previous.get("error"):
            context["previous_error"] = previous["error"]
        tasks.append(
            Send(
                "page_worker",
                {
                    "business_id": state["business_id"],
                    "design_plan_key": state["design_plan_key"],
                    "generation_worker_name": role,
                    "page_id": pid,
                    "page_spec": page,
                    "generation_context": context,
                    "page_tasks": {key: previous},
                },
            )
        )
    # Let different pages start together even with a small HTTP budget.
    tasks.sort(key=lambda t: tuple(SCHEMAS).index(t.arg["generation_worker_name"]))
    return tasks or "collect_pages"


def validate_leaf(role, raw, spec, context):
    page = PageWireframe.model_validate(spec)
    local = SimpleNamespace(sitemap=[page], page_wireframes=[page])
    if role == "design":
        # Extra fields are forbidden, including an otherwise valid replacement palette.
        page_design = PageDesign.model_validate(raw)
        value = DesignOutput(
            design_system=context["global_design_system"], pages=[page_design]
        )
    else:
        value = SCHEMAS[role].model_validate(raw)
    _check(value, local, [], [], targets={p["page_id"] for p in context["sitemap"]})
    if role == "content":
        for section in value.pages[0].sections:
            for index, item in enumerate(section.items):
                # Persist the renderer's original key so a reorder cannot transfer styles.
                if not item.item_id:
                    item.item_id = str(index)
    return (page_design if role == "design" else value).model_dump(mode="json")


async def run_leaf(state: WebsiteBuilderState, registry):
    role, pid = state["generation_worker_name"], state["page_id"]
    key = f"{role}:{pid}"
    old = state["page_tasks"][key]
    attempt = old.get("attempt", 0) + 1
    row = dict(
        plan=state["design_plan_key"],
        page_id=pid,
        agent_name=role,
        attempt=attempt,
        round_attempt=old.get("round_attempt", 0) + 1,
        errors=list(old.get("errors", [])),
    )
    context = state["generation_context"]
    with agent_scope(role, pid, attempt) as usage:
        try:
            response = await registry[role](context)
            raw = response.model_dump(mode="json")
        except ValidationError as exc:
            issues = exc.errors(include_input=False)
            details = " | ".join(
                f"location={issue['loc']}, "
                f"type={issue['type']}, "
                f"message={issue['msg']}"
                for issue in issues
            )
            row["error"] = f"Validation failed: {details}"
        except Exception as exc:
            row["error"] = f"Generation failed ({type(exc).__name__})."
        else:
            try:
                row["result"] = validate_leaf(role, raw, state["page_spec"], context)
            except ValidationError as exc:
                issues = exc.errors(include_input=False)
                details = " | ".join(
                    f"location={issue['loc']}, "
                    f"type={issue['type']}, "
                    f"message={issue['msg']}"
                    for issue in issues
                )
                row["error"] = f"Validation failed: {details}"
            except ValueError as exc:
                row["error"] = str(exc)[:250]
    if "error" in row:
        row["errors"].append(row["error"])
        log.warning("Generation %s attempt %d: %s", key, attempt, row["error"])
    return {"page_tasks": {key: row}, "page_usage": dict(usage)}


def collect_pages(state: WebsiteBuilderState):
    wire = WireframeOutput.model_validate(state["wireframe"])
    failures, pending, errors, results, attempts = [], [], {}, {}, {}
    for role in SCHEMAS:
        rows = []
        problems = []
        for page in wire.page_wireframes:
            key = f"{role}:{page.page_id}"
            row = state["page_tasks"][key]
            if row["plan"] != state["design_plan_key"]:
                raise ValueError(f"Stale result for {key}")
            attempts[role] = max(attempts.get(role, 0), row["round_attempt"])
            if "result" in row:
                rows.append(row["result"])
            else:
                problems.append(key + " " + row["error"])
                (failures if row["round_attempt"] >= MAX_ATTEMPTS else pending).append(
                    key
                )
        errors[role] = " | ".join(problems) or None
        if problems:
            continue
        if role == "design":
            results[role] = dict(
                design_system=state["global_design_system"], pages=rows
            )
        elif role == "content":
            results[role] = dict(
                pages=[p for r in rows for p in r["pages"]],
                missing_information=[g for r in rows for g in r["missing_information"]],
            )
        else:
            results[role] = dict(assets=[a for r in rows for a in r["assets"]])
    return dict(
        generation_results=results,
        generation_errors=errors,
        generation_attempts=attempts,
        pending_page_tasks=pending,
        failed_page_tasks=failures,
    )


def validate_site(state: WebsiteBuilderState):
    report = validate_generation_outputs(state)
    if state["failed_page_tasks"]:
        report["generation_error"] = "Attempts exhausted: " + ", ".join(
            state["failed_page_tasks"]
        )
    if (
        not state["pending_page_tasks"]
        and not state["failed_page_tasks"]
        and not report["generation_validated"]
    ):
        # A whole-site invariant failed despite valid leaves. Replaying an arbitrary page is unsafe.
        raise ValueError(f"Generation join failed: {report['generation_errors']}")
    return report
