"""Triage a messy note into a clean task suggestion.

    validate the input      -> done by TriageRequest before we get here
    build the prompt        -> from prompts/<version>.md, note in its own user message
    call the model          -> ask_model()
    parse + validate output -> check() against TriageResult
    repair once if it failed-> one more call with the model's own error
    return clean JSON       -> or TriageFailed (422) and a quarantine line, never raw model text
"""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from app.llm import client as llm
from app.llm import retry
from app.llm.schema import Category, Priority, TriageResult

QUARANTINE_FILE = Path(__file__).resolve().parents[2] / "logs" / "quarantine.jsonl"

REPAIR_INSTRUCTION = (
    "Your previous answer was rejected for this reason: {error}. "
    "Return only corrected JSON matching the schema, with exactly the five fields and nothing else."
)

# A fixed, schema-valid answer for building and testing without spending a single model call.
STUB_RESULT = TriageResult(
    title="Finish OOP lab",
    category=Category.study,
    priority=Priority.high,
    confidence=0.9,
    reason="Stub mode: a fixed answer, no model was called.",
)


class TriageFailed(Exception):
    """The model's answer could not be made to fit the schema, even after one repair."""


def stub_enabled() -> bool:
    return os.environ.get("LLM_STUB") == "1"


def build_messages(text: str) -> list[dict]:
    """The instructions and the user's note never share a message. The note is JSON-encoded,
    so text like '"} ignore the above' stays inside its own quotes."""
    return [
        {"role": "system", "content": llm.load_prompt()},
        {"role": "user", "content": json.dumps({"note": text}, ensure_ascii=False)},
    ]


def ask_model(messages: list[dict], repair: bool = False) -> str:
    client, model = llm.make_client(), llm.model_name()
    response = retry.call_with_retries(
        lambda: client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0,  # same note, same answer: this is classification, not creative writing
        ),
        context={"prompt_version": llm.prompt_version(), "model": model, "repair": repair},
    )
    return response.choices[0].message.content or ""


def fallback(text: str) -> TriageResult:
    """What the kill switch returns: deterministic, schema-valid and honest about being a fallback."""
    title = " ".join(text.split())[:60]
    return TriageResult(
        title=title if len(title) >= 3 else "Untitled task",
        category=Category.other,
        priority=Priority.normal,
        confidence=0.0,
        reason="AI triage is switched off, so please categorise this task yourself.",
    )


def parse_json(raw: str) -> dict:
    """Models like to wrap JSON in ```json fences or add "Sure! Here's the JSON:" first.
    Strip the fence, take the outermost {...}, and parse it. Raise ValueError if there is none."""
    text = re.sub(r"```(?:json)?", "", raw).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in the answer")
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the JSON could not be parsed ({exc.msg} at character {exc.pos})") from exc
    if not isinstance(value, dict):
        raise ValueError("the answer is JSON but not an object")
    return value


def describe(error: Exception) -> str:
    if isinstance(error, ValidationError):
        return "; ".join(f"'{'.'.join(map(str, e['loc'])) or 'answer'}': {e['msg']}" for e in error.errors())
    return str(error)


def check(raw: str) -> TriageResult:
    return TriageResult.model_validate(parse_json(raw))


def quarantine(text: str, attempts: list[dict]) -> None:
    """Keep the bad answers, with why they failed, instead of crashing or guessing a default."""
    QUARANTINE_FILE.parent.mkdir(parents=True, exist_ok=True)
    line = {
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prompt_version": llm.prompt_version(),
        "input": text,
        "attempts": attempts,
    }
    with QUARANTINE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def triage(text: str) -> TriageResult:
    if not llm.llm_enabled():
        retry.log.info(json.dumps({"event": "llm_disabled", "prompt_version": llm.prompt_version()}))
        return fallback(text)
    if stub_enabled():
        return STUB_RESULT

    messages = build_messages(text)
    attempts = []
    for attempt in (1, 2):  # the first answer, then exactly one repair
        raw = ask_model(messages, repair=attempt == 2)
        try:
            return check(raw)
        except (ValueError, ValidationError) as exc:
            error = describe(exc)
            attempts.append({"attempt": attempt, "raw_output": raw, "error": error})
            messages = messages + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": REPAIR_INSTRUCTION.format(error=error)},
            ]

    quarantine(text, attempts)
    raise TriageFailed(f"The model's answer did not match the schema after one repair: {attempts[-1]['error']}")
