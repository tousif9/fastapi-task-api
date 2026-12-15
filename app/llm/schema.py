"""The contract for POST /tasks/triage, written down before any model is called (see JOB-CARD.md)."""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TriageRequest(BaseModel):
    """What a caller sends. Checked before a single model call is spent."""

    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=500, examples=["finish OOP lab before friday!! super urgent"])

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class Category(str, Enum):
    study = "study"
    work = "work"
    personal = "personal"
    errand = "errand"
    other = "other"


class Priority(str, Enum):
    low = "low"
    normal = "normal"
    high = "high"


class TriageResult(BaseModel):
    """What the endpoint promises to return, every time. A model answer must pass this to be used."""

    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=60)
    category: Category
    priority: Priority
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str = Field(min_length=1, max_length=120)
