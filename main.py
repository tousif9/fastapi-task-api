"""Task API: a small in-memory to-do list API built with FastAPI.

Author: Tousif Akhand
"""

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(
    title="Task API",
    version="1.0",
    description=(
        "A small to-do list API with full CRUD (create, read, update and delete). "
        "Data lives in memory only, so it resets every time the server restarts."
    ),
)


# ---------------------------------------------------------------------------
# Data models: what a task looks like and what clients may send
# ---------------------------------------------------------------------------

class Task(BaseModel):
    id: int = Field(examples=[1])
    title: str = Field(examples=["Buy milk"])
    done: bool = Field(examples=[False])


class TaskCreate(BaseModel):
    title: str = Field(description="What needs to be done. Must not be empty.", examples=["Buy milk"])


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, description="New title. Must not be empty if given.", examples=["Buy oat milk"])
    done: bool | None = Field(default=None, description="Mark the task as finished or not.", examples=[True])


class Error(BaseModel):
    error: str = Field(examples=["Task 99 not found"])


NOT_FOUND = {404: {"model": Error, "description": "No task has this id",
                   "content": {"application/json": {"example": {"error": "Task 99 not found"}}}}}
BAD_REQUEST = {400: {"model": Error, "description": "Missing, empty or invalid input",
                     "content": {"application/json": {"example": {"error": "'title' must not be empty"}}}}}


# ---------------------------------------------------------------------------
# In-memory "database": a plain Python list. It resets every time the server restarts.
# ---------------------------------------------------------------------------

tasks = [
    {"id": 1, "title": "Buy milk", "done": False},
    {"id": 2, "title": "Finish BE-01 assignment", "done": False},
    {"id": 3, "title": "Read about HTTP status codes", "done": True},
]
next_id = 4  # the id the next new task will get


# ---------------------------------------------------------------------------
# Error handling: every error goes back as {"error": "..."}
# ---------------------------------------------------------------------------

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


def clean_title(title: str) -> str:
    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="'title' must not be empty")
    return title


def find_task(task_id: int) -> dict:
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise HTTPException(status_code=404, detail=f"Task {task_id} not found")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/", tags=["About"], summary="Describe this API")
def root():
    """Returns the API's name, version and main endpoint."""
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks"]}


@app.get("/health", tags=["About"], summary="Check the server is alive")
def health():
    """Returns {"status": "ok"} while the server is running."""
    return {"status": "ok"}


@app.get("/tasks", tags=["Tasks"], summary="List all tasks", response_model=list[Task])
def list_tasks():
    """Returns every task in the list."""
    return tasks


@app.get("/tasks/{task_id}", tags=["Tasks"], summary="Get one task", response_model=Task, responses=NOT_FOUND)
def get_task(task_id: int):
    """Returns the task with this id, or 404 if it does not exist."""
    return find_task(task_id)


@app.post("/tasks", tags=["Tasks"], summary="Create a task", status_code=201, response_model=Task, responses=BAD_REQUEST)
def create_task(body: TaskCreate):
    """Adds a new task with the next free id and done = false. Returns 201 and the created task."""
    global next_id
    task = {"id": next_id, "title": clean_title(body.title), "done": False}
    tasks.append(task)
    next_id += 1
    return task


@app.put("/tasks/{task_id}", tags=["Tasks"], summary="Update a task", response_model=Task, responses={**NOT_FOUND, **BAD_REQUEST})
def update_task(task_id: int, body: TaskUpdate):
    """Changes the task's title and/or done status. Send at least one of the two."""
    task = find_task(task_id)
    if body.title is None and body.done is None:
        raise HTTPException(status_code=400, detail="Provide 'title' and/or 'done' to update")
    if body.title is not None:
        task["title"] = clean_title(body.title)
    if body.done is not None:
        task["done"] = body.done
    return task


@app.delete("/tasks/{task_id}", tags=["Tasks"], summary="Delete a task", status_code=204, responses=NOT_FOUND)
def delete_task(task_id: int):
    """Removes the task. Returns 204 with an empty body."""
    task = find_task(task_id)
    tasks.remove(task)
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Keep the docs honest: this API answers bad input with 400, never FastAPI's default 422
# ---------------------------------------------------------------------------

def openapi_without_422():
    if app.openapi_schema is None:
        schema = FastAPI.openapi(app)
        for path in schema["paths"].values():
            for operation in path.values():
                operation.get("responses", {}).pop("422", None)
        for name in ("HTTPValidationError", "ValidationError"):
            schema.get("components", {}).get("schemas", {}).pop(name, None)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = openapi_without_422
