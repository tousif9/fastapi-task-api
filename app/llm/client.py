"""The one place that knows how to reach a model. Three environment variables pick the provider."""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

PROMPT_VERSION = "triage-v1"
PROMPT_FILE = Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.md"


def load_prompt() -> str:
    """Prompts are code: they live in a versioned file, never in a string inside a route."""
    return PROMPT_FILE.read_text(encoding="utf-8")


def make_client() -> OpenAI:
    return OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"])


def model_name() -> str:
    return os.environ["LLM_MODEL"]
