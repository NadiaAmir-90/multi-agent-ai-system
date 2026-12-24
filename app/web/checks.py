"""Inspect saved outputs locally. No provider calls or workflow changes."""

from pydantic import BaseModel, ValidationError
from typing import Any, Literal

from app.schemas.audience_schema import AudienceAnalysis
from app.schemas.design_schema import GlobalDesignSystem
from app.schemas.brand_schema import BrandGuidelines
from app.schemas.competitor_schema import CompetitorAnalysisReport
from app.schemas.niche_schema import NicheAnalysis
from app.schemas.seo_schema import SEOAnalysisReport
from app.schemas.wireframe_schema import WireframeOutput
from app.graphs.generation_graphs.context_builder import to_dict
from app.graphs.generation_graphs.generation_validation import (
    SCHEMAS,
    validate_generation_outputs,
)

RESEARCH = dict(
    niche=NicheAnalysis,
    audience=AudienceAnalysis,
    competitor=CompetitorAnalysisReport,
    seo=SEOAnalysisReport,
)
MODELS = dict(
    **RESEARCH,
    brand=BrandGuidelines,
    wireframe=WireframeOutput,
    global_design=GlobalDesignSystem,
    **SCHEMAS,
)


class Check(BaseModel):
    stage: str
    status: Literal["passed", "failed", "skipped", "pending", "missing", "review"]
    detail: str
    output: dict[str, Any] | None = None


class Report(BaseModel):
    mode: str
    revision: int
    brief: dict[str, str] | None
    checks: list[Check]
    warnings: list[str]


def snapshot(state):
    # Keep just the data needed for review, never the entire checkpoint, raw
    # provider exceptions, model prompts, thread configuration or local paths.
    results = {}
    for key in RESEARCH:
        output = state.get(key + "_analysis")
        if output is None:
            worker = state.get("worker_results", {}).get(key, {})
            if worker.get("status") == "success":
                output = worker.get("data")
        results[key] = to_dict(output)
    results.update(
        global_design=to_dict(state.get("global_design_system")),
        brand=to_dict(state.get("brand_guidelines")),
        wireframe=to_dict(state.get("wireframe")),
    )
    for key in SCHEMAS:
        results[key] = to_dict(state.get("generation_results", {}).get(key))
    site = state.get("generated_website") or {}
    if site:
        results["render"] = {k: site.get(k, {}) for k in ("pages", "photos")}
    results["errors"] = {
        k: v for k, v in state.get("generation_errors", {}).items() if v
    }
    results["failed"] = state.get("failed_workers") or []
    return results


def report(job):
    data = job.get("_outputs", {})
    checks = []
    warnings = []
    reference = None
    issues = dict(data.get("errors", {}))

    def add(stage, status, detail, output=None):
        checks.append(Check(stage=stage, status=status, detail=detail, output=output))

    def missing(stage):
        if (
            stage in job.get("_failed", [])
            or stage in data.get("failed", [])
            or stage in issues
        ):
            add(
                stage,
                "failed",
                issues.get(stage) or "Worker failed. Check the server log.",
            )
        elif job["status"] == "ready" or stage in job.get("_done", []):
            add(stage, "missing", "Expected output is unavailable.")
        else:
            add(stage, "pending", "No saved output yet.")

    for name, schema in MODELS.items():
        if job["mode"] == "demo" and (name in RESEARCH or name == "global_design"):
            add(name, "skipped", "Demo skips AI research.")
            continue
        if name == "wireframe":
            approved = bool(job.get("_approved"))
            add(
                "approval",
                "passed" if approved else "pending",
                "Brand approved." if approved else "Waiting for your approval.",
            )
        raw = data.get(name)
        if raw is None:
            missing(name)
            continue
        try:
            value = schema.model_validate(raw)
        except ValidationError as exc:
            error = exc.errors(include_input=False, include_context=False)[0]
            add(name, "failed", f"Invalid field {error['loc']} ({error['type']}).")
            continue
        output = value.model_dump(mode="json")
        if name == "wireframe":
            reference = value
            cross = validate_generation_outputs(
                dict(
                    wireframe=value,
                    global_design_system=data.get("global_design"),
                    generation_results={k: data.get(k) for k in SCHEMAS},
                )
            )
            issues.update(
                {
                    k: v
                    for k, v in cross["generation_errors"].items()
                    if v and k not in issues and data.get(k) is not None
                }
            )
            warnings.extend(cross["generation_missing_information"])
        if name in issues:
            add(name, "failed", issues[name], output)
        elif name in SCHEMAS and reference is None:
            add(name, "review", "Cannot compare with a valid wireframe.", output)
        elif (
            name in ("niche", "brand")
            and job.get("brief")
            and (
                output.get("business_name", output.get("brand_name", ""))
                .strip()
                .casefold()
                != job["brief"]["name"].strip().casefold()
            )
        ):
            add(
                name,
                "review",
                "The name differs from the submitted business name.",
                output,
            )
        elif name == "seo" and (not value.primary_keywords or not value.page_seo):
            add(
                name,
                "review",
                "Check missing primary keywords or page recommendations.",
                output,
            )
        elif name == "competitor" and (
            not value.direct_competitors
            or any(not c.website_url for c in value.direct_competitors)
        ):
            add(
                name, "review", "Direct competitors or source URLs are missing.", output
            )
        else:
            detail = (
                "Schema and wireframe references checked."
                if name in SCHEMAS
                else "Schema checked."
            )
            add(name, "passed", detail, output)

    if data.get("render"):
        pages = set(data["render"]["pages"])
        match = reference and pages == {p.page_id for p in reference.sitemap}
        add(
            "render",
            "passed" if match else "failed",
            (
                "Page IDs match the sitemap."
                if match
                else "Check rendered pages against the sitemap."
            ),
            data["render"],
        )
    else:
        missing("render")
    qa = job.get("qa")
    if qa:
        ok = (
            qa.get("passed") and not qa.get("errors") and qa.get("pages_checked", 0) > 0
        )
        add("qa", "passed" if ok else "failed", "Static file checks.", qa)
        warnings.extend(qa.get("warnings", []))
    else:
        missing("qa")
    return Report(
        mode=job["mode"],
        revision=job["revision"],
        brief=job.get("brief"),
        checks=checks,
        warnings=list(dict.fromkeys(warnings)),
    )
