"""Evaluate the campus IT assistant on real support scenarios.

Metrics (assignment: accuracy, response time, user satisfaction):
- intent accuracy          Intake Agent picked the right intent
- routing accuracy         the right agents ran in the right order
- escalation accuracy      humans pulled in exactly when they should be
- retrieval hit rate       expected KB document was among retrieved sources
- latency p50 / p95        end-to-end response time
- user satisfaction        thumbs up rate from data/feedback.jsonl (collected in the UI)

Usage:  python -m eval.run_eval            (writes eval/results/report.md and results.csv)
"""
from __future__ import annotations

import csv
import json
import statistics
from datetime import datetime
from pathlib import Path

import yaml

from app import config
from app.graph import run
from mcp_server import backend

HERE = Path(__file__).parent
OUT = HERE / "results"


def _ok(expected, actual) -> bool:
    if expected == "any":
        return True
    if isinstance(expected, list) and not isinstance(actual, list):
        return actual in expected
    return expected == actual


def satisfaction() -> tuple[int, int]:
    if not config.FEEDBACK_LOG.exists():
        return 0, 0
    rows = [json.loads(l) for l in config.FEEDBACK_LOG.read_text().splitlines() if l.strip()]
    return sum(1 for r in rows if r.get("rating") == "up"), len(rows)


def main() -> None:
    backend.reset_state()
    scenarios = yaml.safe_load((HERE / "scenarios.yaml").read_text())
    rows = []
    for s in scenarios:
        out = run(s["message"], netid=s["user"])
        c = out["classification"]
        route = [t.agent for t in out["trace"] if t.agent != "Responder"]
        sources = [src.source for src in out["sources"]]
        row = {
            "id": s["id"], "message": s["message"],
            "intent": c.intent, "intent_ok": _ok(s["intent"], c.intent),
            "route": " > ".join(route), "route_ok": _ok(s["route"], route),
            "escalated": out["escalate"], "escalation_ok": _ok(s["escalate"], out["escalate"]),
            "source_ok": (s["source"] in sources) if s.get("source") else None,
            "latency_ms": out["latency_ms"], "ticket": out.get("ticket_id") or "",
        }
        rows.append(row)
        flag = "PASS" if all(row[k] in (True, None) for k in ("intent_ok", "route_ok", "escalation_ok", "source_ok")) else "FAIL"
        print(f"{flag} {s['id']} {row['latency_ms']:>8.0f}ms  {c.intent:<20} {row['route']}")

    def pct(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return 100 * sum(vals) / len(vals) if vals else 0.0

    lat = sorted(r["latency_ms"] for r in rows)
    p95 = lat[max(0, int(round(0.95 * len(lat))) - 1)]
    up, total = satisfaction()
    passed = sum(1 for r in rows if all(r[k] in (True, None) for k in ("intent_ok", "route_ok", "escalation_ok", "source_ok")))

    OUT.mkdir(exist_ok=True)
    with open(OUT / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    report = [
        f"# Evaluation report ({datetime.now():%Y-%m-%d %H:%M})",
        "",
        f"LLM: `{config.LLM_PROVIDER}` · embeddings: `{config.EMBEDDINGS_PROVIDER}` · tools: `{config.TOOL_MODE}` · scenarios: {len(rows)}",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Scenarios fully passed | {passed}/{len(rows)} |",
        f"| Intent accuracy | {pct('intent_ok'):.0f}% |",
        f"| Routing accuracy | {pct('route_ok'):.0f}% |",
        f"| Escalation accuracy | {pct('escalation_ok'):.0f}% |",
        f"| Retrieval hit rate (expected doc retrieved) | {pct('source_ok'):.0f}% |",
        f"| Latency p50 / p95 | {statistics.median(lat):.0f} ms / {p95:.0f} ms |",
        f"| User satisfaction (thumbs up) | {f'{100*up/total:.0f}% of {total} ratings' if total else 'no ratings yet (collect in the UI)'} |",
        "",
        "## Per-scenario results",
        "",
        "| ID | Message | Intent | Route | Escalated | Pass | Latency |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        ok = all(r[k] in (True, None) for k in ("intent_ok", "route_ok", "escalation_ok", "source_ok"))
        report.append(f"| {r['id']} | {r['message']} | {r['intent']} | {r['route']} | {r['escalated']} | {'✅' if ok else '❌'} | {r['latency_ms']:.0f} ms |")
    (OUT / "report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report[4:13]))
    backend.reset_state()


if __name__ == "__main__":
    main()
