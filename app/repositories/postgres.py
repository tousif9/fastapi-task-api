"""PostgreSQL storage: tasks live in a Postgres server, normally running in Docker.

Follows the same TaskRepository interface as the in-memory and SQLite versions,
so the service and the routes do not change when this one is used.
"""

from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

INIT_SQL = Path(__file__).resolve().parents[2] / "db" / "init.sql"
COLUMNS = "id, title, done"


class PostgresTaskRepository:
    def __init__(self, database_url: str) -> None:
        # A pool keeps a few connections open and lends one to each request
        self.pool = ConnectionPool(database_url, min_size=1, max_size=5, open=False, kwargs={"row_factory": dict_row})

    def init(self) -> None:
        self.pool.open(wait=True, timeout=30)  # fail clearly if the database cannot be reached
        with self.pool.connection() as conn:
            conn.execute(INIT_SQL.read_text())  # same SQL file Docker runs on a new volume

    def close(self) -> None:
        self.pool.close()

    def ping(self) -> bool:
        try:
            with self.pool.connection(timeout=2) as conn:
                return conn.execute("SELECT 1 AS ok").fetchone()["ok"] == 1
        except (psycopg.Error, Exception):
            return False

    def list_all(self, done: bool | None = None, search: str | None = None) -> list[dict]:
        sql, conditions, params = f"SELECT {COLUMNS} FROM tasks", [], []
        if done is not None:
            conditions.append("done = %s")
            params.append(done)
        if search:
            conditions.append("title ILIKE %s")  # ILIKE ignores upper and lower case
            params.append(f"%{search}%")
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY id"
        with self.pool.connection() as conn:
            return conn.execute(sql, params).fetchall()

    def get(self, task_id: int) -> dict | None:
        with self.pool.connection() as conn:
            return conn.execute(f"SELECT {COLUMNS} FROM tasks WHERE id = %s", (task_id,)).fetchone()

    def add(self, title: str) -> dict:
        with self.pool.connection() as conn:
            return conn.execute(f"INSERT INTO tasks (title) VALUES (%s) RETURNING {COLUMNS}", (title,)).fetchone()

    def update(self, task_id: int, title: str, done: bool) -> dict | None:
        with self.pool.connection() as conn:
            return conn.execute(
                f"UPDATE tasks SET title = %s, done = %s WHERE id = %s RETURNING {COLUMNS}", (title, done, task_id)
            ).fetchone()

    def delete(self, task_id: int) -> bool:
        with self.pool.connection() as conn:
            return conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,)).rowcount > 0

    def stats(self) -> tuple[int, int]:
        with self.pool.connection() as conn:
            row = conn.execute("SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE done) AS finished FROM tasks").fetchone()
        return row["total"], row["finished"]

    def reset(self) -> list[dict]:
        with self.pool.connection() as conn:  # one transaction: empty the table, restart ids at 1, re-seed
            conn.execute("TRUNCATE tasks RESTART IDENTITY")
            conn.execute(INIT_SQL.read_text())
        return self.list_all()
