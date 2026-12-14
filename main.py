"""Task API: a small to-do list API built with FastAPI, stored in SQLite.

Author: Tousif Akhand
"""

import os
import sqlite3
from contextlib import asynccontextmanager, closing

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# SQLite database: the tasks live in tasks.db, so they survive a restart
# ---------------------------------------------------------------------------

EXAMPLE_TITLES = [
    ("Buy milk", False),
    ("Finish BE-01 assignment", False),
    ("Read about HTTP status codes", True),
]


def db_path() -> str:
    """Where the database file lives. Tests point TASKS_DB at a temporary file."""
    return os.environ.get("TASKS_DB", "tasks.db")


def connect() -> sqlite3.Connection:
    """Opens the database (and creates the file if it does not exist yet)."""
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["title"]
    return conn


def seed(conn: sqlite3.Connection) -> None:
    """Inserts the 3 example tasks. done is stored as 0 or 1."""
    conn.executemany(
        "INSERT INTO tasks (title, done) VALUES (?, ?)",
        [(title, int(done)) for title, done in EXAMPLE_TITLES],
    )


def init_db() -> None:
    """Creates the tasks table if it is missing and seeds it only when it is empty."""
    # "with conn" is a transaction: everything inside is saved together or not at all
    with closing(connect()) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id    INTEGER PRIMARY KEY,
                title TEXT    NOT NULL,
                done  INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1))
            )
            """
        )
        # An index lets SQLite find rows by done (the ?done= filter and /stats) without scanning every row
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done)")
        (count,) = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()
        if count == 0:
            seed(conn)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # runs once when the server starts
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Task API",
    version="1.0",
    description=(
        "A small to-do list API with full CRUD (create, read, update and delete). "
        "Tasks are stored in a SQLite database (tasks.db), so they survive a restart."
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


class Stats(BaseModel):
    total: int = Field(examples=[7])
    done: int = Field(examples=[3])
    open: int = Field(examples=[4])


class Error(BaseModel):
    error: str = Field(examples=["Task 99 not found"])


NOT_FOUND = {404: {"model": Error, "description": "No task has this id",
                   "content": {"application/json": {"example": {"error": "Task 99 not found"}}}}}
BAD_REQUEST = {400: {"model": Error, "description": "Missing, empty or invalid input",
                     "content": {"application/json": {"example": {"error": "'title' must not be empty"}}}}}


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


def row_to_task(row: sqlite3.Row) -> dict:
    """Turns a database row into the JSON shape clients get. done goes from 0/1 to false/true."""
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


def fetch_task(conn: sqlite3.Connection, task_id: int) -> dict:
    """Reads one task from the database, or raises 404 if no row has this id."""
    row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return row_to_task(row)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/", tags=["About"], summary="Describe this API")
def root():
    """Returns the API's name, version and main endpoint."""
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks", "/stats", "/reset"]}


@app.get("/health", tags=["About"], summary="Check the server is alive")
def health():
    """Returns {"status": "ok"} while the server is running."""
    return {"status": "ok"}


@app.get("/tasks", tags=["Tasks"], summary="List tasks", response_model=list[Task])
def list_tasks(done: bool | None = None, search: str | None = None):
    """Returns every task. Optional filters: ?done=true or ?done=false, and ?search=word (case-insensitive)."""
    # The filtering happens in SQL, not in a Python loop. Values always go in as ? parameters.
    sql = "SELECT id, title, done FROM tasks"
    conditions, params = [], []
    if done is not None:
        conditions.append("done = ?")
        params.append(int(done))
    if search:
        conditions.append("title LIKE ?")  # LIKE ignores case for English letters in SQLite
        params.append(f"%{search}%")
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY id"
    with closing(connect()) as conn:
        return [row_to_task(row) for row in conn.execute(sql, params)]


@app.get("/tasks/{task_id}", tags=["Tasks"], summary="Get one task", response_model=Task, responses=NOT_FOUND)
def get_task(task_id: int):
    """Returns the task with this id, or 404 if it does not exist."""
    with closing(connect()) as conn:
        return fetch_task(conn, task_id)


@app.post("/tasks", tags=["Tasks"], summary="Create a task", status_code=201, response_model=Task, responses=BAD_REQUEST)
def create_task(body: TaskCreate):
    """Adds a new task with done = false. The database gives it the next id. Returns 201 and the created task."""
    title = clean_title(body.title)
    with closing(connect()) as conn, conn:
        cursor = conn.execute("INSERT INTO tasks (title, done) VALUES (?, ?)", (title, 0))
        return fetch_task(conn, cursor.lastrowid)


@app.put("/tasks/{task_id}", tags=["Tasks"], summary="Update a task", response_model=Task, responses={**NOT_FOUND, **BAD_REQUEST})
def update_task(task_id: int, body: TaskUpdate):
    """Changes the task's title and/or done status. Send at least one of the two."""
    with closing(connect()) as conn, conn:
        task = fetch_task(conn, task_id)  # 404 first if the task does not exist
        if body.title is None and body.done is None:
            raise HTTPException(status_code=400, detail="Provide 'title' and/or 'done' to update")
        title = clean_title(body.title) if body.title is not None else task["title"]
        done = body.done if body.done is not None else task["done"]
        conn.execute("UPDATE tasks SET title = ?, done = ? WHERE id = ?", (title, int(done), task_id))
        return fetch_task(conn, task_id)


@app.delete("/tasks/{task_id}", tags=["Tasks"], summary="Delete a task", status_code=204, responses=NOT_FOUND)
def delete_task(task_id: int):
    """Removes the task. Returns 204 with an empty body."""
    with closing(connect()) as conn, conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cursor.rowcount == 0:  # no row had this id
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return Response(status_code=204)


@app.get("/stats", tags=["Extras"], summary="Count tasks", response_model=Stats)
def stats():
    """Counts how many tasks there are in total, finished and still open, using SQL."""
    with closing(connect()) as conn:
        total, finished = conn.execute("SELECT COUNT(*), COALESCE(SUM(done), 0) FROM tasks").fetchone()
    return {"total": total, "done": finished, "open": total - finished}


@app.post("/reset", tags=["Extras"], summary="Restore the 3 example tasks", response_model=list[Task])
def reset():
    """Throws away all changes and restores the 3 example tasks. Handy for demos."""
    with closing(connect()) as conn, conn:  # one transaction: delete and re-seed together
        conn.execute("DELETE FROM tasks")
        seed(conn)
    return list_tasks()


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
