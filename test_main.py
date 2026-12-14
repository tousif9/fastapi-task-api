import pytest
from fastapi.testclient import TestClient

import sqlite3
import os

from main import app, init_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    # Every test gets its own empty tasks.db in a temporary folder, seeded with the 3 examples
    monkeypatch.setenv("TASKS_DB", str(tmp_path / "test_tasks.db"))
    init_db()


def test_root_and_health():
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}


def test_list_and_get_one():
    assert len(client.get("/tasks").json()) == 3
    assert client.get("/tasks/1").json()["title"] == "Buy milk"


def test_unknown_id_returns_404_with_error():
    response = client.get("/tasks/99")
    assert response.status_code == 404
    assert response.json() == {"error": "Task 99 not found"}


def test_create_returns_201_and_adds_task():
    response = client.post("/tasks", json={"title": "Walk the dog"})
    assert response.status_code == 201
    assert response.json() == {"id": 4, "title": "Walk the dog", "done": False}
    assert len(client.get("/tasks").json()) == 4


@pytest.mark.parametrize("body", [{}, {"title": ""}, {"title": "   "}])
def test_create_rejects_missing_or_empty_title(body):
    response = client.post("/tasks", json=body)
    assert response.status_code == 400
    assert "error" in response.json()


def test_update_title_and_done():
    response = client.put("/tasks/1", json={"title": "Buy oat milk", "done": True})
    assert response.status_code == 200
    assert response.json() == {"id": 1, "title": "Buy oat milk", "done": True}


@pytest.mark.parametrize("body", [{}, {"title": ""}])
def test_update_rejects_empty_body_or_title(body):
    assert client.put("/tasks/1", json=body).status_code == 400


def test_update_unknown_id_returns_404():
    assert client.put("/tasks/99", json={"done": True}).status_code == 404


def test_delete_returns_204_then_404():
    response = client.delete("/tasks/2")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/tasks/2").status_code == 404
    assert client.delete("/tasks/2").status_code == 404


def test_filters_and_stats():
    assert [t["id"] for t in client.get("/tasks?done=true").json()] == [3]
    assert [t["id"] for t in client.get("/tasks?search=MILK").json()] == [1]
    assert client.get("/stats").json() == {"total": 3, "done": 1, "open": 2}


# ---------------------------------------------------------------------------
# Week 3: the data lives in SQLite
# ---------------------------------------------------------------------------

def test_seed_runs_only_once_across_restarts():
    init_db()  # a "restart" runs the start-up code again
    init_db()
    assert len(client.get("/tasks").json()) == 3


def test_created_task_survives_a_restart():
    client.post("/tasks", json={"title": "Walk the dog"})
    client.put("/tasks/4", json={"done": True})
    init_db()  # restart: nothing is re-seeded and nothing is lost
    assert client.get("/tasks/4").json() == {"id": 4, "title": "Walk the dog", "done": True}


def test_api_and_database_show_the_same_rows():
    client.post("/tasks", json={"title": "Walk the dog"})
    with sqlite3.connect(os.environ["TASKS_DB"]) as conn:
        rows = conn.execute("SELECT id, title, done FROM tasks WHERE id = 4").fetchall()
    assert rows == [(4, "Walk the dog", 0)]


def test_search_input_is_not_treated_as_sql():
    # A classic injection attempt is just a search word: it matches nothing and deletes nothing
    response = client.get("/tasks", params={"search": "'; DROP TABLE tasks; --"})
    assert response.status_code == 200
    assert response.json() == []
    assert len(client.get("/tasks").json()) == 3
