# Task API

A small REST API for a to-do list, built with **Python, FastAPI and PostgreSQL**. It supports the four CRUD operations (create, read, update and delete), validates every request, returns the correct HTTP status codes and documents itself with Swagger UI. Postgres runs in Docker with a volume, so tasks survive restarts of both the app and the database container.

Built by **Tousif Akhand** for the FlyRank Backend AI Engineering track, in the same repo across three storage swaps: **A1** (in memory), **A2** (SQLite) and **A3** (PostgreSQL in Docker).

![Swagger UI showing every endpoint](docs/swagger-ui.png)

## Run it: the whole stack with one command

Requires **Docker Desktop** (or Docker Engine with Compose).

```bash
git clone https://github.com/tousif9/fastapi-task-api.git
cd fastapi-task-api
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
docker compose up --build
```

This starts two containers: **db** (PostgreSQL 16 with the named volume `pgdata`) and **app** (this API). The app waits until Postgres passes its health check. The API runs at **http://localhost:8000** and the interactive docs at **http://localhost:8000/docs**.

Change `POSTGRES_PASSWORD` in `.env` before you run it, and keep the same password in `DATABASE_URL`.

### Run the app on your machine instead (for development)

Start only the database in Docker, then run the API with Python 3.10 or newer:

```bash
docker compose up -d db
python -m venv .venv
.venv\Scripts\Activate.ps1     # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
fastapi dev main.py
```

The app reads `DATABASE_URL` from `.env`, which points at `localhost:5432`.

## Architecture: routes → service → repository

```text
app/
├── routes.py        HTTP only: turns requests into service calls and results into responses
├── service.py       The rules: empty titles are rejected, unknown ids are 404, update needs title and/or done
├── repositories/
│   ├── base.py      The TaskRepository interface every storage class follows
│   ├── memory.py    A Python list (A1)
│   ├── sqlite.py    A SQLite file (A2)
│   └── postgres.py  A PostgreSQL server (A3)
├── storage.py       The ONE file that decides which repository the app uses
└── main.py          Creates the app, wires the service to the repository, maps errors to JSON
```

The routes only know the service, and the service only knows the `TaskRepository` interface. None of them knows which database is behind it.

## Storage: PostgreSQL in Docker

- **The table** is created by one SQL file, [`db/init.sql`](db/init.sql). Postgres runs it automatically when the volume is first created, and the app runs it again on every start-up. It uses `IF NOT EXISTS` and seeds the 3 example tasks only when the table is empty, so it is safe to run any number of times.
- **The connection string** comes from `.env`, which is gitignored. [`.env.example`](.env.example) is committed so anyone can create their own `.env` in one step.
- **The volume** `pgdata` holds the database files outside the container, so stopping, removing or rebuilding the containers does not delete the data.
- **Safety:** every query uses `%s` parameters, never string building. The table also has a `CHECK` constraint, so an empty title is rejected by the database itself as a second line of defence.

```sql
CREATE TABLE IF NOT EXISTS tasks (
    id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    done  BOOLEAN NOT NULL DEFAULT FALSE
);
```

## Endpoints

| Method | Path | What it does | Success | Errors |
| --- | --- | --- | --- | --- |
| GET | `/` | Describes the API (name, version, endpoints) | 200 | – |
| GET | `/health` | Runs `SELECT 1` on the database: `{"status": "ok", "db": "ok"}` | 200 | 503 |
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

## The data in the database

`\dt`, a `SELECT` and the indexes, run in `psql` against the `tasks` database after the persistence check below:

![psql showing the tasks table, its rows and its indexes](docs/postgres-data.png)

With Docker Compose, open the same prompt with:

```bash
docker compose exec db psql -U tasks -d tasks
```

## Proof that switching storage changed only one file

To be honest about the starting point: my A2 (SQLite) version did **not** have layers yet. The SQL lived inside the route functions in one `main.py`. So I did this in two separate commits, and the git history shows both:

1. **`Refactor: split into routes, service and repository layers (no behaviour change)`**: I moved the existing SQLite code behind a `TaskRepository` interface. Every test still passed afterwards, so the API behaved exactly as before.
2. **`Postgres repository: swap storage in app/storage.py only (service and routes unchanged)`**: I added `postgres.py` and `db/init.sql`, then changed `create_repository()` in `app/storage.py` to return the Postgres repository.

You can check the second commit yourself:

```bash
git show --stat 887bba8 -- app/service.py app/routes.py app/main.py app/models.py
```

It prints nothing: **the service, the routes, the app setup and the models did not change by a single line.** The only existing application file that changed was `app/storage.py`. (Later, as a separate extra, I extended `/health` to check the database. That was a new feature, not part of the storage swap.)

## Automated tests

The **same 16 API tests run against all three repositories**: memory, SQLite and Postgres. Identical results from three storage engines is the proof that they follow one interface. Four more tests cover what only real databases add: data surviving an app restart in SQLite and in Postgres, the API and the SQLite file showing the same rows, and Postgres's `CHECK` constraint rejecting an empty title, plus the health check returning 503 when the database is down (53 tests in total).

```bash
pytest                                   # memory and SQLite (no database needed)
# also run them against Postgres, using a separate test database:
TEST_DATABASE_URL=postgresql://tasks:change-me@localhost:5432/tasks_test pytest
```

## Persistence across an app and database restart

**How I checked it:** I created a task, marked it done, stopped the app, restarted the PostgreSQL server, started the app again and listed the tasks. This is the real output:

```text
$ curl -s localhost:8000/tasks
[{"id":1,"title":"Buy milk","done":false},{"id":2,"title":"Finish BE-01 assignment","done":false},{"id":3,"title":"Read about HTTP status codes","done":true}]
$ curl -s -X POST localhost:8000/tasks -H "Content-Type: application/json" -d "{\"title\":\"Survive a restart\"}"
{"id":4,"title":"Survive a restart","done":false}
$ curl -s -X PUT localhost:8000/tasks/4 -H "Content-Type: application/json" -d "{\"done\":true}"
{"id":4,"title":"Survive a restart","done":true}
# stop the app and restart the Postgres server
$ curl -s localhost:8000/tasks
[{"id":1,"title":"Buy milk","done":false},{"id":2,"title":"Finish BE-01 assignment","done":false},{"id":3,"title":"Read about HTTP status codes","done":true},{"id":4,"title":"Survive a restart","done":true}]
$ curl -s localhost:8000/stats
{"total":4,"done":2,"open":2}
```

Task 4 was still there with `done: true`, and `/stats` counted it. I also queried the table directly with `psql`, and it showed the same 4 rows. The data lives in the database, not in the app's memory.

**The same check with Docker Compose:**

```bash
curl -X POST localhost:8000/tasks -H "Content-Type: application/json" -d '{"title":"Survive a restart"}'
docker compose restart app db      # restart both containers
curl localhost:8000/tasks          # the new task is still listed
docker compose down                # removes the containers, keeps the pgdata volume
docker compose up -d
curl localhost:8000/tasks          # still there
```

Only `docker compose down -v` deletes the volume, and with it the data.

## Stretch: a health check that pings the database

`GET /health` runs `SELECT 1` through the repository. Real output with Postgres running, then stopped, then started again:

```text
db up:   {"status":"ok","db":"ok"} [200]
db down: {"status":"error","db":"unreachable"} [503]
db back: {"status":"ok","db":"ok"} [200]
```

A load balancer calls this endpoint every few seconds and stops sending traffic to any copy of the app that answers 503, so users never reach a server whose database is down.

## Stretch: an index with EXPLAIN ANALYZE

`?search=` runs `title ILIKE '%word%'`, which a normal index cannot speed up. I added a trigram index (`pg_trgm`) and measured the query on a table seeded with 200,004 rows: **46.6 ms → 0.165 ms**, from a full scan to an index scan. The full `EXPLAIN ANALYZE` output before and after is in [docs/indexing.md](docs/indexing.md).

## What I learned

- How an HTTP method and a path together define an endpoint, and how CRUD maps onto POST, GET, PUT and DELETE
- Returning one consistent error format (`{"error": "..."}`) and replacing FastAPI's default `422` with `400`
- Why layers matter: once storage sits behind an interface, moving from a list to SQLite to Postgres changes one wiring file
- Running Postgres in Docker with a named volume, and starting app and database together with Docker Compose and a health check
- Keeping secrets in `.env` (gitignored) and sharing the shape of the configuration through `.env.example`
- Reading `EXPLAIN ANALYZE` output to prove that an index is actually used

## Limitations

- There are no migrations yet. Changing the table means editing `init.sql` by hand, and an existing volume does not pick up new columns.
- There is no authentication, so anyone who can reach the server can change the list.
- `/tasks` returns every task at once, with no pagination.
- Redis (the other stretch goal) is not added yet. It comes with caching in Week 5.

## Week 7: an LLM behind the API (`POST /tasks/triage`)

What it does and why is in [JOB-CARD.md](JOB-CARD.md). The model is reached through three environment variables, `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL`, and those three values are the only difference between a model on my laptop and one in a datacentre. That's why no provider is hard-coded anywhere.

### Try it in five seconds

Start the API without a database or a model: `LLM_STUB=1 STORAGE=memory fastapi dev main.py` (in PowerShell, `$env:LLM_STUB="1"; $env:STORAGE="memory"; fastapi dev main.py`).

```bash
# valid -> 200 and the five promised fields
curl -s -X POST http://localhost:8000/tasks/triage -H "Content-Type: application/json" -d '{"text":"finish OOP lab before friday!! super urgent"}'

# broken on purpose -> 400 naming the field, and no model call is spent
curl -s -X POST http://localhost:8000/tasks/triage -H "Content-Type: application/json" -d '{"txt":"oops"}'
```

### Retries: I turned the SDK's off

The `openai` SDK quietly retries twice and waits up to 10 minutes by default. I set `max_retries=0` and `timeout=30.0` on the client, so the only retry policy is mine, in one file ([`app/llm/retry.py`](app/llm/retry.py)). It retries timeouts, lost connections, 429 and 5xx up to 3 times, waiting 1 s, 2 s and 4 s plus jitter, and obeys `Retry-After` when the provider sends it. It never retries 400, 401, 403 or 404.
