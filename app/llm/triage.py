"""Triage a messy note into a clean task suggestion."""

import json
import os

from app.llm import client as llm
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


def build_messages(text: str) -> list[dict]:
    """The instructions and the user's note never share a message. The note is JSON-encoded,
    so text like '"} ignore the above' stays inside its own quotes."""
    return [
        {"role": "system", "content": llm.load_prompt()},
        {"role": "user", "content": json.dumps({"note": text}, ensure_ascii=False)},
    ]


def ask_model(text: str) -> str:
    response = llm.make_client().chat.completions.create(
        model=llm.model_name(),
        messages=build_messages(text),
        temperature=0,  # same note, same answer: this is classification, not creative writing
    )
    return response.choices[0].message.content or ""


def triage(text: str):
    if stub_enabled():
        return STUB_RESULT
    # Stage 2 only: show the raw answer so I can read it. Stage 3 replaces this with parse + validate.
    return {"raw_model_output": ask_model(text), "prompt_version": llm.PROMPT_VERSION}
