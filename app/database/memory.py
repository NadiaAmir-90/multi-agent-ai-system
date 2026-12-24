"""Bounded summaries from typed reports and verified website changes."""

import json

FIELDS = {
    "niche": ("business_niche", "business_model", "location", "market_positioning", "products_and_services"),
    "audience": ("primary_audience", "content_preferences", "design_preferences"),
    "competitor": ("direct_competitors", "market_gaps", "differentiation_opportunities", "website_recommendations"),
    "seo": ("primary_keywords", "secondary_keywords", "local_seo_keywords", "content_ideas"),
}
ROLE_RESEARCH = {
    "content": ("audience", "niche", "seo"),
    "design": ("audience", "competitor"),
    "image": ("niche",),
    "seo": ("seo", "niche", "competitor"),
}
ROLE_SOURCES = {
    "content": {"copy", "brand", "business", "page", "navigation"},
    "design": {"design", "brand", "style", "layout", "navigation"},
    "image": {"image", "brand", "business", "design"},
    "seo": {"page", "brand", "copy", "business", "navigation"},
}


def summaries(outputs):
    reports = {}
    for role, fields in FIELDS.items():
        row = outputs.get(role) or {}
        if hasattr(row, "model_dump"):
            row = row.model_dump(mode="json")
        parts = []
        for key in fields:
            if row.get(key):
                value = json.dumps(row[key], ensure_ascii=False, sort_keys=True)
                parts.append(key.replace("_", " ") + " = " + value[:170])
        if parts:
            reports[role] = " | ".join(parts)[:750]
    return reports


def evidence(site, role, page=None):
    """Explicitly scope proposals even when the edit manager resolved multiple pages."""
    chosen = {}
    for key in site.scores:
        row = site.records.get(key)
        if not row or (page and row.page and row.page != page):
            continue
        if role != "manager" and row.kind not in ROLE_SOURCES.get(role, set()):
            continue
        chosen[key] = row.text[:700]
        if len(chosen) == (5 if role == "manager" else 3):
            break
    for name in ROLE_RESEARCH.get(role, ()):
        key = "research:" + name
        if key in site.records and len(chosen) < 5:
            chosen[key] = site.records[key].text[:500]
    return chosen


def record_decision(job, revision, kind, target, section="", page=""):
    """Keep the latest accepted action per field. Values live in the document itself."""
    actions = job["_decisions"] = dict(job.get("_decisions") or {})
    if kind == "remove_section":
        for key in list(actions):
            if actions[key].get("section") == section:
                del actions[key]
    field = {"rewrite": "copy", "add_section": "structure", "move_section": "structure",
             "remove_section": "structure", "alt": "image"}.get(kind, kind)
    key = field + ":" + (target or "site")
    actions[key] = dict(revision=revision, action=kind, target=target or "site",
                        page=page, section=section)
    if len(actions) > 40:
        oldest = min(actions, key=lambda k: (actions[k]["revision"], k))
        del actions[oldest]
