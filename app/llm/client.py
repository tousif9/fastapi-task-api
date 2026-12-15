"""The one place that knows how to reach a model. Three environment variables pick the provider."""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
DEFAULT_PROMPT_VERSION = "triage-v1"


def prompt_version() -> str:
    """Which prompt file to use. LLM_PROMPT_VERSION=triage-v2 would try a new prompt without a code change."""
    return os.environ.get("LLM_PROMPT_VERSION", DEFAULT_PROMPT_VERSION)


def load_prompt() -> str:
    """Prompts are code: they live in a versioned file, never in a string inside a route."""
    return (PROMPTS_DIR / f"{prompt_version()}.md").read_text(encoding="utf-8")


TIMEOUT_SECONDS = 30.0  # the SDK default is 10 minutes, which is not a timeout for an HTTP endpoint


def make_client() -> OpenAI:
    # max_retries=0 turns off the SDK's own 2 silent retries. The retry policy lives in one place,
    # app/llm/retry.py, so one request can never quietly become six calls.
    return OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"],
                  timeout=TIMEOUT_SECONDS, max_retries=0)


def llm_enabled() -> bool:
    """The kill switch: LLM_ENABLED=false stops every model call without a deploy."""
    return os.environ.get("LLM_ENABLED", "true").strip().lower() not in {"false", "0", "no", "off"}


def model_name() -> str:
    return os.environ["LLM_MODEL"]
