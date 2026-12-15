"""POST /tasks/triage: one messy note in, one clean task suggestion out."""

from fastapi import APIRouter, HTTPException

from app.llm import retry
from app.llm import triage as triage_service
from app.llm.schema import TriageRequest, TriageResult
from app.models import Error

router = APIRouter()

RESPONSES = {
    400: {"model": Error, "description": "Missing, empty, too long or wrongly typed text. No model call is made.",
          "content": {"application/json": {"example": {"error": "Invalid request: 'text' string should have at most 500 characters"}}}},
    422: {"model": Error, "description": "The model's answer didn't match the schema, even after one repair. It was quarantined, not returned.",
          "content": {"application/json": {"example": {"error": "The model's answer did not match the schema after one repair: 'category': Input should be 'study', 'work', 'personal', 'errand' or 'other'"}}}},
    502: {"model": Error, "description": "The model provider refused the request (e.g. a bad API key). Not retried.",
          "content": {"application/json": {"example": {"error": "The model provider rejected the request (HTTP 401). Check LLM_API_KEY."}}}},
    503: {"model": Error, "description": "The provider kept rate limiting or failing, even after retries with backoff.",
          "content": {"application/json": {"example": {"error": "The model is unavailable right now (http_429 after 4 attempts). Try again later."}}}},
    504: {"model": Error, "description": "Every attempt took longer than the 30-second timeout.",
          "content": {"application/json": {"example": {"error": "The model took longer than 30 seconds on every attempt (timeout after 4 attempts)."}}}},
}


@router.post("/tasks/triage", tags=["AI triage"], summary="Turn a messy note into a clean task suggestion",
             response_model=TriageResult, responses=RESPONSES)
def triage_note(body: TriageRequest):
    try:
        return triage_service.triage(body.text)
    except triage_service.TriageFailed as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except retry.ModelTimeout as exc:
        raise HTTPException(status_code=504, detail=f"The model took longer than 30 seconds on every attempt ({exc}).")
    except retry.ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"The model is unavailable right now ({exc}). Try again later.")
    except retry.ProviderRejected as exc:
        hint = " Check LLM_API_KEY." if exc.status in (401, 403) else " Check LLM_MODEL and LLM_BASE_URL." if exc.status == 404 else ""
        raise HTTPException(status_code=502, detail=f"The model provider rejected the request (HTTP {exc.status}).{hint}")
