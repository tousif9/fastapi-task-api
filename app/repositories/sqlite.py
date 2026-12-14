"""SQLite storage: the A2 version. Tasks live in a file (tasks.db), so they survive a restart."""

import sqlite3
from contextlib import closing

from app.repositories.base import EXAMPLE_TASKS


def _row_to_task(row: sqlite3.Row) -> dict:
    # done is stored as 0 or 1 in SQLite; clients get false or true
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


class SqliteTaskRepository:
    def __init__(self, path: str) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _seed(self, conn: sqlite3.Connection) -> None:
        conn.executemany(
            "INSERT INTO tasks (title, done) VALUES (?, ?)",
            [(title, int(done)) for title, done in EXAMPLE_TASKS],
        )

    def init(self) -> None:
        # "with conn" is a transaction: everything inside is saved together or not at all
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id    INTEGER PRIMARY KEY,
                    title TEXT    NOT NULL,
                    done  INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1))
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done)")
            (count,) = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()
            if count == 0:
                self._seed(conn)

    def close(self) -> None:
        pass  # a new connection is opened and closed for every call

    def ping(self) -> bool:
        try:
            with closing(self._connect()) as conn:
                return conn.execute("SELECT 1").fetchone()[0] == 1
        except sqlite3.Error:
            return False

    def list_all(self, done: bool | None = None, search: str | None = None) -> list[dict]:
        sql, conditions, params = "SELECT id, title, done FROM tasks", [], []
        if done is not None:
            conditions.append("done = ?")
            params.append(int(done))
        if search:
            conditions.append("title LIKE ?")  # LIKE ignores case for English letters in SQLite
            params.append(f"%{search}%")
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY id"
        with closing(self._connect()) as conn:
            return [_row_to_task(row) for row in conn.execute(sql, params)]

    def get(self, task_id: int) -> dict | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return _row_to_task(row) if row else None

    def add(self, title: str) -> dict:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute("INSERT INTO tasks (title, done) VALUES (?, 0)", (title,))
            new_id = cursor.lastrowid
        return self.get(new_id)

    def update(self, task_id: int, title: str, done: bool) -> dict | None:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute("UPDATE tasks SET title = ?, done = ? WHERE id = ?", (title, int(done), task_id))
            if cursor.rowcount == 0:
                return None
        return self.get(task_id)

    def delete(self, task_id: int) -> bool:
        with closing(self._connect()) as conn, conn:
            return conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount > 0

    def stats(self) -> tuple[int, int]:
        with closing(self._connect()) as conn:
            total, finished = conn.execute("SELECT COUNT(*), COALESCE(SUM(done), 0) FROM tasks").fetchone()
        return total, finished

    def reset(self) -> list[dict]:
        with closing(self._connect()) as conn, conn:  # one transaction: delete and re-seed together
            conn.execute("DELETE FROM tasks")
            self._seed(conn)
        return self.list_all()
