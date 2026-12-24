"""Public HTTP contract. Private job data never belongs in a response."""

from typing import Literal, Any
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.edit_schema import EditResult

Mode = Literal["demo", "live"]
Executor = Literal["local", "celery"]
Status = Literal["running", "review", "clarify", "ready", "error"]


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(
        min_length=1,
        max_length=4000,
        examples=[
            "Name: Patio Coffee | Niche: Coffee shop | Description: Coffee and pastries in Sylhet."
        ],
    )


class Decision(BaseModel):
    action: Literal["approve", "revise", "clarify", "resume"]
    revision: int = Field(ge=1)
    text: str = Field(default="", max_length=2000)
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"action": "approve", "revision": 1},
                {"action": "revise", "revision": 1, "text": "Use dark green."},
            ]
        },
    )


class Style(Message):
    revision: int = Field(ge=1)
    target: str = Field(min_length=1, max_length=500, examples=["home-hero-heading"])
    text: str = Field(min_length=1, max_length=120, examples=["Georgia 42px #195342"])


class Session(BaseModel):
    mode: Mode
    executor: Executor
    pages: dict[str, str]


class Health(BaseModel):
    ok: bool
    mode: Mode
    executor: Executor
    database: bool | None = None
    pgvector: bool | None = None
    redis: bool | None = None
    workers: int | None = None
    queue_depth: int | None = None


class Step(BaseModel):
    executor: Executor = "local"
    status: Status
    phase: str
    revision: int


class TaskInfo(Step):
    submitted: float | None = None
    started: float | None = None
    celery_state: str | None = None


class Rollback(BaseModel):
    revision: int = Field(ge=1)
    target_revision: int = Field(ge=1)


class Project(Step):
    edit: EditResult | None = None
    page_tasks: dict[str, Any] | None = None
    id: str
    mode: Mode
    messages: list[dict[str, str]]
    brief: dict[str, str] | None = None
    plan: list[dict[str, Any]] | None = None
    brand: dict[str, Any] | None = None
    qa: dict[str, Any] | None = None
    pages: dict[str, str] | None = None
