"""Resolve each image independently.

STUDIO_PHOTOS=auto checks matching local photos, then tries Picsum.
offline never uses the network. online explicitly requests Picsum first.
Use a subject in a file or folder name, e.g. photos/coffee/espresso.jpg.
The original catalog.json and numbered WebPs are optional.
"""

from __future__ import annotations
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import time
import unicodedata

import httpx
from PIL import Image, ImageOps

from app.graphs.execution_graphs.photo_plan import niche

PHOTOS = Path(__file__).with_name("photos")
PHOTO_ID = re.compile(r"[0-9]{1,14}")
MAX_BYTES = 3_000_000
LOCAL_ID = re.compile(r"local-[0-9a-f]{24}")
IMAGE_ERRORS = (ValueError, OSError, SyntaxError, Image.DecompressionBombError)


def load_catalog():
    """A partial install or a malformed catalog must not stop FastAPI."""
    path = PHOTOS / "catalog.json"
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(raw, dict):
        return {}
    groups = {}
    for name, group in raw.items():
        if not isinstance(group, dict) or not name.strip():
            continue
        aliases, rows = group.get("aliases", []), group.get("photos", [])
        groups[name] = dict(
            aliases=(
                [x for x in aliases if isinstance(x, str) and x.strip()]
                if isinstance(aliases, list)
                else []
            ),
            photos=(
                [
                    dict(id=str(r["id"]), alt=r["alt"].strip())
                    for r in rows
                    if isinstance(r, dict)
                    and PHOTO_ID.fullmatch(str(r.get("id", "")))
                    and isinstance(r.get("alt"), str)
                    and r["alt"].strip()
                ]
                if isinstance(rows, list)
                else []
            ),
        )
    return groups


# Backward compatibility for tools that import CATALOG. Builds reload it.
CATALOG = load_catalog()


def words(value):
    return re.findall(r"[a-z]+", unicodedata.normalize("NFKD", value.lower()))


def topic_for(value, catalog=None):
    catalog = CATALOG if catalog is None else catalog
    text = " " + " ".join(words(value)) + " "
    return next(
        (
            key
            for key, group in catalog.items()
            if key != "general"
            and any(
                " " + " ".join(words(alias)) + " " in text
                for alias in [key, *group["aliases"]]
                if words(alias)
            )
        ),
        None,
    )


def verify_webp(data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Unexpected photo size")
    with Image.open(BytesIO(data), formats=["WEBP"]) as img:
        if (
            not (100 <= img.width <= 2000 and 100 <= img.height <= 2000)
            or img.is_animated
        ):
            raise ValueError("Unexpected image dimensions")
        img.load()


def file_name(photo):
    if not (PHOTO_ID.fullmatch(photo["id"]) or LOCAL_ID.fullmatch(photo["id"])):
        raise ValueError("Invalid photo ID")
    return "assets/images/" + photo["id"] + ".webp"


def check_file(root, photo):
    file = root / file_name(photo)
    if (
        not file.resolve().is_relative_to(root.resolve())
        or file.stat().st_size > MAX_BYTES
    ):
        raise ValueError("Invalid photo path")
    data = file.read_bytes()
    if sha256(data).hexdigest() != photo["sha256"]:
        raise ValueError("Photo changed")
    verify_webp(data)
    return data


class Picsum:
    """Only use numeric IDs from the Picsum catalogue. Never request model URLs."""

    def __init__(self, client):
        self.client = client
        self.matches = {}
        self.remaining = 10
        self.deadline = time.monotonic() + 20

    def fetch(self, path, mime, limit, params=None):
        left = self.deadline - time.monotonic()
        if self.remaining <= 0 or left <= 0:
            raise TimeoutError()
        self.remaining -= 1
        with self.client.stream(
            "GET",
            "https://picsum.org" + path,
            params=params,
            follow_redirects=False,
            timeout=min(8, left),
        ) as response:
            if response.status_code == 429:
                self.remaining = 0
            response.raise_for_status()
            if response.headers.get("content-type", "").split(";")[0].lower() != mime:
                raise ValueError("Unexpected image response")
            data = bytearray()
            for chunk in response.iter_bytes(32768):
                if time.monotonic() > self.deadline or len(data) + len(chunk) > limit:
                    raise ValueError("Photo limit exceeded")
                data.extend(chunk)
            return bytes(data)

    def find(self, tags, used):
        for tag in tags[:3]:
            if self.remaining <= 0 or time.monotonic() > self.deadline:
                return None
            try:
                if tag not in self.matches:
                    self.matches[tag] = []
                    rows = json.loads(
                        self.fetch(
                            "/v2/list",
                            "application/json",
                            300000,
                            {"tag": tag, "limit": 20},
                        )
                    )
                    if not isinstance(rows, list):
                        continue
                    for row in rows:
                        if not isinstance(row, dict) or row.get("license") != "CC0 1.0":
                            continue
                        pid = str(row.get("id", ""))
                        if not PHOTO_ID.fullmatch(pid):
                            continue
                        desc = str(row.get("description") or "").strip()[:140]
                        tokens = words(desc)
                        if tag not in tokens and tag not in (row.get("tags") or []):
                            continue
                        rank = (tag in tokens) * 2 + (tag in tokens[:3])
                        self.matches[tag].append((rank, pid, desc or tag))
                    self.matches[tag].sort(key=lambda row: -row[0])
                for _, pid, alt in self.matches[tag]:
                    if pid in used:
                        continue
                    try:
                        data = self.fetch(
                            f"/id/{pid}/960/800.webp", "image/webp", MAX_BYTES
                        )
                        verify_webp(data)
                    except (*IMAGE_ERRORS, httpx.HTTPError):
                        continue
                    return dict(id=pid, alt=alt, origin="picsum.org", topic=tag), data
            except (
                ValueError,
                TypeError,
                httpx.HTTPError,
                OSError,
                Image.DecompressionBombError,
            ):
                continue
        return None


def search_tags(asset, category):
    # Send one subject keyword per lookup. Skip URLs, email addresses and numbers.
    skip = set(
        "of and in for a the with or at from on to by an business shop services service products product close up photo image modern professional premium luxury store company brand detail online best quality handcrafted handmade traditional custom stylish lifestyle photography high beautiful website local our your unknown subject placeholder unspecified generic general none hero banner background homepage header cover".split()
    )
    tags = []
    for phrase in [*asset.search_keywords, category]:
        if re.search(r"[@/:0-9]", phrase):
            continue
        for word in words(phrase):
            if 3 <= len(word) <= 28 and word not in skip and word not in tags:
                tags.append(word)
    # Include a niche word even if the agent supplied a long list of tags.
    business = next((word for word in words(category) if word in tags), None)
    if business and business not in tags[:3]:
        tags.remove(business)
        tags.insert(2, business)
    return tags


def named_files():
    """Index descriptive names in photos/ and one subdirectory, never elsewhere."""

    def entries(folder):
        try:
            return sorted(
                path
                for path in folder.iterdir()
                if not path.name.startswith(".") and not path.is_symlink()
            )
        except OSError:
            return []

    for entry in entries(PHOTOS):
        for path in entries(entry) if entry.is_dir() else [entry]:
            if (
                path.suffix.lower() not in {".webp", ".jpg", ".jpeg", ".png"}
                or not path.is_file()
            ):
                continue
            name = path.relative_to(PHOTOS).with_suffix("").as_posix()
            tokens = words(name)
            if tokens:
                yield path, tokens


def read_local(path):
    """Normalize user-supplied photos to the WebP format used by the exporter."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 20_000_000:
        raise ValueError("Invalid photo file")
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as raw:
        if raw.width * raw.height > 25_000_000 or getattr(raw, "is_animated", False):
            raise ValueError("Invalid photo dimensions")
        img = ImageOps.exif_transpose(raw)
        img.thumbnail((1600, 1600))
        img.info.clear()
        out = BytesIO()
        img.save(out, format="WEBP", quality=85)
        data = out.getvalue()
    verify_webp(data)
    return data


def local_match(catalog, named, tags, topic, used):
    # Prefer the user's files to stock images. Require a subject match.
    wanted = set(tags)
    ranked = []
    for path, tokens in named:
        overlap = wanted.intersection(tokens)
        same_topic = topic and topic_for(" ".join(tokens), catalog) == topic
        if overlap or same_topic:
            ranked.append((len(overlap), path, tokens))
    for _, path, tokens in sorted(ranked, key=lambda x: -x[0]):
        try:
            data = read_local(path)
        except IMAGE_ERRORS:
            continue
        pid = "local-" + sha256(data).hexdigest()[:24]
        if pid not in used:
            label = " ".join(tokens)[:140]
            return (
                dict(
                    id=pid,
                    alt=label,
                    origin="local",
                    topic=topic or next(t for t in tokens if t in wanted),
                ),
                data,
            )
    for row in catalog.get(topic, {}).get("photos", []):
        if row["id"] in used:
            continue
        path = PHOTOS / (row["id"] + ".webp")
        try:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_size > MAX_BYTES
            ):
                continue
            data = path.read_bytes()
            verify_webp(data)
        except IMAGE_ERRORS:
            continue
        return dict(row, origin="bundled", topic=topic), data
    return None


def source_photos(state, images, previous=None, mode=None, *, replace=()):
    """Return public photo metadata and private bytes. Style edits pin the original choices."""
    info = state.get("business_information", "")
    if not info or not images.assets:
        return {}, {}
    photos, files, used, pinned, old = {}, {}, set(), set(), {}
    if previous is not None:
        saved = previous / "data/photos.json"
        if saved.is_file():
            old = json.loads(saved.read_text(encoding="utf-8"))
            manifest = json.loads(
                (previous / "data/website.json").read_text(encoding="utf-8")
            )
            pinned = set(manifest["assets"]) - set(replace)
            used.update(p["id"] for p in old.values())
            for a in images.assets:
                if a.asset_id in pinned and a.asset_id in old:
                    photo = photos[a.asset_id] = old[a.asset_id]
                    files[file_name(photo)] = check_file(previous, photo)
            if all(a.asset_id in pinned for a in images.assets):
                return photos, files
    category = niche(info)
    catalog = load_catalog()
    named = list(named_files())
    base = topic_for(category, catalog) or topic_for(info, catalog)
    mode = (mode or os.getenv("STUDIO_PHOTOS", "auto")).strip().lower()
    with ExitStack() as stack:
        provider = None

        def remote(tags):
            nonlocal provider
            if not tags or mode not in {"auto", "online"}:
                return None
            try:
                if provider is None:
                    provider = Picsum(stack.enter_context(httpx.Client()))
                return provider.find(tags, used)
            except (httpx.HTTPError, OSError, ValueError, ImportError):
                return None

        for a in images.assets:
            if a.source != "placeholder" or a.asset_id in pinned:
                continue
            exact = a.asset_id in state.get("photo_subjects", ())
            topic = topic_for(" ".join(a.search_keywords), catalog) or (
                None if exact else base
            )
            tags = search_tags(a, "" if exact else category)
            if not tags and topic:
                tags = words(topic)
            selected = remote(tags) if mode == "online" else None
            if not selected:
                selected = local_match(catalog, named, tags, topic, used)
            if not selected and mode == "auto":
                selected = remote(tags)
            if not selected and a.asset_id in replace:
                avoid = {old[a.asset_id]["id"]} if a.asset_id in old else set()
                selected = local_match(catalog, named, tags, topic, avoid)
            if not selected and used and a.asset_id not in replace:
                # An already used subject match beats an unrelated photo.
                selected = local_match(catalog, named, tags, topic, set())
            if not selected and a.asset_id not in replace:
                selected = local_match(catalog, [], [], "general", used)
            if not selected:
                # resolve_assets supplies a valid inline placeholder; QA flags it.
                continue
            photo, data = selected
            used.add(photo["id"])
            photo["sha256"] = sha256(data).hexdigest()
            photos[a.asset_id] = photo
            files[file_name(photo)] = data
    return photos, files


def resolve_assets(images, photos):
    result = {}
    for a in images.assets:
        photo = photos.get(a.asset_id)
        result[a.asset_id] = (
            (file_name(photo), photo["alt"])
            if photo
            else (a.preview_src, a.rendered_alt)
        )
    return result
