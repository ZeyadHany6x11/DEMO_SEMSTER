"""Typed request/response schemas for the Study Agent API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


StudyFileStatus = Literal[
    "UPLOADING",
    "QUEUED",
    "PROCESSING",
    "READY",
    "PARTIALLY_PROCESSED",
    "FAILED",
]
StudyRole = Literal["user", "assistant"]
AgentId = Literal["tutor", "summarizer", "quiz", "exam", "course_search", "video"]


class Citation(BaseModel):
    file_id: str
    file_name: str
    page: int | None = None
    slide: int | None = None
    section: str | None = None
    snippet: str | None = None


class ToolActivity(BaseModel):
    id: str
    label: str
    status: Literal["queued", "running", "done", "error"] = "done"


class StudyStep(BaseModel):
    index: int
    title: str
    body: str


class Equation(BaseModel):
    latex: str
    numerator: str | None = None
    denominator: str | None = None
    caption: str | None = None


class StudyFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    type: str
    mime_type: str
    size_bytes: int
    page_count: int | None = None
    status: StudyFileStatus
    error: str | None = None
    collection_id: str | None = None
    created_at: str
    updated_at: str


class StudyFilePatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=240)
    collection_id: str | None = None


class StudyCollectionOut(BaseModel):
    id: str
    name: str
    file_count: int = 0
    file_ids: list[str] = Field(default_factory=list)
    created_at: str


class StudyCollectionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)


class StudyCollectionPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)


class StudyCollectionFilesIn(BaseModel):
    file_ids: list[str] = Field(default_factory=list, max_length=100)


class StudyArtifactOut(BaseModel):
    id: str
    owner_id: str | None = None
    conversation_id: str | None = None
    type: str
    title: str
    status: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class StudyMessageOut(BaseModel):
    id: str
    role: StudyRole
    content: str
    citations: list[Citation] = Field(default_factory=list)
    tool: ToolActivity | None = None
    steps: list[StudyStep] = Field(default_factory=list)
    equation: Equation | None = None
    takeaway: str | None = None
    artifact: StudyArtifactOut | None = None
    created_at: str


class StudyConversationOut(BaseModel):
    id: str
    title: str
    file_ids: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    messages: list[StudyMessageOut] = Field(default_factory=list)


class StudyMessageIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=4000)
    file_ids: list[str] = Field(default_factory=list, max_length=20)
    agent: AgentId | None = None


class StudyConversationIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, max_length=200)
    file_ids: list[str] = Field(default_factory=list, max_length=20)


class StudyConversationPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=200)
    file_ids: list[str] | None = Field(default=None, max_length=100)


class StudyProgressTopic(BaseModel):
    id: str
    label: str
    status: Literal["completed", "current", "upcoming"]


class StudyProgressOut(BaseModel):
    file_id: str | None = None
    file_name: str | None = None
    percent: int = 0
    completed: int = 0
    total: int = 0
    topics: list[StudyProgressTopic] = Field(default_factory=list)
    latest_artifact_at: str | None = None


class StudyJobOut(BaseModel):
    id: str
    artifact_id: str | None = None
    job_type: str
    status: str
    progress: int = 0
    error: str | None = None
    created_at: str
    updated_at: str


class StudyHealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    model: str
    base_url: str
    llm_configured: bool
    llm_available: bool
    embeddings_available: bool
    web_search_configured: bool
    web_search_provider: str = "keyless"
    video_render_available: bool = False
    video_render_error: str | None = None
    supported_extensions: list[str]


class StudyQuizGradeIn(BaseModel):
    answers: dict[str, int | str | None] = Field(default_factory=dict)


class StudyExamEvaluateIn(BaseModel):
    answers: dict[str, int | str | None] = Field(default_factory=dict)


class StudyAttemptOut(BaseModel):
    id: str
    artifact_id: str
    kind: str
    answers: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)
    score_percent: int | None = None
    awarded_marks: int | float | None = None
    total_marks: int | None = None
    status: str
    created_at: str


class StudyChatResponse(BaseModel):
    conversation_id: str
    user_message: StudyMessageOut
    message: StudyMessageOut


StudyMessageOut.model_rebuild()
