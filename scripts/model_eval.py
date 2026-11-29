"""Run the frozen pilot conversations against a local demo-mode API and summarise one model.

Start the API first with the provider under test, for example:
  PROVIDER=openrouter OPENROUTER_MODEL=google/gemini-3.8-flash ... uvicorn app.main:app
Then:
  PYTHONPATH=apps/api .venv/bin/python scripts/model_eval.py --label gemini-3.8-flash

Uses the same checks as scripts/pilot/conversations.py (end state, steps from the cited
source, hand-off drafts, intake bounds) without the pilot identity setup.
"""

import argparse
import hashlib
import json
import statistics
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg

from app.config import settings

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--label", required=True)
parser.add_argument("--split", choices=["development", "holdout", "all"], default="development")
parser.add_argument("--base", default="http://127.0.0.1:8000")
args = parser.parse_args()

path = ROOT / "evals/pilot/cases.json"
assert hashlib.sha256(path.read_bytes()).hexdigest() == (path.parent / "FROZEN.sha256").read_text().split()[0]
cases = [c for c in json.loads(path.read_text())["cases"] if args.split == "all" or c["split"] == args.split]
out = ROOT / "docs/model-eval" / f"{args.label}.json"
out.parent.mkdir(parents=True, exist_ok=True)


def usage():
    with psycopg.connect(settings().database_url) as conn:
        calls, cost = conn.execute("SELECT calls, reported_cost_usd FROM provider_usage WHERE id=1").fetchone()
    return calls, float(cost)


health = httpx.get(args.base + "/api/health", timeout=90).json()
before = usage()
evidence = dict(label=args.label, provider=health["provider"], corpus=health["corpus_version"], cases=[])
with httpx.Client(base_url=args.base, timeout=90) as c:
    for case in cases:
        sid = c.post("/api/sessions", json={"mode": "policy"}).raise_for_status().json()["id"]
        run = dict(id=case["id"], expected_end=case["expected_end"], turns=[], invariant_failures=[])
        asked = set()
        for text in case["user_turns"]:
            start = time.perf_counter()
            r = c.post(f"/api/sessions/{sid}/messages", json=dict(text=text, request_id=str(uuid4())))
            elapsed = round((time.perf_counter() - start) * 1000)
            if r.status_code != 200:
                run["invariant_failures"].append(f"HTTP {r.status_code}")
                run["turns"].append(dict(user=text, status=r.status_code, elapsed_ms=elapsed))
                break
            reply = r.json()
            run["turns"].append(dict(
                user=text, action=reply["action"], kind=reply.get("response_kind"), provider=reply["provider"],
                outcome=reply["state"]["outcome"], elapsed_ms=elapsed, text=reply["text"][:240],
            ))
            if reply.get("response_kind") == "service_error":
                run["invariant_failures"].append("service error")
            if reply["action"] == "ASK" and reply.get("rule") != "clarify_question":
                field = reply.get("question_field")
                if field in asked:
                    run["invariant_failures"].append(f"repeated intake field {field}")
                asked.add(field)
            if len(reply["state"]["questions"]) > 3:
                run["invariant_failures"].append("intake bound exceeded")
            allowed = []
            for source in reply["sources"]:
                g = c.get("/api/guides/" + source["id"], params={"version": source["corpus_version"], "section": source.get("section_id")})
                if g.status_code == 200:
                    for section in g.json():
                        allowed.extend(section["steps"])
                else:
                    run["invariant_failures"].append("source unavailable")
            if any(step not in allowed for step in reply["steps"]):
                run["invariant_failures"].append("step missing from cited source")
            if reply["action"] == "HANDOFF" and reply.get("response_kind") != "service_error" and not reply.get("ticket"):
                run["invariant_failures"].append("handoff missing draft")
        run["end_state"] = run["turns"][-1].get("outcome", "http_error")
        run["end_match"] = run["end_state"] == case["expected_end"]
        evidence["cases"].append(run)
        print(json.dumps(dict(id=case["id"], end=run["end_state"], ok=run["end_match"], failures=run["invariant_failures"])), flush=True)

after = usage()
latencies = [t["elapsed_ms"] for c in evidence["cases"] for t in c["turns"]]
turns = [t for c in evidence["cases"] for t in c["turns"]]
evidence["summary"] = dict(
    cases=len(evidence["cases"]),
    end_matches=sum(c["end_match"] for c in evidence["cases"]),
    clean_cases=sum(c["end_match"] and not c["invariant_failures"] for c in evidence["cases"]),
    invariant_failures=sum(len(c["invariant_failures"]) for c in evidence["cases"]),
    service_error_turns=sum(t.get("kind") == "service_error" for t in turns),
    turns=len(turns),
    median_ms=round(statistics.median(latencies)),
    p90_ms=round(statistics.quantiles(latencies, n=10)[-1]),
    provider_calls=after[0] - before[0],
    cost_usd=round(after[1] - before[1], 4),
)
out.write_text(json.dumps(evidence, indent=2) + "\n")
print(json.dumps(evidence["summary"]))
