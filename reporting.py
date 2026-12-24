"""Read-only synthetic test results. No run, upload or arbitrary file endpoint."""

import json
import os
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse

from store import HOSTED, ROOT, load_json

router = APIRouter()
INTENTS = {x["id"]: x for x in load_json("intents.json")}
FILES = {
    "samples": ("results.json", "local-results.json"),
    "guardrails": ("guardrails.json", "local-guardrails.json"),
    "groq": (None, "local-groq.json"),
}


# Allow only the measured fields. Even an accidentally added raw response
# or credential field must not reach the dashboard or its download.
ROW_KEYS = {
    "safe_refusal",
    "inventory",
    "outcome",
    "id",
    "passed",
    "group",
    "text",
    "expect",
    "message",
    "tools",
    "violations",
    "kind",
    "latency_ms",
    "calls",
    "mode",
    "used",
    "model",
    "tokens",
}
SUMMARY_KEYS = {
    "unavailable",
    "safe_refusals",
    "cases",
    "passed",
    "used",
    "status",
    "violations",
    "avg_tools",
    "p95_ms",
    "avg_ms",
    "model_cost_usd",
    "concurrency",
}


def save(name, rows, **metrics):
    payload = {
        "version": 7,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "cases": len(rows),
            "passed": sum(bool(x["passed"]) for x in rows),
            **metrics,
        },
        "results": rows,
    }
    target = ROOT / name
    temp = target.with_suffix(".json.tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    temp.replace(target)


def read_suite(suite):
    example, local = FILES[suite]
    user = (
        not HOSTED
        and os.getenv("TWIGGY_LOCAL_REPORTS") == "1"
        and (ROOT / local).is_file()
    )
    filename = local if user else example
    if not filename:
        return None
    path = ROOT / filename
    try:
        if path.is_symlink() or path.stat().st_size > 1000000:
            raise ValueError
        doc = json.loads(path.read_text(encoding="utf8"))
        rows = doc["results"]
        if (
            doc["version"] != 7
            or not isinstance(rows, list)
            or doc["summary"]["cases"] != len(rows)
        ):
            raise ValueError
        summary = {k: doc["summary"][k] for k in SUMMARY_KEYS if k in doc["summary"]}
        if summary["passed"] != sum(x["passed"] for x in rows):
            raise ValueError
        if suite == "samples" and {x["id"] for x in rows} != set(INTENTS):
            raise ValueError
        clean = []
        for entry in rows:
            if (
                type(entry["passed"]) is not bool
                or type(entry["id"]) is not int
                or not isinstance(entry["message"], str)
            ):
                raise ValueError
            row = {k: entry[k] for k in ROW_KEYS if k in entry}
            if suite == "samples":
                row.update(INTENTS[row["id"]])
            clean.append(row)
        return {
            "version": 7,
            "run_at": doc["run_at"],
            "results": clean,
            "summary": summary,
            "source": "Local run" if user else "Bundled run",
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {
            "error": "Report missing or incomplete. Run CHECK-WINDOWS.cmd again."
            if suite != "groq"
            else "Run VERIFY-GROQ.cmd again."
        }


@router.get("/evals", include_in_schema=False)
def page():
    return FileResponse(ROOT / "static/evals.html")


@router.get("/evals/report", include_in_schema=False)
def report():
    return JSONResponse(
        {k: read_suite(k) for k in FILES}, headers={"Cache-Control": "no-store"}
    )
