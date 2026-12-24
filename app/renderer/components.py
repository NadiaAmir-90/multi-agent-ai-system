"""Approved layout components. No raw HTML, CSS or paths from agent responses."""

import re
from html import escape as esc
from hashlib import sha256


def safe(value):
    if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", value):
        return value
    return "key-" + sha256(value.encode()).hexdigest()[:16]


class Elements:
    """The same page/section/role always identifies the same editable node."""

    def __init__(self):
        self.rows = {}

    def attrs(self, page, section, role, kind="text"):
        key = "-".join(map(safe, (page, section, role)))
        info = dict(page=page, section=section, role=role, kind=kind)
        if key in self.rows and (page != "site" or self.rows[key] != info):
            raise ValueError("Duplicate editable element: " + key)
        self.rows[key] = info
        html_id = esc(section) if kind == "section" else "el-" + key
        return f'id="{html_id}" data-element-id="{key}" data-edit="{kind}"'


def header(brand, menu, current, routes, ids):
    links = []
    for pid, label in menu:
        active = ' aria-current="page"' if current == pid else ""
        links.append(
            f'<a {ids.attrs("site","header","link-"+pid)} href="{routes[pid]}"{active}>{esc(label)}</a>'
        )
    return (
        f'<header><div class="wrap top"><a class="brand" href="index.html"><i aria-hidden="true"></i>'
        f'<span {ids.attrs("site","header","brand")}>{brand}</span></a>'
        f'<nav aria-label="Primary">{"".join(links)}</nav></div></header>'
    )


def footer(brand, links, routes, ids):
    groups = [[], []]
    for pid, label in links:
        secondary = bool(
            re.search(
                r"faq|help|contact|privacy|terms|support|policy",
                pid + " " + label,
                re.I,
            )
        )
        groups[int(secondary)].append(
            f'<a {ids.attrs("site","footer","link-"+pid)} href="{routes[pid]}">{esc(label)}</a>'
        )
    columns = "".join(
        f'<nav aria-label="Footer {label}"><b>{label}</b>{"".join(group)}</nav>'
        for label, group in zip(["Explore", "Help"], groups)
        if group
    )
    return f'<footer><div class="wrap bottom"><strong {ids.attrs("site","footer","brand")}>{brand}</strong>{columns}</div></footer>'


def section(pid, copy, layout, assets, sources, routes, ids, hero):
    sid = copy.section_id

    def attrs(role, kind="text"):
        return ids.attrs(pid, sid, role, kind)

    media = []
    for placement in layout.image_placements:
        a = assets[placement.asset_id]
        src, alt = sources[a.asset_id]
        if a.source != "placeholder" and not src.startswith(("https://", "http://")):
            raise ValueError("Unsupported image URL")
        priority = 'fetchpriority="high"' if hero else 'loading="lazy"'
        media.append(
            f'<figure data-asset-id="{esc(a.asset_id)}"><img {attrs("image-"+a.asset_id,"image")} '
            f'src="{esc(src)}" alt="{esc(alt)}" width="{a.width}" height="{a.height}" {priority}></figure>'
        )
    tag = "h1" if hero else "h2"
    text = (
        f'<{tag} {attrs("heading")}>{esc(copy.heading)}</{tag}>' if copy.heading else ""
    )
    if copy.subheading:
        text += f'<p {attrs("subheading")}><strong>{esc(copy.subheading)}</strong></p>'
    for i, paragraph in enumerate(copy.paragraphs):
        text += f'<p {attrs("paragraph-"+str(i))}>{esc(paragraph)}</p>'
    for i, cta in enumerate(copy.ctas):
        if cta.destination_page_id is not None:
            text += f'<a class="button" {attrs("cta-"+str(i))} href="{routes[cta.destination_page_id]}">{esc(cta.label)}</a>'
    cards = []
    for i, item in enumerate(copy.items):
        key = item.item_id or str(i)
        title = attrs("item-" + key + "-title")
        desc = attrs("item-" + key + "-description")
        if "faq" in sid.lower():
            cards.append(
                f"<details><summary {title}>{esc(item.title)}</summary><p {desc}>{esc(item.description)}</p></details>"
            )
        else:
            cards.append(
                f"<article><h3 {title}>{esc(item.title)}</h3><p {desc}>{esc(item.description)}</p></article>"
            )
    if not (text or cards or media):
        return ""
    variant = "hero" if hero else "feature" if media else "plain"
    body = (f'<div class="copy">{text}</div>' if text else "") + (
        f'<div class="media">{"".join(media)}</div>' if media else ""
    )
    grid = "answers" if "faq" in sid.lower() else "cards"
    more = (
        f'<div class="{grid}" data-columns="{min(4,layout.desktop_columns)}" data-mobile="{min(2,layout.mobile_columns)}">{"".join(cards)}</div>'
        if cards
        else ""
    )
    return (
        f'<section class="{variant}" {attrs("section","section")} data-layout="{esc(layout.layout_type)}">'
        f'<div class="wrap"><div class="{"split" if text and media else "stack"}">{body}</div>{more}</div></section>'
    )
