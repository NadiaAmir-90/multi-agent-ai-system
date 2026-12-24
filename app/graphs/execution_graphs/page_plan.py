"""Explicit page lists and canonical aliases shared by intake, generation and editing."""

import re
from hashlib import sha256

_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
_HEADER = re.compile(
    r"\b(?:(?:create|build|make|generate|include|plan|design|add)\s+)?"
    r"(?:(?:exactly|these|the following)\s+)?"
    r"(?:(?P<count>\d{1,3}|" + "|".join(_NUMBERS) + r")\s+)?"
    r"(?:website\s+)?(?(count)pages?|pages)\s*(?::|[-–—]|including\b|named\b)",
    re.I,
)
_ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s*(.+?)\s*$")
_ALIASES = {
    "about-us": "about",
    "contact-us": "contact",
    "faqs": "faq",
    "frequently-asked-questions": "faq",
    "homepage": "home",
    "home-page": "home",
}


def page_key(name):
    key = re.sub("[^a-z0-9]+", "-", name.casefold()).strip("-")
    if not key or key == "site":
        key = "page-" + sha256(name.encode()).hexdigest()[:12]
    return _ALIASES.get(key, key)


def read_pages(text):
    """Return an ordered ID to label mapping, public introduction and design notes."""
    match = _HEADER.search(text)
    if not match:
        match = re.search(
            r"\b(?:with|include|including|needs?)\s+(?:the\s+)?"
            r"(?P<labels>home(?:page)?\s*,\s+[^.;\n]{1,300}?)\s+pages\b[.]?",
            text,
            re.I,
        )
        if not match:
            return {}, text, ""
        remaining = [match["labels"], text[match.end() :]]
    else:
        remaining = text[match.end() :].strip().splitlines()
    if not remaining:
        return {}, text, ""
    titles = []
    if _ITEM.match(remaining[0]):
        while remaining:
            row = remaining[0].strip()
            if not row:
                remaining.pop(0)
                continue
            item = _ITEM.fullmatch(row)
            if not item:
                break
            titles.append(item.group(1))
            remaining.pop(0)
    else:
        line, *tail = re.split(r"[.;]\s+", remaining.pop(0).strip(), 1)
        line = line.rstrip(".")
        remaining = tail + remaining
        titles = re.split(r"\s*[,|]\s*|\s+and\s+(?=[^,|]+$)", line, flags=re.I)
        if len(titles) > 1:
            titles[-1] = re.sub(r"^and\s+", "", titles[-1], flags=re.I)

    labels = [" ".join(t.strip(" *").split()) for t in titles if t.strip(" *")]
    plan = {page_key(t): t for t in labels}
    count = (match.groupdict().get("count") or "").lower()
    expected = (
        int(count)
        if count.isdecimal()
        else _NUMBERS.index(count) if count else len(labels)
    )
    if len(plan) != len(labels) or len(plan) != expected or not 1 <= len(plan) <= 20:
        raise ValueError("Check the requested page count and unique page names.")
    return plan, text[: match.start()].strip(), "\n".join(remaining).strip()


def revised_description(description: str, feedback: str) -> str:
    """An explicit replacement list supersedes the old list, keeping other constraints."""
    pages, _, _ = read_pages(feedback)
    if not pages:
        return description
    _, intro, notes = read_pages(description)
    return "\n".join(part for part in (intro, notes, "Pages: " + ", ".join(pages.values())) if part)


def default_pages(niche, shop=False):
    """Offline defaults. Live planning also sees the business goals and research."""
    for pattern, label in (
        (r"restaurant|caf[eé]|coffee shop|bakery|catering|dining|bistro", "Menu"),
        (r"hotel|resort|guesthouse|lodging", "Rooms"),
        (r"travel|tourism|tour operator", "Destinations"),
        (r"real estate|property", "Listings"),
        (r"photograph|portfolio|architect", "Portfolio"),
        (r"shop|store|retail|e-?commerce|jewell?ery", "Shop"),
    ):
        if re.search(pattern, niche, re.I):
            break
    else:
        label = "Shop" if shop else "Services"
    return {
        "home": "Home",
        page_key(label): label,
        "about": "About",
        "contact": "Contact",
        "faq": "FAQ",
    }


def check_requested_pages(wire, requested):
    if not requested:
        return
    names = [page_key(p.page_name) for p in wire.sitemap]
    if set(names) != set(requested) or len(names) != len(requested):
        raise ValueError("The sitemap must match the explicit page list.")
