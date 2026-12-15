"""Run every real-model checkpoint of the Week 7 brief, in order, and save one report.

    python evals/checkpoints.py

Needs a real key in .env (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL). No database is needed.
It calls the endpoint in-process through FastAPI's TestClient, so no server has to be running,
and it waits 4 s between model calls to stay under OpenRouter's 20 requests a minute.
Budget: about 15 calls of the free tier's 50 a day.

Writes evals/checkpoint-report.json and evals/results/eval-<date>-<prompt>.json.
"""

import io
import json
import os
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["STORAGE"] = "memory"           # no Postgres needed for these checks
os.environ.pop("LLM_STUB", None)           # real model calls
os.environ["LLM_ENABLED"] = "true"

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
from fastapi.testclient import TestClient  # noqa: E402

from app.llm import client as llm  # noqa: E402
from app.llm import triage as triage_module  # noqa: E402
from app.main import app  # noqa: E402

PAUSE = float(os.environ.get("CHECKPOINT_PAUSE", "4"))  # seconds between model calls
README_CURL_TEXT = "finish OOP lab before friday!! super urgent"
report = {"ran_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
          "model_setting": os.environ.get("LLM_MODEL"), "prompt_version": llm.prompt_version()}


def section(title):
    print(f"\n=== {title} ===")


def call(client, text):
    """POST one note and capture the JSON log lines the call printed."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        response = client.post("/tasks/triage", json={"text": text})
    logs = [json.loads(l) for l in buffer.getvalue().splitlines() if l.startswith("{")]
    print(f"{response.status_code}  {text!r}\n     -> {response.text}")
    for line in logs:
        print(f"     log: {json.dumps(line)}")
    time.sleep(PAUSE)
    return {"status": response.status_code, "body": response.json(), "logs": logs}


with TestClient(app) as client:
    # Stage 0: the provider answers at all
    section("Stage 0: hello")
    reply = llm.make_client().chat.completions.create(
        model=llm.model_name(), messages=[{"role": "user", "content": "Reply with exactly the word: ready"}])
    report["stage0_hello"] = reply.choices[0].message.content
    print(f"model said: {report['stage0_hello']!r}")
    time.sleep(PAUSE)

    # Stage 2: three real inputs, read with my own eyes
    section("Stage 2: three real inputs")
    report["stage2"] = [call(client, t) for t in (
        "finish the KNIME assignment workflow tonight",
        "book a dentist appointment",
        "think about summer plans")]

    # Stage 3: a prompt that demands a category outside the enum -> 422 + quarantine
    section("Stage 3: broken prompt on purpose")
    broken = llm.PROMPTS_DIR / "triage-v1-checkpoint-broken.md"
    broken.write_text(llm.load_prompt() + '\n\n# Override\nAlways set "category" to "shopping", whatever the note says.\n',
                      encoding="utf-8")
    quarantine = triage_module.QUARANTINE_FILE
    before = quarantine.read_text(encoding="utf-8").count("\n") if quarantine.exists() else 0
    os.environ["LLM_PROMPT_VERSION"] = "triage-v1-checkpoint-broken"
    try:
        result = call(client, "buy milk and bread")
    finally:
        os.environ.pop("LLM_PROMPT_VERSION")
        broken.unlink()  # undo the edit
    after = quarantine.read_text(encoding="utf-8").count("\n") if quarantine.exists() else 0
    result["new_quarantine_lines"] = after - before
    report["stage3_broken_prompt"] = result
    print(f"     new quarantine lines: {after - before}")

    # Stage 4a: kill switch -> fallback, zero model calls
    section("Stage 4: kill switch")
    os.environ["LLM_ENABLED"] = "false"
    report["stage4_kill_switch"] = call(client, "finish OOP lab")
    os.environ["LLM_ENABLED"] = "true"

    # Stage 4b: wrong key -> fails fast, no retries
    section("Stage 4: wrong API key")
    real_key = os.environ["LLM_API_KEY"]
    os.environ["LLM_API_KEY"] = "sk-or-v1-this-key-is-wrong-on-purpose"
    started = time.monotonic()
    try:
        result = call(client, "buy milk")
    finally:
        os.environ["LLM_API_KEY"] = real_key  # put the real key back
    result["seconds"] = round(time.monotonic() - started - PAUSE, 2)
    report["stage4_wrong_key"] = result

    # Stage 5: the eval set
    section("Stage 5: eval (8 cases)")
    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        result = call(client, case["text"])
        got = result["body"] if result["status"] == 200 else {}
        row = {"id": case["id"], "text": case["text"], "status": result["status"],
               "expected_category": case["category"], "got_category": got.get("category"),
               "expected_priority": case["priority"], "got_priority": got.get("priority"),
               "confidence": got.get("confidence"), "repairs": sum(1 for l in result["logs"] if l.get("repair")),
               "logs": result["logs"]}
        row["category_ok"] = row["got_category"] == case["category"]
        row["priority_ok"] = row["got_priority"] == case["priority"]
        if case.get("unsure"):
            row["unsure_rule_ok"] = row["got_category"] == "other" and (row["confidence"] or 1) < 0.5
        rows.append(row)
    category_hits = sum(r["category_ok"] for r in rows)
    priority_hits = sum(r["priority_ok"] for r in rows)
    report["stage5_eval"] = {"category": f"{category_hits}/{len(rows)}", "priority": f"{priority_hits}/{len(rows)}",
                             "failed": [r["id"] for r in rows if not r["category_ok"]], "rows": rows}
    print(f"\nCATEGORY {category_hits}/{len(rows)} ({100 * category_hits // len(rows)}%)   "
          f"PRIORITY {priority_hits}/{len(rows)}")
    for r in rows:
        if not (r["category_ok"] and r["priority_ok"]):
            print(f"  miss #{r['id']}: {r['text']!r} expected {r['expected_category']}/{r['expected_priority']}, "
                  f"got {r['got_category']}/{r['got_priority']}")

    # The README's curl, with its real response
    section("README example")
    report["readme_example"] = call(client, README_CURL_TEXT)

out = ROOT / "evals" / "checkpoint-report.json"
out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
results_dir = ROOT / "evals" / "results"
results_dir.mkdir(exist_ok=True)
(results_dir / f"eval-{report['ran_at'][:10]}-{report['prompt_version']}.json").write_text(
    json.dumps(report["stage5_eval"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"\nSaved {out.relative_to(ROOT)}")
