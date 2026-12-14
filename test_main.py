"""API tests. The same tests run against every storage implementation,
which proves they all follow the same TaskRepository interface."""

import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.main import app
from app.repositories.memory import InMemoryTaskRepository
from app.repositories.postgres import PostgresTaskRepository
from app.repositories.sqlite import SqliteTaskRepository

# Postgres tests run when TEST_DATABASE_URL points at a test database, e.g. the one in Docker
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
needs_postgres = pytest.mark.skipif(not TEST_DATABASE_URL, reason="set TEST_DATABASE_URL to run the Postgres tests")


def make_memory(tmp_path):
    return InMemoryTaskRepository()


def make_sqlite(tmp_path):
    return SqliteTaskRepository(str(tmp_path / "test_tasks.db"))


def make_postgres(tmp_path):
    return PostgresTaskRepository(TEST_DATABASE_URL)


REPOSITORIES = {"memory": make_memory, "sqlite": make_sqlite}
if TEST_DATABASE_URL:
    REPOSITORIES["postgres"] = make_postgres


@pytest.fixture(params=list(REPOSITORIES))
def client(request, tmp_path, monkeypatch):
    factory = REPOSITORIES[request.param]
    repository = factory(tmp_path)
    repository.init()
    repository.reset()  # every test starts from the 3 example tasks with ids 1, 2 and 3
    monkeypatch.setattr(storage, "create_repository", lambda: repository)
    with TestClient(app) as test_client:  # "with" runs the start-up code, like a real server
        test_client.repository = repository
        yield test_client
    repository.close()


def test_root_and_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "ok", "db": "ok"}


def test_list_and_get_one(client):
    assert len(client.get("/tasks").json()) == 3
    assert client.get("/tasks/1").json()["title"] == "Buy milk"


def test_unknown_id_returns_404_with_error(client):
    response = client.get("/tasks/99")
    assert response.status_code == 404
    assert response.json() == {"error": "Task 99 not found"}


def test_create_returns_201_and_adds_task(client):
    response = client.post("/tasks", json={"title": "Walk the dog"})
    assert response.status_code == 201
    assert response.json() == {"id": 4, "title": "Walk the dog", "done": False}
    assert len(client.get("/tasks").json()) == 4


@pytest.mark.parametrize("body", [{}, {"title": ""}, {"title": "   "}])
def test_create_rejects_missing_or_empty_title(client, body):
    response = client.post("/tasks", json=body)
    assert response.status_code == 400
    assert "error" in response.json()


def test_update_title_and_done(client):
    response = client.put("/tasks/1", json={"title": "Buy oat milk", "done": True})
    assert response.status_code == 200
    assert response.json() == {"id": 1, "title": "Buy oat milk", "done": True}


def test_update_keeps_fields_that_are_left_out(client):
    assert client.put("/tasks/1", json={"done": True}).json() == {"id": 1, "title": "Buy milk", "done": True}


@pytest.mark.parametrize("body", [{}, {"title": ""}])
def test_update_rejects_empty_body_or_title(client, body):
    assert client.put("/tasks/1", json=body).status_code == 400


def test_update_unknown_id_returns_404(client):
    assert client.put("/tasks/99", json={"done": True}).status_code == 404


def test_delete_returns_204_then_404(client):
    response = client.delete("/tasks/2")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/tasks/2").status_code == 404
    assert client.delete("/tasks/2").status_code == 404


def test_filters_and_stats(client):
    assert [t["id"] for t in client.get("/tasks?done=true").json()] == [3]
    assert [t["id"] for t in client.get("/tasks?search=MILK").json()] == [1]
    assert client.get("/stats").json() == {"total": 3, "done": 1, "open": 2}


def test_reset_restores_the_examples(client):
    client.post("/tasks", json={"title": "Walk the dog"})
    assert [t["id"] for t in client.post("/reset").json()] == [1, 2, 3]


def test_search_input_is_not_treated_as_sql(client):
    # A classic injection attempt is just a search word: it matches nothing and deletes nothing
    response = client.get("/tasks", params={"search": "'; DROP TABLE tasks; --"})
    assert response.status_code == 200
    assert response.json() == []
    assert len(client.get("/tasks").json()) == 3


# ---------------------------------------------------------------------------
# Persistence: only real databases keep data when the app restarts
# ---------------------------------------------------------------------------

def test_sqlite_data_survives_an_app_restart(tmp_path):
    path = str(tmp_path / "restart.db")
    first = SqliteTaskRepository(path)
    first.init()
    first.add("Walk the dog")
    second = SqliteTaskRepository(path)  # a new app process opening the same database
    second.init()                         # start-up runs again: nothing is re-seeded or lost
    assert [t["title"] for t in second.list_all()] == ["Buy milk", "Finish BE-01 assignment", "Read about HTTP status codes", "Walk the dog"]


def test_sqlite_api_and_database_show_the_same_rows(tmp_path, monkeypatch):
    path = str(tmp_path / "rows.db")
    monkeypatch.setattr(storage, "create_repository", lambda: SqliteTaskRepository(path))
    with TestClient(app) as test_client:
        test_client.post("/tasks", json={"title": "Walk the dog"})
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT id, title, done FROM tasks WHERE id = 4").fetchall()
    assert rows == [(4, "Walk the dog", 0)]


@needs_postgres
def test_postgres_data_survives_an_app_restart():
    first = PostgresTaskRepository(TEST_DATABASE_URL)
    first.init()
    first.reset()
    first.add("Walk the dog")
    first.close()                                     # the app stops
    second = PostgresTaskRepository(TEST_DATABASE_URL)  # a new app process connects to the same database
    second.init()                                     # start-up runs init.sql again: nothing re-seeded or lost
    try:
        assert [t["title"] for t in second.list_all()] == [
            "Buy milk", "Finish BE-01 assignment", "Read about HTTP status codes", "Walk the dog"]
    finally:
        second.close()


@needs_postgres
def test_postgres_rejects_an_empty_title_even_without_the_service():
    # The CHECK constraint in init.sql is a second line of defence behind the service's own check
    import psycopg
    repository = PostgresTaskRepository(TEST_DATABASE_URL)
    repository.init()
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            repository.add("   ")
    finally:
        repository.close()


def test_health_reports_503_when_the_database_is_down(tmp_path, monkeypatch):
    repository = InMemoryTaskRepository()
    monkeypatch.setattr(repository, "ping", lambda: False)  # simulate a database that stopped answering
    monkeypatch.setattr(storage, "create_repository", lambda: repository)
    with TestClient(app) as test_client:
        response = test_client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "db": "unreachable"}
