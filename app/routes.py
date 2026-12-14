"""HTTP endpoints. Each route only translates HTTP to a service call and back."""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from app.models import Error, Stats, Task, TaskCreate, TaskUpdate
from app.service import TaskService

router = APIRouter()

NOT_FOUND = {404: {"model": Error, "description": "No task has this id",
                   "content": {"application/json": {"example": {"error": "Task 99 not found"}}}}}
BAD_REQUEST = {400: {"model": Error, "description": "Missing, empty or invalid input",
                     "content": {"application/json": {"example": {"error": "'title' must not be empty"}}}}}


def get_service(request: Request) -> TaskService:
    return request.app.state.service


@router.get("/", tags=["About"], summary="Describe this API")
def root():
    """Returns the API's name, version and main endpoint."""
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks", "/stats", "/reset"]}


@router.get("/health", tags=["About"], summary="Check the server and its database")
def health(service: TaskService = Depends(get_service)):
    """Runs SELECT 1 against the database. 200 with db "ok" when it answers, 503 with db "unreachable" when it does not.

    A load balancer calls this every few seconds and stops sending traffic to any copy of the app that returns 503.
    """
    if service.database_ok():
        return {"status": "ok", "db": "ok"}
    return JSONResponse(status_code=503, content={"status": "error", "db": "unreachable"})


@router.get("/tasks", tags=["Tasks"], summary="List tasks", response_model=list[Task])
def list_tasks(done: bool | None = None, search: str | None = None, service: TaskService = Depends(get_service)):
    """Returns every task. Optional filters: ?done=true or ?done=false, and ?search=word (case-insensitive)."""
    return service.list_tasks(done=done, search=search)


@router.get("/tasks/{task_id}", tags=["Tasks"], summary="Get one task", response_model=Task, responses=NOT_FOUND)
def get_task(task_id: int, service: TaskService = Depends(get_service)):
    """Returns the task with this id, or 404 if it does not exist."""
    return service.get_task(task_id)


@router.post("/tasks", tags=["Tasks"], summary="Create a task", status_code=201, response_model=Task, responses=BAD_REQUEST)
def create_task(body: TaskCreate, service: TaskService = Depends(get_service)):
    """Adds a new task with done = false. The database gives it the next id. Returns 201 and the created task."""
    return service.create_task(body.title)


@router.put("/tasks/{task_id}", tags=["Tasks"], summary="Update a task", response_model=Task, responses={**NOT_FOUND, **BAD_REQUEST})
def update_task(task_id: int, body: TaskUpdate, service: TaskService = Depends(get_service)):
    """Changes the task's title and/or done status. Send at least one of the two."""
    return service.update_task(task_id, body.title, body.done)


@router.delete("/tasks/{task_id}", tags=["Tasks"], summary="Delete a task", status_code=204, responses=NOT_FOUND)
def delete_task(task_id: int, service: TaskService = Depends(get_service)):
    """Removes the task. Returns 204 with an empty body."""
    service.delete_task(task_id)
    return Response(status_code=204)


@router.get("/stats", tags=["Extras"], summary="Count tasks", response_model=Stats)
def stats(service: TaskService = Depends(get_service)):
    """Counts how many tasks there are in total, finished and still open."""
    return service.stats()


@router.post("/reset", tags=["Extras"], summary="Restore the 3 example tasks", response_model=list[Task])
def reset(service: TaskService = Depends(get_service)):
    """Throws away all changes and restores the 3 example tasks. Handy for demos."""
    return service.reset()
