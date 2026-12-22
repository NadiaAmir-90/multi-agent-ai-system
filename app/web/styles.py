"""Apply a small, typed style vocabulary to an existing site. No agent calls."""

from pathlib import Path
import re
import json
from app.agents.execution_agents.website_generator import render_website
from app.agents.execution_agents.qa import inspect_website
from app.workflows.intake import Brief

FONTS = ("Georgia", "Arial", "Verdana", "Tahoma", "Garamond", "Helvetica")


def parse_style(text):
    if text.lower().strip() == "reset":
        return {}
    rule = {}
    for token in text.replace(",", " ").lower().split():
        if re.fullmatch("#[a-f0-9]{6}", token):
            rule["color"] = token
        elif token in (f.lower() for f in FONTS):
            rule["font-family"] = token.capitalize()
        elif re.fullmatch("[0-9]{2}px", token) and 12 <= int(token[:-2]) <= 72:
            rule["font-size"] = token
        else:
            raise ValueError(
                "Use a hex color, a size from 12px to 72px, a supported font or reset."
            )
    if not rule:
        raise ValueError("Enter at least one style value.")
    return rule


def restyle(job, doc, target, text):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", target):
        raise ValueError("Invalid element.")
    current = Path(job["_directory"]).resolve()
    if not current.is_relative_to(Path("generated_sites").resolve()):
        raise ValueError("Unknown build.")
    registry = json.loads((current / "data/elements.json").read_text(encoding="utf-8"))
    if registry.get(target, {}).get("kind") != "text":
        raise ValueError("Select an editable text element.")
    change = parse_style(text)
    overrides = job.setdefault("_styles", {})
    if change:
        overrides.setdefault(target, {}).update(change)
    else:
        overrides.pop(target, None)
    state = dict(
        doc,
        business_id=job["id"],
        business_information=Brief(**job["brief"]).information(),
        generation_validated=True,
        brand_approved=True,
    )
    site = state["generated_website"] = render_website(state, previous=current)
    root = Path(site["directory"])
    if (
        json.loads((root / "data/elements.json").read_text(encoding="utf-8"))
        != registry
    ):
        raise ValueError("The element list has changed. Rebuild before editing.")
    with (root / "assets/css/styles.css").open("a", encoding="utf-8") as out:
        for key, values in overrides.items():
            css = ";".join(f"{k}:{v}" for k, v in values.items())
            out.write(f"\n#el-{key}{{{css}}}\n")
    report = inspect_website(state)
    if not report.passed:
        raise ValueError(
            "The edit failed quality checks. Your original site is unchanged."
        )
    job.update(_directory=site["directory"], qa=report.model_dump(mode="json"))
