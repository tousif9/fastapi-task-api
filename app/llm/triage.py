"""Triage a messy note into a clean task suggestion."""

import os

from app.llm.schema import Category, Priority, TriageResult

# A fixed, schema-valid answer for building and testing without spending a single model call.
STUB_RESULT = TriageResult(
    title="Finish OOP lab",
    category=Category.study,
    priority=Priority.high,
    confidence=0.9,
    reason="Stub mode: a fixed answer, no model was called.",
)


def stub_enabled() -> bool:
    return os.environ.get("LLM_STUB") == "1"


def triage(text: str) -> TriageResult:
    if stub_enabled():
        return STUB_RESULT
    raise NotImplementedError("the model call arrives in Stage 2")
