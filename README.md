# Task API

A small REST API for a to-do list, built with **Python, FastAPI and SQLite**. It supports the four CRUD operations (create, read, update and delete), validates every request, returns the correct HTTP status codes and documents itself with Swagger UI. Tasks are stored in a SQLite database, so they survive a server restart.

Built by **Tousif Akhand** for the FlyRank Backend AI Engineering track: Week 2 (BE-01, the in-memory API) and Week 3 (A2, moving storage to SQLite).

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

On the first run the server creates `tasks.db`, creates the `tasks` table and adds 3 example tasks. There is no database to install and no manual setup.

## Storage: why SQLite

The API stores its tasks in **SQLite**, a database that is a single file on disk.

- **Single file, zero setup:** there is no database server to install or run. Python's built-in `sqlite3` module opens the file, and the file is created automatically if it is missing.
- **Survives restarts:** tasks are written to disk, so stopping and starting the server no longer loses them.
- **Real SQL:** every endpoint runs a real query (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) with `?` placeholders. User input is passed separately and never glued into the SQL text, which prevents SQL injection.

**Where the database lives:** `tasks.db` in the project folder. It is listed in `.gitignore`, so each clone starts fresh with the 3 example tasks. Delete the file and restart the server to reset everything.

The table:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    id    INTEGER PRIMARY KEY,   -- SQLite hands out the ids
    title TEXT    NOT NULL,
    done  INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1))  -- stored as 0/1, returned as false/true
);
```

The 3 example tasks are seeded **only when the table is empty**, so restarting never duplicates them.

![tasks.db open in DB Browser for SQLite](docs/db-browser.png)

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

`test_main.py` covers every endpoint, every status code and every validation rule, plus persistence (17 tests). Each test runs against its own temporary `tasks.db`.

```bash
pytest
```

## Proof that the API did not change

The 13 tests I wrote for the in-memory version in Week 2 still pass against SQLite, and I did not change a single one of them. Only the setup changed: each test now starts with a fresh temporary database. Identical tests passing is the proof that storage is just an implementation detail: clients send the same requests and get the same responses, whether the tasks live in a Python list or in `tasks.db`. I added 4 new tests for what SQLite adds: the seed runs only once, a task survives a restart, the API and the database show the same rows, and a SQL injection attempt in `?search=` is treated as plain text.

**Extras done in SQL:** `?search=` uses `WHERE title LIKE ?`, `?done=` uses `WHERE done = ?`, and `/stats` uses `SELECT COUNT(*)` and `SUM(done)` instead of counting in Python.

**Index:** `idx_tasks_done` on the `done` column lets SQLite find finished or open tasks without reading every row, which matters once the table grows. (A `LIKE '%word%'` search cannot use a normal index, because the word can appear anywhere in the title.)

**Transaction:** creating the table and seeding the 3 tasks run inside one transaction, and so does `/reset`. If anything fails halfway, nothing is saved, so the database can never end up with only one or two of the example tasks.

## Persistence: the mortality experiment again

**Week 2 (memory):** I created a task, so `/stats` showed 4 tasks, then restarted the server: only the 3 example tasks were left, because the list lived in the server's memory.

**Week 3 (SQLite):** I ran the same experiment. I created "Walk the dog" and marked it done, stopped the server and started it again. `GET /tasks/4` still returned `{"id":4,"title":"Walk the dog","done":true}`. The task now lives in `tasks.db` on disk, not in the program's memory.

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
├── main.py            The API: SQLite storage, models, error handling and endpoints
├── test_main.py       Automated tests (pytest)
├── requirements.txt   Dependencies
├── docs/              Swagger and DB Browser screenshots
└── tasks.db           The database (created on first run, not committed)
```

## What I learned

- How an HTTP method and a path together define an endpoint, and how CRUD maps onto POST, GET, PUT and DELETE
- Why status codes matter: machines read `201`, `204`, `400` and `404`, not the message text
- Validating input on the server instead of trusting the client
- Returning one consistent error format (`{"error": "..."}`) and keeping the docs accurate, including replacing FastAPI's default `422` with `400`
- Why in-memory data is not enough, and how moving to SQLite gives persistence
- Changing only the storage layer while the endpoints and their responses stay exactly the same
- Writing parameterized SQL queries and using a transaction so the seed is all-or-nothing

## Limitations

- SQLite allows only one writer at a time, which is fine for this API but not for a busy multi-user service (that would need PostgreSQL).
- Changing the table's columns has to be done by hand, because there are no migrations yet.
- There is no authentication, so anyone who can reach the server can change the list.
- `/tasks` returns every task at once, with no pagination.
