from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Task API", version="1.0")

# In-memory "database": a plain Python list. It resets every time the server restarts.
tasks = [
    {"id": 1, "title": "Buy milk", "done": False},
    {"id": 2, "title": "Finish BE-01 assignment", "done": False},
    {"id": 3, "title": "Read about HTTP status codes", "done": True},
]
next_id = 4  # the id the next new task will get


class TaskCreate(BaseModel):
    title: str


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    # Every error goes back as {"error": "..."} instead of FastAPI's default {"detail": "..."}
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


@app.get("/")
def root():
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks"]}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tasks")
def list_tasks():
    return tasks


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    return find_task(task_id)


@app.post("/tasks", status_code=201)
def create_task(body: TaskCreate):
    global next_id
    task = {"id": next_id, "title": clean_title(body.title), "done": False}
    tasks.append(task)
    next_id += 1
    return task
