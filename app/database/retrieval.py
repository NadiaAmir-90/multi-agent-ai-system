"""Revision membership is relational. Embeddings are an optional project-local cache."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import logging
import math
import os
from pathlib import Path
import re

import httpx
from app.database import projects

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    page: str
    text: str

    @property
    def digest(self):
        return sha256(self.text.encode()).hexdigest()


def sources(doc, styles, photos):
    rows = {}

    def add(key, kind, text, page=""):
        if not isinstance(text, str):
            text = json.dumps(text, ensure_ascii=False, sort_keys=True)
        text = re.sub(r"<[^>]*>", " ", text)
        text = re.sub(
            r"(?i)(?:sk-[\w-]{10,}|(?:password|secret|api[_ -]?key|bearer)\s*[:= ]\s*\S+)",
            "[redacted]",
            text,
        )
        text = " ".join(text.split())[:3500]
        if text:
            rows[key] = Source(key, kind, page, text)

    brand = doc["brand_guidelines"]
    add(
        "business",
        "business",
        " · ".join(
            str(brand.get(k) or "")
            for k in ("brand_name", "brand_positioning", "unique_value_proposition")
        ),
    )
    add(
        "brand",
        "brand",
        {
            k: brand.get(k)
            for k in (
                "brand_name",
                "tagline",
                "brand_voice",
                "tone",
                "target_audience",
                "color_palette",
                "typography",
            )
        },
    )
    results = doc["generation_results"]
    design = results["design"]
    add("design", "design", design["design_system"])
    for key, override in (styles or {}).items():
        add("style:" + key, "style", override)
    wire = doc["wireframe"]
    labels = {p["page_id"]: p["page_name"] for p in wire["sitemap"]}
    add(
        "navigation",
        "navigation",
        {"pages": labels, "navigation": wire.get("navigation", [])},
    )
    for p in results["content"]["pages"]:
        pid = p["page_id"]
        add(
            "page:" + pid,
            "page",
            f'{labels[pid]} · {p["meta_title"]} · {p["meta_description"]}',
            pid,
        )
        for s in p["sections"]:
            fields = [s.get("heading"), s.get("subheading"), *s.get("paragraphs", [])]
            fields += [
                i["title"] + " — " + i["description"] for i in s.get("items", [])
            ]
            fields += [cta["label"] for cta in s.get("ctas", [])]
            add(
                "copy:" + s["section_id"],
                "copy",
                " · ".join(t for t in fields if t),
                pid,
            )
    for p in design["pages"]:
        for s in p["sections"]:
            add(
                "layout:" + s["section_id"],
                "layout",
                f'{s["layout_type"]} · {s["desktop_columns"]} desktop columns · {s["mobile_columns"]} mobile columns',
                p["page_id"],
            )
    for a in results["image"]["assets"]:
        key = a["asset_id"]
        add(
            "image:" + key,
            "image",
            a["description"] + " · " + photos.get(key, {}).get("alt", a["alt_text"]),
            a["page_id"],
        )
    return rows


def scope(job):
    return sha256(job["_owner"].encode()).hexdigest(), job["id"], job["revision"]


def index(conn, job, rows):
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO studio_edit_sources
           (owner_hash,project_id,revision,source_id,kind,page_id,digest,body)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            [
                (*scope(job), r.id, r.kind, r.page, r.digest, r.text)
                for r in rows.values()
            ],
        )


def index_commit(conn, job):
    # Missing indexes can always be rebuilt from the committed project.
    try:
        with conn.transaction():
            index(
                conn,
                job,
                sources(
                    job["_document"],
                    job.get("_styles"),
                    job["_outputs"]["render"]["photos"],
                ),
            )
    except Exception as exc:
        log.exception("Search indexing failed")


# def embed(texts):
#     url = os.environ.get("STUDIO_EMBEDDING_URL", "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent")
#     model = os.getenv("STUDIO_EMBEDDING_MODEL", "gemini-embedding-001")
#     response = httpx.post(
#         url,
#         headers={"Authorization": "Bearer " + os.environ["STUDIO_EMBEDDING_API_KEY"]},
#         json={"model": model, "input": texts, "dimensions": 1536},
#         timeout=10,
#     )
#     response.raise_for_status()
#     data = sorted(response.json()["data"], key=lambda item: item["index"])
#     if [r["index"] for r in data] != list(range(len(texts))):
#         raise ValueError("Incomplete embedding batch")
#     vectors = [r["embedding"] for r in data]
#     if any(
#         len(v) != 1536 or not all(math.isfinite(x) for x in v) or not any(v)
#         for v in vectors
#     ):
#         raise ValueError("Expected nonzero 1536-dimensional embeddings")
#     return vectors
def embed(texts, task_type="RETRIEVAL_DOCUMENT"):
    """Generate embeddings using Google's Gemini embedding API."""
    if not texts:
        return []

    url = os.getenv(
        "STUDIO_EMBEDDING_URL",
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-embedding-001:batchEmbedContents",
    )

    model = os.getenv(
        "STUDIO_EMBEDDING_MODEL",
        "gemini-embedding-001",
    )

    dimensions = int(
        os.getenv("STUDIO_EMBEDDING_DIMENSIONS", "1536")
    )

    api_key = os.environ["STUDIO_EMBEDDING_API_KEY"]

    if dimensions != 1536:
        raise ValueError(
            "The current PostgreSQL vector column requires 1536 dimensions."
        )

    vectors = []

    for start in range(0, len(texts), 32):
        batch = texts[start:start + 32]

        payload = {
            "requests": [
                {
                    "model": f"models/{model}",
                    "content": {
                        "parts": [{"text": text}]
                    },
                    "taskType": task_type,
                    "outputDimensionality": dimensions,
                }
                for text in batch
            ]
        }

        response = httpx.post(
            url,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=60,
        )

        response.raise_for_status()

        data = response.json()
        embeddings = data.get("embeddings", [])

        if len(embeddings) != len(batch):
            raise ValueError("Incomplete Gemini embedding batch")

        for item in embeddings:
            vector = item.get("values", [])

            if (
                len(vector) != dimensions
                or not all(math.isfinite(x) for x in vector)
                or not any(vector)
            ):
                raise ValueError(
                    f"Expected nonzero {dimensions}-dimensional embeddings"
                )

            vectors.append(vector)

    return vectors


def semantic(job, rows, query, page):
    if not os.getenv("STUDIO_EMBEDDING_API_KEY"):
        return []
    owner, pid, rev = scope(job)
    dimensions = int(os.getenv("STUDIO_EMBEDDING_DIMENSIONS", "1536"))
    model = os.getenv("STUDIO_EMBEDDING_MODEL", "gemini-embedding-001")
    model += (f":{dimensions}:" + sha256(os.getenv("STUDIO_EMBEDDING_URL", "").encode()).hexdigest()[:12])
    with projects.connection() as conn:
        if not conn.execute(
            "SELECT to_regclass('studio_edit_vectors') IS NOT NULL"
        ).fetchone()[0]:
            return []
        known = {
            r[0]
            for r in conn.execute(
                """SELECT digest FROM studio_edit_vectors
            WHERE owner_hash=%s AND project_id=%s AND model=%s""",
                (owner, pid, model),
            )
        }
    missing = {r.digest: r.text for r in rows.values() if r.digest not in known}
    keys = list(missing)
    for i in range(0, len(keys), 32):
        batch = keys[i : i + 32]
        vectors = embed([missing[d] for d in batch],task_type="RETRIEVAL_DOCUMENT",)
        with projects.connection() as conn, conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO studio_edit_vectors VALUES (%s,%s,%s,%s,%s::vector)
                         ON CONFLICT DO NOTHING""",
                [
                    (owner, pid, d, model, json.dumps(v))
                    for d, v in zip(batch, vectors, strict=True)
                ],
            )
    if not query:
        return []
    vector = embed([query],task_type="RETRIEVAL_QUERY",)[0]
    with projects.connection() as conn:
        return conn.execute(
            """SELECT s.source_id,s.digest FROM studio_edit_sources s
            JOIN studio_edit_vectors v USING (owner_hash,project_id,digest)
            WHERE s.owner_hash=%s AND s.project_id=%s AND s.revision=%s AND v.model=%s
            AND (%s='' OR s.page_id=%s)
            ORDER BY v.embedding <=> %s::vector,s.source_id LIMIT 12""",
            (owner, pid, rev, model, page, page, json.dumps(vector)),
        ).fetchall()


def tokens(text):
    skip = set(
        "what where how is are the this which tell me a an of on to in do we about it page only please our and current mentioned website site".split()
    )
    return [t for t in re.findall(r"[^\W_]+", text.lower()) if t not in skip][:60]


def search(job, rows, query, page="", preferred=()):
    """Exact IDs first, then reciprocal rank fusion. Never return stored stale text."""
    wanted = set(tokens(query))
    allowed = {k: r for k, r in rows.items() if not page or r.page == page}
    local = Counter(
        {
            k: len(wanted.intersection(tokens(r.text.replace("_", " "))))
            for k, r in allowed.items()
        }
    )
    lists = [[k for k, n in local.most_common() if n]]
    mode = "local"
    if job["mode"] == "live":
        try:
            with projects.connection() as conn:
                count = conn.execute(
                    """SELECT count(*) FROM studio_edit_sources
                    WHERE owner_hash=%s AND project_id=%s AND revision=%s""",
                    scope(job),
                ).fetchone()[0]
                if count != len(rows):
                    index(conn, job, rows)
                hits = conn.execute(
                    """SELECT source_id,digest FROM studio_edit_sources,
                     to_tsquery('simple',%s) query WHERE owner_hash=%s AND project_id=%s
                     AND revision=%s AND (%s='' OR page_id=%s) AND terms @@ query
                     ORDER BY ts_rank(terms,query) DESC, source_id LIMIT 12""",
                    (" | ".join(sorted(wanted)) or "website", *scope(job), page, page),
                ).fetchall()
            mode = "lexical"

            def fresh(hits):
                return [k for k, d in hits if k in allowed and allowed[k].digest == d]

            lists.insert(0, fresh(hits))
            semantic_hits = semantic(job, rows, query, page)
            if semantic_hits:
                mode = "hybrid"
                lists.append(fresh(semantic_hits))
        except Exception as exc:
            log.warning("Search fallback (%s)", type(exc).__name__)
    scores = Counter()
    for ranking in lists:
        for rank, k in enumerate(ranking, 1):
            scores[k] += 1 / (60 + rank)
    for i, k in enumerate(preferred):
        if k in allowed:
            scores[k] += 1 / (1 + i)
    return mode, {k: round(score, 6) for k, score in scores.most_common(5)}
