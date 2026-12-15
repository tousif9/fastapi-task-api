"""When to try a model call again, and when to stop.

Retry: timeouts, lost connections, 429 (rate limited) and 5xx (provider trouble).
Never retry: 400, 401, 403 or any other 4xx. A bad key is still a bad key four seconds later,
and on a free tier every pointless retry burns quota.
"""

import json
import logging
import random
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import openai

MAX_RETRIES = 3              # so at most 4 attempts: 1 s, 2 s, 4 s waits (+ jitter) in between
MAX_WAIT_SECONDS = 30.0      # never sleep longer than this, even if Retry-After asks for more

class _Stdout(logging.Handler):
    """One JSON line per event to stdout; the environment decides where it goes (Twelve-Factor logs)."""

    def emit(self, record):
        sys.stdout.write(self.format(record) + "\n")
        sys.stdout.flush()


log = logging.getLogger("app.llm")
if not log.handlers:
    log.addHandler(_Stdout())
    log.setLevel(logging.INFO)
    log.propagate = False

sleep = time.sleep  # replaced in tests so they run instantly


class ModelTimeout(Exception):
    """Every attempt timed out (504)."""


class ModelUnavailable(Exception):
    """Still rate limited or failing after every retry (503)."""


class ProviderRejected(Exception):
    """The provider said no in a way retrying can't fix, like a bad key (502)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def log_event(**fields) -> None:
    log.info(json.dumps({"event": "llm_call", **fields}, ensure_ascii=False))


def retry_after_seconds(exc: Exception) -> float | None:
    """Retry-After comes as seconds ("2") or as an HTTP date. Handle both."""
    response = getattr(exc, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            return None


def backoff(retry: int) -> float:
    return 2 ** retry + random.uniform(0, 0.5)  # 1, 2, 4 seconds, plus jitter so clients don't retry in step


def call_with_retries(do_call, context: dict):
    """Run do_call() under the retry policy. Logs one line per attempt, success or failure."""
    for retry in range(MAX_RETRIES + 1):
        started = time.monotonic()
        try:
            response = do_call()
        except openai.APITimeoutError:  # must come before APIConnectionError, its parent class
            outcome, retryable, wait, error = "timeout", True, None, ModelTimeout
        except (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError) as exc:
            status = getattr(exc, "status_code", None)
            outcome, retryable, wait, error = (f"http_{status}" if status else "connection_error"), True, retry_after_seconds(exc), ModelUnavailable
        except openai.APIStatusError as exc:  # 400, 401, 403, 404 ... : never retried
            log_event(**context, retry=retry, outcome=f"http_{exc.status_code}",
                      duration_ms=round((time.monotonic() - started) * 1000))
            raise ProviderRejected(exc.status_code, str(exc)) from exc
        else:
            usage = getattr(response, "usage", None)
            # openrouter/free routes to a real model: log the one that actually answered
            log_event(**{**context, "model": getattr(response, "model", None) or context.get("model")},
                      retry=retry, outcome="ok",
                      input_tokens=getattr(usage, "prompt_tokens", None),
                      output_tokens=getattr(usage, "completion_tokens", None),
                      duration_ms=round((time.monotonic() - started) * 1000))
            return response

        log_event(**context, retry=retry, outcome=outcome, duration_ms=round((time.monotonic() - started) * 1000))
        if retry == MAX_RETRIES or not retryable:
            raise error(f"{outcome} after {retry + 1} attempts")
        sleep(min(wait if wait is not None else backoff(retry), MAX_WAIT_SECONDS))
