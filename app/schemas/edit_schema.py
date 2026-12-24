"""Public edit requests and results. Only the server constructs resolved operations."""

from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EditRequest(Strict):
    message: str = Field(min_length=1, max_length=2000)
    revision: int = Field(ge=1)
    request_id: UUID
    active_page_id: str | None = Field(default=None, min_length=1, max_length=500)
    selected_element_id: str | None = Field(default=None, min_length=1, max_length=500)


class Change(Strict):
    kind: Literal[
        "copy",
        "rewrite",
        "style",
        "theme",
        "layout",
        "image",
        "alt",
        "seo",
        "add_section",
        "remove_section",
        "move_section",
        "add_page",
        "undo",
    ]
    page: str = ""
    section: str = ""
    target: str = ""
    value: str = Field(default="", max_length=2000)
    content: str = Field(default="", max_length=2000)
    anchor: str = ""
    position: Literal["before", "after", "first", "last"] = "last"
    fields: list[Literal["meta_title", "meta_description"]] = []


class EditPlan(Strict):
    intent: Literal["question", "clarification", "change", "unchanged"]
    scope: Literal["site", "page", "section", "element", "multiple"] = "element"
    base_revision: int
    targets: list[str] = []
    specialists: list[str] = []
    evidence: list[str] = []
    operations: list[Change] = Field(default_factory=list, max_length=6)
    clarification: str = ""


class EditResult(Strict):
    request_id: UUID
    outcome: Literal[
        "answer", "clarification", "pending", "applied", "unchanged", "failed"
    ]
    message: str
    revision: int
    page_id: str | None = None
    preview_route: str | None = None
    targets: list[str] = []
    evidence: list[str] = []
    retrieval: Literal["direct", "local", "lexical", "hybrid"] = "direct"
    scores: dict[str, float] = {}
    agents: list[str] = []
    changed_files: list[str] = []
    qa_passed: bool | None = None
    latency_ms: int = 0
    usage: dict[str, int] = {}


class Clarify(ValueError):
    """Ask for missing information. Only use server-authored messages."""


class Rejected(ValueError):
    """Candidate refused. Only use server-authored messages."""
