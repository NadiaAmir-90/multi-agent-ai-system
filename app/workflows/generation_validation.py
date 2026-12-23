"""Validate each worker independently against the same wireframe."""

from collections import Counter
import os

from pydantic import ValidationError
from dotenv import load_dotenv

from app.schemas.content_schema import ContentOutput
from app.schemas.design_schema import DesignOutput
from app.schemas.image_schema import ImageOutput
from app.schemas.wireframe_schema import WireframeOutput
from app.workflows.state import WebsiteBuilderState

load_dotenv()
MAX_ATTEMPTS = int(os.getenv("STUDIO_PAGE_ATTEMPTS", "3"))
if not 1 <= MAX_ATTEMPTS <= 8:
    raise ValueError("STUDIO_PAGE_ATTEMPTS must be between 1 and 8.")
SCHEMAS = {"content": ContentOutput, "design": DesignOutput, "image": ImageOutput}


def _match(label, expected, actual):
    expected, actual = Counter(expected), Counter(actual)
    if expected != actual:
        raise ValueError(
            f"{label}: missing {list((expected - actual).elements())[:5]}, "
            f"unexpected or duplicate {list((actual - expected).elements())[:5]}"
        )


def _content(section, spec, pages, gaps):
    prefix = spec.section_id
    for item in section.missing_information:
        gaps.append(f"{prefix}: {item}")
    targets = [cta.destination_page_id for cta in section.ctas]
    for target in targets:
        if target is None:
            gaps.append(f"{prefix}: CTA destination unspecified")
        elif target not in pages:
            raise ValueError(f"{prefix}: unknown CTA destination {target}")
    required = [cta.destination_page_id for cta in spec.cta_requirements]
    if len(targets) < len(required) or Counter(t for t in required if t) - Counter(
        targets
    ):
        raise ValueError(f"{prefix}: missing required CTA or wrong destination")
    if section.missing_information:
        return
    fields = {
        "heading": section.heading,
        "subheading": section.subheading,
        "paragraph": section.paragraphs,
        "paragraphs": section.paragraphs,
        "items": section.items,
        "cta": section.ctas,
    }
    for element in spec.content_requirements.required_elements:
        key = element.strip().casefold()
        if key in fields and not fields[key]:
            raise ValueError(f"{prefix}: missing required {element}")
    if spec.content_requirements.required_elements and not (
        section.heading
        or section.subheading
        or section.paragraphs
        or section.items
        or spec.cta_requirements
    ):
        raise ValueError(f"{prefix}: missing required copy")


def _check(output, wireframe, gaps, placeholders, *, targets=None):
    pages = {p.page_id for p in wireframe.sitemap}
    sections = {
        (p.page_id, s.section_id): s
        for p in wireframe.page_wireframes
        for s in p.sections
    }
    if isinstance(output, ImageOutput):
        _match(
            "image references",
            (
                (p, s, a.asset_id)
                for (p, s), spec in sections.items()
                for a in spec.image_requirements
            ),
            ((a.page_id, a.section_id, a.asset_id) for a in output.assets),
        )
        placeholders.extend(
            a.asset_id for a in output.assets if a.source == "placeholder"
        )
        return

    _match("page IDs", pages, (p.page_id for p in output.pages))
    _match(
        "section references",
        sections.keys(),
        ((p.page_id, s.section_id) for p in output.pages for s in p.sections),
    )
    if isinstance(output, ContentOutput):
        gaps.extend(output.missing_information)
    for page in output.pages:
        for section in page.sections:
            spec = sections[page.page_id, section.section_id]
            if isinstance(output, ContentOutput):
                _content(section, spec, targets or pages, gaps)
            else:
                _match(
                    f"{spec.section_id} components",
                    spec.components,
                    section.component_order,
                )
                _match(
                    f"{spec.section_id} assets",
                    (a.asset_id for a in spec.image_requirements),
                    (a.asset_id for a in section.image_placements),
                )


def validate_generation_outputs(state: WebsiteBuilderState) -> WebsiteBuilderState:
    wireframe = WireframeOutput.model_validate(state["wireframe"])
    errors = {}
    gaps = list(wireframe.missing_information)
    placeholders = []
    pending, failed = [], []
    for name, schema in SCHEMAS.items():
        error = state.get("generation_errors", {}).get(name)
        if error is None:
            local_gaps = []
            try:
                output = schema.model_validate(
                    state.get("generation_results", {}).get(name)
                )
                if name == "design" and state.get("global_design_system"):
                    if (
                        output.design_system.model_dump(mode="json")
                        != state["global_design_system"]
                    ):
                        raise ValueError(
                            "Design system differs from the approved site plan"
                        )
                _check(output, wireframe, local_gaps, placeholders)
                gaps.extend(local_gaps)
            except ValidationError as exc:
                issue = exc.errors(include_input=False)[0]
                error = f"Invalid {name} at {issue['loc']}: {issue['type']}"
            except ValueError as exc:
                error = str(exc)
        errors[name] = error
        if error is not None:
            exhausted = (
                state.get("generation_attempts", {}).get(name, 0) >= MAX_ATTEMPTS
            )
            (failed if exhausted else pending).append(name)

    return {
        "generation_errors": errors,
        "generation_missing_information": list(dict.fromkeys(gaps)),
        "generation_placeholders": placeholders,
        "pending_generation_workers": pending,
        "failed_generation_workers": failed,
        "generation_validated": not pending and not failed,
        "generation_error": (
            "Attempts exhausted: " + ", ".join(failed) if failed else None
        ),
    }
