"""The one place that decides where tasks are stored.

Switching storage means editing only this file: the service and the routes
depend on the TaskRepository interface, never on a specific database.
"""

import os

from dotenv import load_dotenv

from app.repositories.postgres import PostgresTaskRepository

load_dotenv()  # reads .env when the app runs on your machine; Docker Compose passes the variables itself


def create_repository():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    return PostgresTaskRepository(url)
