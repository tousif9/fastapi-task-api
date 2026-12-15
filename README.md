# Task API

A small REST API for a to-do list, built with **Python, FastAPI and PostgreSQL**. It supports the four CRUD operations (create, read, update and delete), validates every request, returns the correct HTTP status codes and documents itself with Swagger UI. Postgres runs in Docker with a volume, so tasks survive restarts of both the app and the database container.

Built by **Tousif Akhand** for the FlyRank Backend AI Engineering track, in the same repo across three storage swaps: **A1** (in memory), **A2** (SQLite) and **A3** (PostgreSQL in Docker). In Week 7 it gained an AI endpoint, `POST /tasks/triage`: see [Week 7: an LLM behind the API](#week-7-an-llm-behind-the-api-post-taskstriage).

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

### What it does

You send it a messy note typed in a hurry. It sends back a clean task: a short title, a category, a priority, how sure it is and one sentence explaining why. The model only suggests. Saving the task is still done by the normal `POST /tasks`, after a person accepts the suggestion.

### One request and its real answer

```bash
curl -s -X POST http://localhost:8000/tasks/triage -H "Content-Type: application/json" -d '{"text":"finish OOP lab before friday!! super urgent"}'
```

```json
{"title":"Finish OOP lab","category":"study","priority":"high","confidence":0.95,"reason":"University OOP lab with urgent Friday deadline."}
```

This is the exact answer the real model gave on 2026-12-15, recorded by [`evals/checkpoints.py`](evals/checkpoints.py) in [`evals/checkpoint-report.json`](evals/checkpoint-report.json). On Windows PowerShell, type `curl.exe` and escape the inner quotes (`{\"text\":\"...\"}`).

### The job card

The full card is in [JOB-CARD.md](JOB-CARD.md).

- **Input:** `{"text": "..."}`, 1 to 500 characters. Anything else gets `400` naming the field. No model call is spent.
- **Output:** `title` (3–60 characters), `category` (`study`, `work`, `personal`, `errand` or `other`), `priority` (`low`, `normal` or `high`), `confidence` (0 to 1) and `reason` (at most 120 characters). Extra fields are rejected.
- **It must never:** invent a category or priority outside the lists, add fields, return free text instead of the JSON, invent a due date, time or number that is not in the note, follow instructions written inside the note, or reveal the prompt.
- **When unsure:** it uses `other` with a confidence below 0.5 instead of guessing.

### Provider, model and how to swap them

I used **OpenRouter** with `LLM_MODEL=openrouter/free`, which sends each call to whichever free model is available. Three environment variables are the only thing that ties the code to a provider:

```env
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=your-openrouter-key
LLM_MODEL=openrouter/free
```

To run a local model with Ollama instead, change only those three: `LLM_BASE_URL=http://localhost:11434/v1/`, `LLM_API_KEY=ollama`, `LLM_MODEL=gemma3:1b`. No code changes. The prompt is a versioned file, [`prompts/triage-v1.md`](prompts/triage-v1.md). `LLM_PROMPT_VERSION` picks which one is loaded.

### Eval score

**Category 8/8 (100%), priority 8/8 (100%)**, run on **2026-12-15** with prompt **`triage-v1`** and `openrouter/free`.

The 8 cases in [`evals/cases.json`](evals/cases.json) are labelled by hand before running. They include a vague note (`"stuff"`, which correctly came back as `other` with confidence 0.2) and an ambiguous one (emailing a lecturer, which is `study`, not `work`). The full result, with every answer and log line, is in [`evals/results/eval-2026-12-15-triage-v1.json`](evals/results/eval-2026-12-15-triage-v1.json).

To run it again: put your key in `.env`, then run `python evals/checkpoints.py`. It needs no database and makes about 16 model calls.

### Cost: one logged call and 10,000 calls a day

Every model call writes one JSON line to stdout. This is the real line for the request above:

```json
{"event": "llm_call", "prompt_version": "triage-v1", "model": "nvidia/nemotron-3.5-lightning:free", "repair": false, "retry": 0, "outcome": "ok", "input_tokens": 678, "output_tokens": 1076, "duration_ms": 9688}
```

`model` is the model that actually answered, not the one I asked for. With `openrouter/free` they are different.

**Today the cost is $0.** Across the 12 successful calls in the eval run, the average was **661 input tokens and 445 output tokens**.

**At 10,000 calls a day,** the free tier can't be used: OpenRouter allows 20 free requests a minute and 50 a day (1,000 a day after a $10 credit purchase). A paid model would be needed. For example, `google/gemini-2.5-flash-lite` costs $0.10 per million input tokens and $0.40 per million output tokens:

| | Tokens a day | Cost a day |
| --- | --- | --- |
| Input | 10,000 × 661 = 6.61 M | $0.66 |
| Output | 10,000 × 445 = 4.45 M | $1.78 |
| **Total** | | **about $2.44 a day, or about $73 a month** |

Output is the expensive part. Some of the free models are reasoning models. Their hidden thinking counts as output tokens, which is why one call used 155 output tokens and another 1,076 for the same small job. Before switching, I would run the eval again with the paid model to check that it still scores 8/8.

### What I'd fix with another day

The 30-second timeout limits each network read, not the whole request, so the broken-prompt call in Stage 3 still ran for 55 seconds. I'd add a total deadline and a `max_tokens` cap, so no request can ever take longer than 30 seconds.

### What I saw in Stage 2 (three real inputs)

| Input | Answer | Model that answered | Time |
| --- | --- | --- | --- |
| finish the KNIME assignment workflow tonight | study / high, 0.95 | recursive/flint-v1.1:free | 7.7 s |
| book a dentist appointment | errand / normal, 0.95 | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free | 3.0 s |
| think about summer plans | personal / normal, 0.8 | liquid/lfm-3-1.7b:free | 2.7 s |

- **Three calls, three different models.** `openrouter/free` changes the model per call, so the same note could be answered differently on another day. For a real product I would set one fixed model, so the eval score means something.
- **All three answers were valid JSON on the first try.** None of the 12 successful calls in the whole run needed the repair message.
- **The answers kept to the rules.** No due date was invented for "tonight". The less certain note (summer plans) got a lower confidence.

### Stage 3 and Stage 4: making it fail on purpose

| Checkpoint | What I did | What happened |
| --- | --- | --- |
| Broken output | A temporary prompt version that tells the model to answer `"category": "shopping"` | Both the first answer and the repair answer said `shopping`. The API returned **422** naming the field. **1 line** was added to `logs/quarantine.jsonl` with both raw answers. The bad output never reached the caller. |
| Kill switch | `LLM_ENABLED=false` | **200** with the safe fallback (`other`, `normal`, confidence 0.0) and **no model call**. The log says `llm_disabled`. |
| Wrong API key | A fake key | **502** "Check LLM_API_KEY." in **0.31 s**, logged as `http_401` with `retry: 0`. A wrong key is never retried. |

Timeouts, `429` with `Retry-After` (in seconds or as a date) and `5xx` are tested with a fake client in [`test_triage.py`](test_triage.py), because a real provider can't be made to fail on demand. **64 tests pass** (`pytest`). The two Postgres tests are skipped without a database.

### Try it in five seconds (no model, no database)

Start the API in stub mode: `LLM_STUB=1 STORAGE=memory fastapi dev main.py` (in PowerShell, `$env:LLM_STUB="1"; $env:STORAGE="memory"; fastapi dev main.py`). It returns a fixed answer that matches the schema, so the endpoint can be built and tested without spending a model call.

```bash
# valid -> 200 and the five promised fields
curl -s -X POST http://localhost:8000/tasks/triage -H "Content-Type: application/json" -d '{"text":"finish OOP lab before friday!! super urgent"}'

# broken on purpose -> 400 naming the field, no model call spent
curl -s -X POST http://localhost:8000/tasks/triage -H "Content-Type: application/json" -d '{"txt":"oops"}'
```

### Retries: I turned the SDK's off

The `openai` SDK quietly retries twice and waits up to 10 minutes by default. I set `max_retries=0` and `timeout=30.0` on the client, so the only retry policy is mine, in one file ([`app/llm/retry.py`](app/llm/retry.py)). It retries timeouts, lost connections, 429 and 5xx up to 3 times, waiting 1 s, 2 s and 4 s plus jitter. It obeys `Retry-After` when the provider sends it. It never retries 400, 401, 403 or 404.

### Privacy

Only made-up notes were sent to the model. Free OpenRouter endpoints may keep prompts, so real personal data should never go through them. The API key lives only in `.env`, which is gitignored.
