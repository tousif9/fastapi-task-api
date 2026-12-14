"""In-memory storage: the A1 version. Data disappears when the process stops (used by fast tests)."""

from app.repositories.base import EXAMPLE_TASKS


class InMemoryTaskRepository:
    def __init__(self) -> None:
        self._tasks: list[dict] = []
        self._next_id = 1

    def init(self) -> None:
        if not self._tasks:
            self.reset()

    def close(self) -> None:
        pass

    def ping(self) -> bool:
        return True  # a Python list is always reachable

    def list_all(self, done: bool | None = None, search: str | None = None) -> list[dict]:
        result = [dict(task) for task in self._tasks]
        if done is not None:
            result = [task for task in result if task["done"] == done]
        if search:
            result = [task for task in result if search.lower() in task["title"].lower()]
        return result

    def get(self, task_id: int) -> dict | None:
        for task in self._tasks:
            if task["id"] == task_id:
                return dict(task)
        return None

    def add(self, title: str) -> dict:
        task = {"id": self._next_id, "title": title, "done": False}
        self._tasks.append(task)
        self._next_id += 1
        return dict(task)

    def update(self, task_id: int, title: str, done: bool) -> dict | None:
        for task in self._tasks:
            if task["id"] == task_id:
                task["title"], task["done"] = title, done
                return dict(task)
        return None

    def delete(self, task_id: int) -> bool:
        before = len(self._tasks)
        self._tasks = [task for task in self._tasks if task["id"] != task_id]
        return len(self._tasks) < before

    def stats(self) -> tuple[int, int]:
        return len(self._tasks), sum(1 for task in self._tasks if task["done"])

    def reset(self) -> list[dict]:
        self._tasks = [{"id": i, "title": title, "done": done} for i, (title, done) in enumerate(EXAMPLE_TASKS, start=1)]
        self._next_id = len(self._tasks) + 1
        return self.list_all()
