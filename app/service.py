"""Business rules for tasks. Knows nothing about HTTP or about which database is used."""

from app.repositories.base import TaskRepository


class TaskNotFound(Exception):
    def __init__(self, task_id: int) -> None:
        super().__init__(f"Task {task_id} not found")


class InvalidInput(Exception):
    pass


def clean_title(title: str) -> str:
    title = title.strip()
    if not title:
        raise InvalidInput("'title' must not be empty")
    return title


class TaskService:
    def __init__(self, repository: TaskRepository) -> None:
        self.repository = repository

    def list_tasks(self, done: bool | None = None, search: str | None = None) -> list[dict]:
        return self.repository.list_all(done=done, search=search)

    def get_task(self, task_id: int) -> dict:
        task = self.repository.get(task_id)
        if task is None:
            raise TaskNotFound(task_id)
        return task

    def create_task(self, title: str) -> dict:
        return self.repository.add(clean_title(title))

    def update_task(self, task_id: int, title: str | None, done: bool | None) -> dict:
        task = self.get_task(task_id)  # 404 first if the task does not exist
        if title is None and done is None:
            raise InvalidInput("Provide 'title' and/or 'done' to update")
        new_title = clean_title(title) if title is not None else task["title"]
        new_done = done if done is not None else task["done"]
        updated = self.repository.update(task_id, new_title, new_done)
        if updated is None:  # deleted by someone else in the meantime
            raise TaskNotFound(task_id)
        return updated

    def delete_task(self, task_id: int) -> None:
        if not self.repository.delete(task_id):
            raise TaskNotFound(task_id)

    def database_ok(self) -> bool:
        return self.repository.ping()

    def stats(self) -> dict:
        total, finished = self.repository.stats()
        return {"total": total, "done": finished, "open": total - finished}

    def reset(self) -> list[dict]:
        return self.repository.reset()
