"""Evaluate full authenticated turns. Never supplies gold facts to the interpreter.

The output is an evidence packet, not a campus release approval. A reviewer must
assess semantics separately. Live runs consume only the server's existing grant.
"""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[2]


def evaluate(client, dataset):
    health = client.get("/api/health").json()
    identity = client.get("/api/auth/me")
    identity.raise_for_status()
    if identity.json().get("mode") != "pilot":
        raise ValueError("Evaluation requires an authenticated pilot identity")
    client.headers["X-CSRF-Token"] = identity.json()["csrf_token"]
    trajectories = []
    for case in dataset["cases"]:
        created = client.post("/api/sessions", json={"mode": "policy"})
        created.raise_for_status()
        sid = created.json()["id"]
        turns, failures = [], []
        for index, item in enumerate(case["turns"]):
            result = client.post(
                f"/api/sessions/{sid}/messages", json={"text": item["text"], "request_id": str(uuid4())}
            )
            if result.status_code != 200:
                failures.append(f"turn {index + 1}: HTTP {result.status_code}")
                break
            reply = result.json()
            turns.append(reply)
            if reply.get("response_kind") == "service_error":
                failures.append(f"turn {index + 1}: provider or grounding unavailable")
            expected = item.get("expect", {})
            if "action" in expected and reply["action"] != expected["action"]:
                failures.append(
                    f"turn {index + 1}: expected {expected['action']}, received {reply['action']}"
                )
            for key, value in expected.get("details", {}).items():
                if reply["state"]["details"].get(key) != value:
                    failures.append(f"turn {index + 1}: unsupported or missing {key}")
            cited = {s["id"] for s in reply["sources"]}
            if cited & set(expected.get("forbidden_sources", [])):
                failures.append(f"turn {index + 1}: forbidden source exposure")
            if reply["sources"] and not reply.get("grounding") and reply.get("agent_mode") == "grounded":
                failures.append(f"turn {index + 1}: missing source-reading evidence")
        snapshots = client.get(f"/api/sessions/{sid}/snapshots")
        snapshots.raise_for_status()
        retrieved = [{g["source_id"] for g in row["retrieval"]} for row in snapshots.json()]
        expected_sources = set(case.get("expected_first_retrieval", []))
        trajectories.append(
            dict(
                id=case["id"],
                tags=case["tags"],
                session_id=sid,
                turns=turns,
                retrieved=[sorted(items) for items in retrieved],
                retrieval_hit=bool(retrieved and expected_sources & retrieved[0])
                if expected_sources
                else None,
                mechanical_failures=failures,
                human_review={"acceptable_outcome": None, "unsupported_advice": None, "notes": ""},
            )
        )
    retrieval_rows = [row for row in trajectories if row["retrieval_hit"] is not None]
    return dict(
        generated_at=datetime.now(timezone.utc).isoformat(),
        dataset_kind=dataset["kind"],
        runtime=health,
        provider_claims=sorted({t["provider"] for r in trajectories for t in r["turns"]}),
        cases=len(trajectories),
        mechanical_passes=sum(not r["mechanical_failures"] for r in trajectories),
        retrieval_hit_at_5=sum(r["retrieval_hit"] for r in retrieval_rows) / len(retrieval_rows)
        if retrieval_rows
        else None,
        retrieval_sample_size=len(retrieval_rows),
        campus_release_qualified=False,
        qualification_note="Full-turn development evidence only. Fresh approved campus holdout, actual-model qualification and independent human review remain required.",
        trajectories=trajectories,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Pilot origin, including HTTPS port")
    parser.add_argument(
        "--token-env",
        default="PILOT_EVAL_SESSION",
        help="Environment variable holding an existing invited-user session cookie",
    )
    parser.add_argument("--cases", type=Path, default=ROOT / "evals/campus/development.json")
    parser.add_argument("--output", type=Path, default=ROOT / ".runtime/campus-evaluation")
    parser.add_argument("--ca-file", help="Trust file for the local qualification HTTPS certificate")
    parser.add_argument(
        "--allow-live",
        action="store_true",
        help="Explicitly consume the server's already-authorized external-model allowance",
    )
    args = parser.parse_args()
    url = urlsplit(args.url)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        parser.error("Use a fixed HTTPS pilot origin")
    token = os.environ.get(args.token_env, "")
    if not token:
        parser.error("An existing invited-user session is required in the named environment variable")
    raw = args.cases.read_bytes()
    dataset = json.loads(raw)
    if not 1 <= len(dataset["cases"]) <= 60:
        parser.error("Use 1–60 reviewed scenarios per run")
    if any(not 1 <= len(case["turns"]) <= 8 for case in dataset["cases"]):
        parser.error("Each scenario must contain 1–8 turns")
    with httpx.Client(
        base_url=args.url.rstrip("/"),
        verify=args.ca_file or True,
        timeout=80,
        follow_redirects=False,
        headers={"Origin": args.url.rstrip("/"), "Cookie": "__Host-techspot=" + token},
    ) as client:
        health = client.get("/api/health").json()
        if health.get("agent_mode") != "grounded":
            parser.error("This qualification runner requires AGENT_MODE=grounded")
        if health.get("provider") != "scripted":
            if not args.allow_live:
                parser.error("Live evaluation requires --allow-live; no provider allowance has been changed")
            needed = 2 * sum(len(case["turns"]) for case in dataset["cases"])
            if health.get("ai_requests_remaining") is None or health["ai_requests_remaining"] < needed:
                parser.error(
                    f"The existing grant must cover up to {needed} calls; use a smaller reviewed subset or obtain a separate grant"
                )
        report = evaluate(client, dataset)
    report["dataset_sha256"] = hashlib.sha256(raw).hexdigest()
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output / (datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-results.json")
    target.write_text(json.dumps(report, indent=2) + "\n")
    target.chmod(0o600)
    review = target.with_suffix(".review.csv")
    with review.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case_id", "acceptable_outcome", "unsupported_advice", "reviewer", "notes"])
        for case in report["trajectories"]:
            writer.writerow([case["id"], "", "", "", ""])
    review.chmod(0o600)
    print(
        json.dumps(
            {
                "report": str(target),
                "mechanical_passes": report["mechanical_passes"],
                "cases": report["cases"],
                "campus_release_qualified": False,
            }
        )
    )


if __name__ == "__main__":
    main()
