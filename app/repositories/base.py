"""The contract every storage class must follow.

The service only talks to this interface, so it never knows (or cares) whether
tasks live in a Python list, a SQLite file or a Postgres server.
A task is always returned as a plain dict: {"id": int, "title": str, "done": bool}.
"""

from typing import Protocol

EXAMPLE_TASKS = [
    ("Buy milk", False),
    ("Finish BE-01 assignment", False),
    ("Read about HTTP status codes", True),
]


class TaskRepository(Protocol):
    def init(self) -> None:
        """Prepare storage on start-up: create the table if needed and seed the examples only when empty."""

    def close(self) -> None:
        """Release connections on shut-down."""

    def ping(self) -> bool:
        """True if the storage answers a trivial query (used by the health check)."""

    def list_all(self, done: bool | None = None, search: str | None = None) -> list[dict]:
        """All tasks ordered by id, optionally filtered by done and a case-insensitive title search."""

    def get(self, task_id: int) -> dict | None:
        """One task, or None if no task has this id."""

    def add(self, title: str) -> dict:
        """Insert a new task with done = false and return it with its new id."""

    def update(self, task_id: int, title: str, done: bool) -> dict | None:
        """Overwrite title and done. Returns the updated task, or None if the id does not exist."""

    def delete(self, task_id: int) -> bool:
        """Remove the task. Returns False if the id does not exist."""

    def stats(self) -> tuple[int, int]:
        """(total tasks, finished tasks)."""

    def reset(self) -> list[dict]:
        """Delete everything and restore the 3 example tasks with ids 1, 2 and 3."""
