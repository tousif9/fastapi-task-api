"""POST /tasks/triage: one messy note in, one clean task suggestion out."""

from fastapi import APIRouter

from app.llm import triage as triage_service
from app.llm.schema import TriageRequest, TriageResult
from app.models import Error

router = APIRouter()

BAD_INPUT = {400: {"model": Error, "description": "Missing, empty, too long or wrongly typed text. No model call is made.",
                   "content": {"application/json": {"example": {"error": "Invalid request: 'text' string should have at most 500 characters"}}}}}


@router.post("/tasks/triage", tags=["AI triage"], summary="Turn a messy note into a clean task suggestion",
             response_model=TriageResult, responses=BAD_INPUT)
def triage_note(body: TriageRequest):
    return triage_service.triage(body.text)
