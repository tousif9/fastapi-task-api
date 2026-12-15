"""Task API: a small to-do list API built with FastAPI.

Layers: routes (HTTP) -> service (rules) -> repository (storage).
Author: Tousif Akhand
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import storage
from app.llm.routes import router as triage_router
from app.routes import router
from app.service import InvalidInput, TaskNotFound, TaskService


@asynccontextmanager
async def lifespan(app: FastAPI):
    repository = storage.create_repository()  # the only place that knows which database is used
    repository.init()                         # create the table and seed it only when empty
    app.state.service = TaskService(repository)
    yield
    repository.close()


app = FastAPI(
    lifespan=lifespan,
    title="Task API",
    version="1.0",
    description=(
        "A small to-do list API with full CRUD (create, read, update and delete). "
        "Storage sits behind a repository interface, so the database can change without touching the routes."
    ),
)
app.include_router(router)
app.include_router(triage_router)


# ---------------------------------------------------------------------------
# Error handling: every error goes back as {"error": "..."}
# ---------------------------------------------------------------------------

@app.exception_handler(TaskNotFound)
def task_not_found(request: Request, exc: TaskNotFound):
    return JSONResponse(status_code=404, content={"error": str(exc)})


@app.exception_handler(InvalidInput)
def invalid_input(request: Request, exc: InvalidInput):
    return JSONResponse(status_code=400, content={"error": str(exc)})


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError):
    # A malformed body (e.g. missing "title") is the client's fault: 400 Bad Request
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"] if part != "body")
    message = f"Invalid request: '{field}' {first['msg'].lower()}" if field else "Invalid request body"
    return JSONResponse(status_code=400, content={"error": message})


# ---------------------------------------------------------------------------
# Keep the docs honest: this API answers bad input with 400, never FastAPI's default 422
# ---------------------------------------------------------------------------

def openapi_without_422():
    if app.openapi_schema is None:
        schema = FastAPI.openapi(app)
        for path in schema["paths"].values():
            for operation in path.values():
                default = operation.get("responses", {}).get("422", {})
                if "HTTPValidationError" in str(default):  # only FastAPI's automatic 422, not a real one
                    operation["responses"].pop("422")
        for name in ("HTTPValidationError", "ValidationError"):
            schema.get("components", {}).get("schemas", {}).pop(name, None)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = openapi_without_422
