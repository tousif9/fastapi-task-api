"""The one place that decides where tasks are stored.

Switching storage means editing only this file: the service and the routes
depend on the TaskRepository interface, never on a specific database.
"""

import os

from app.repositories.sqlite import SqliteTaskRepository


def create_repository():
    return SqliteTaskRepository(os.environ.get("TASKS_DB", "tasks.db"))
