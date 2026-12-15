"""POST /tasks/triage: one messy note in, one clean task suggestion out."""

from fastapi import APIRouter, HTTPException

from app.llm import triage as triage_service
from app.llm.schema import TriageRequest, TriageResult
from app.models import Error

router = APIRouter()

RESPONSES = {
    400: {"model": Error, "description": "Missing, empty, too long or wrongly typed text. No model call is made.",
          "content": {"application/json": {"example": {"error": "Invalid request: 'text' string should have at most 500 characters"}}}},
    422: {"model": Error, "description": "The model's answer didn't match the schema, even after one repair. It was quarantined, not returned.",
          "content": {"application/json": {"example": {"error": "The model's answer did not match the schema after one repair: 'category': Input should be 'study', 'work', 'personal', 'errand' or 'other'"}}}},
}


@router.post("/tasks/triage", tags=["AI triage"], summary="Turn a messy note into a clean task suggestion",
             response_model=TriageResult, responses=RESPONSES)
def triage_note(body: TriageRequest):
    try:
        return triage_service.triage(body.text)
    except triage_service.TriageFailed as exc:
        raise HTTPException(status_code=422, detail=str(exc))
