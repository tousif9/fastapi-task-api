# Task API

A small REST API for a to-do list, built with **Python and FastAPI**. It supports the four CRUD operations (create, read, update and delete), validates every request, returns the correct HTTP status codes and documents itself with Swagger UI.

Built by **Tousif Akhand** for the FlyRank Backend AI Engineering track (Week 2, BE-01).

![Swagger UI showing every endpoint](docs/swagger-ui.png)

## Run it

Requires **Python 3.10 or newer**.

```bash
git clone https://github.com/tousif9/fastapi-task-api.git
cd fastapi-task-api
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install the dependencies:

```bash
pip install -r requirements.txt
```

Then start the server with **one command**:

```bash
fastapi dev main.py
```

The API runs at **http://localhost:8000** and the interactive docs at **http://localhost:8000/docs**.

## Endpoints

| Method | Path | What it does | Success | Errors |
| --- | --- | --- | --- | --- |
| GET | `/` | Describes the API (name, version, endpoints) | 200 | – |
| GET | `/health` | Returns `{"status": "ok"}` while the server is alive | 200 | – |
| GET | `/tasks` | Lists all tasks. Optional filters: `?done=true` and `?search=milk` | 200 | – |
| GET | `/tasks/{id}` | Returns one task | 200 | 404 |
| POST | `/tasks` | Creates a task from `{"title": "..."}` | 201 | 400 |
| PUT | `/tasks/{id}` | Updates `title` and/or `done` | 200 | 400, 404 |
| DELETE | `/tasks/{id}` | Deletes a task and returns an empty body | 204 | 404 |
| GET | `/stats` | Counts total, finished and open tasks | 200 | – |
| POST | `/reset` | Restores the 3 example tasks | 200 | – |

A task looks like this:

```json
{ "id": 1, "title": "Buy milk", "done": false }
```

### Status codes and errors

Every error returns JSON with a single `error` message, never an empty response.

| Code | Meaning | Example |
| --- | --- | --- |
| 200 | Read or update succeeded | `GET /tasks/1` |
| 201 | Task created | `POST /tasks` |
| 204 | Task deleted, nothing to return | `DELETE /tasks/1` |
| 400 | Missing, empty or invalid input | `{"error": "'title' must not be empty"}` |
| 404 | No task has this id | `{"error": "Task 99 not found"}` |

**Validation rules:** `POST` requires a non-empty `title`. `PUT` needs at least one of `title` or `done`, and a given `title` must not be empty. A title made only of spaces counts as empty.

## The full CRUD cycle with `curl -i`

Real output from this API: create a task, mark it done, delete it and confirm it is gone. On Windows PowerShell, type `curl.exe` instead of `curl`.

```text
$ curl -i -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{"title":"Walk the dog"}'
HTTP/1.1 201 Created
content-type: application/json

{"id":4,"title":"Walk the dog","done":false}

$ curl -i -X PUT http://localhost:8000/tasks/4 -H "Content-Type: application/json" -d '{"done":true}'
HTTP/1.1 200 OK
content-type: application/json

{"id":4,"title":"Walk the dog","done":true}

$ curl -i -X DELETE http://localhost:8000/tasks/4
HTTP/1.1 204 No Content

$ curl -i http://localhost:8000/tasks/4
HTTP/1.1 404 Not Found
content-type: application/json

{"error":"Task 4 not found"}
```

Invalid input is rejected with `400`:

```text
$ curl -i -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{}'
HTTP/1.1 400 Bad Request
content-type: application/json

{"error":"Invalid request: 'title' field required"}
```

## Swagger UI

FastAPI generates the documentation from the code. Each endpoint has a summary, a description and its possible responses, and the whole CRUD cycle can be run from the browser with **Try it out**.

![Creating a task with Try it out in Swagger UI](docs/swagger-try-it-out.png)

## Automated tests

`test_main.py` covers every endpoint, every status code and every validation rule (13 tests).

```bash
pytest
```

## The mortality experiment

I created a task, so `/stats` showed 4 tasks, then restarted the server and called it again: only the 3 example tasks were left. The tasks live in a Python list in the server's memory, so everything disappears when the process stops, which is why a real API needs a database.

## Exploring the database by hand

I opened `tasks.db` in **DB Browser for SQLite** and ran these queries in its **Execute SQL** tab:

```sql
SELECT * FROM tasks;                -- list every task
SELECT * FROM tasks WHERE done = 1; -- only completed tasks
SELECT COUNT(*) FROM tasks;         -- how many tasks are there?
UPDATE tasks SET done = 1;          -- mark every task completed
DELETE FROM tasks WHERE done = 1;   -- delete all completed tasks
```

**Example query:** `SELECT * FROM tasks WHERE done = 1;` returned one row: task 3, "Read about HTTP status codes", the only example task that starts as finished.

After running `UPDATE tasks SET done = 1;` I called `GET /tasks` and every task showed `"done": true` straight away, without restarting the server. The API and DB Browser read the same file, so there is nothing to sync: `tasks.db` is the single source of truth.

## Project structure

```text
fastapi-task-api/
├── main.py            The API: models, error handling and endpoints
├── test_main.py       Automated tests (pytest)
├── requirements.txt   Dependencies
└── docs/              Swagger screenshots
```

## What I learned

- How an HTTP method and a path together define an endpoint, and how CRUD maps onto POST, GET, PUT and DELETE
- Why status codes matter: machines read `201`, `204`, `400` and `404`, not the message text
- Validating input on the server instead of trusting the client
- Returning one consistent error format (`{"error": "..."}`) and keeping the docs accurate, including replacing FastAPI's default `422` with `400`
- Why in-memory data is not enough, which leads to databases in Week 3

## Limitations

- Data is stored in memory only and is lost on restart.
- There is no authentication, so anyone who can reach the server can change the list.
- `/tasks` returns every task at once, with no pagination.
