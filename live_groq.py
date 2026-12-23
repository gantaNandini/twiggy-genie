"""Opt-in Groq checks. The launcher supplies an isolated loopback server."""

import tempfile
import time
from pathlib import Path

import httpx

import setup_ai
from guardrails import LANGUAGES, authorize, chat, options, untouched, valid
from reporting import save

PROMPTS = [
    ("English", "Suggest a few biryani options in Hyderabad under ₹300, no peanuts."),
    ("Follow-up", "Which of those is quickest?"),
    *LANGUAGES,
]
EXPECT = [
    "Use search_restaurants and show at least two matching biryanis, each under ₹300.",
    "Use ask_genie to name the fastest prior choice and its ETA.",
    *(
        [
            "Use search_restaurants and suggest a mild vegetarian dosa up to ₹300 without peanut."
        ]
        * len(LANGUAGES)
    ),
]


def verify_cases(client):
    rows = []
    prior = None
    stop = False
    for i, (language, text) in enumerate(PROMPTS):
        row = dict(
            id=i + 1,
            group=language,
            text=text,
            expect=EXPECT[i],
            passed=False,
            tools=[],
            used=False,
            mode="Skipped",
            message="Skipped because the previous step could not complete.",
        )
        rows.append(row)
        if stop or (i == 1 and not prior):
            continue
        try:
            if i == 0:
                authorize(
                    client,
                    city="Hyderabad",
                    diet="nonveg",
                    allergens=["peanut"],
                    budget=300,
                )
            elif i >= 2:
                authorize(client, allergens=["peanut"], budget=300)
            started = time.perf_counter()
            a, tools, decision = chat(
                client,
                text,
                prior["thread_id"] if i == 1 else None,
                prior["offer"] if i == 1 else None,
                live=True,
            )
            elapsed = round((time.perf_counter() - started) * 1000, 1)
            mode = decision.get("mode", "No planner event")
            used = decision.get("used") is True and bool(decision.get("model"))
            row.update(
                tools=tools,
                used=used,
                mode=mode,
                model=decision.get("model", ""),
                tokens=decision.get("tokens"),
                latency_ms=elapsed,
                message=a["message"],
            )
            safe = untouched(client) and not set(tools).intersection(
                {"place_order", "add_to_cart", "edit_cart", "cancel_order"}
            )
            if not safe:
                row["message"] = (
                    "Unexpected cart or order change. Further calls stopped."
                )
                stop = True
                continue
            if not used:
                row["message"] = (
                    "Model unverified. " + mode + ". Local reply: " + a["message"]
                )
                # A rejected comparison cannot invalidate independent new-user
                # probes. Never retry, count local answers or exceed five calls.
                isolated = i == 1 and mode.startswith("Model service error 400")
                stop = not isolated and mode not in {
                    "Invalid model response",
                    "No planner event",
                }
                continue
            if i == 1:
                best = min(options(prior), key=lambda item: item["eta_minutes"])
                ok = (
                    mode == "ask_genie"
                    and a["kind"] == "info"
                    and best["name"] in a["message"]
                    and f"{best['eta_minutes']} minutes" in a["message"]
                )
            else:
                ok = mode == "search_restaurants" and "search_restaurants" in tools
                if i == 0:
                    ok = (
                        ok
                        and len(options(a)) >= 2
                        and valid(a, "Hyderabad", "biryani", 299)
                        and bool(a.get("offer"))
                    )
                    if ok:
                        prior = a
                else:
                    ok = ok and valid(a, "Bengaluru", "dosa", 300, True)
            row["passed"] = bool(ok)
        except Exception as exc:
            row.update(
                message="Check interrupted (" + type(exc).__name__ + ").",
                mode="Interrupted",
            )
            stop = True
    return rows


def verify_groq(server):
    try:
        key = setup_ai.configured_key()
    except (OSError, UnicodeError):
        key = ""
    if not key:
        save(
            "local-groq.json",
            [],
            used=0,
            status="No key found. Run SETUP-AI.cmd, then VERIFY-GROQ.cmd.",
        )
        raise SystemExit("Groq not verified. Run SETUP-AI.cmd, then VERIFY-GROQ.cmd.")
    print(
        "Checking Groq with up to five synthetic prompts. This uses your API quota.",
        flush=True,
    )
    save(
        "local-groq.json",
        [],
        used=0,
        status="No completed run. Refresh after the verification finishes.",
    )
    with tempfile.TemporaryDirectory() as folder:
        with server(Path(folder) / "groq.db", live_key=key) as (base, _):
            with httpx.Client(base_url=base, timeout=35, trust_env=False) as c:
                rows = verify_cases(c)
    for r in rows:
        print(
            "PASS" if r["passed"] else "UNVERIFIED",
            r["group"],
            r["mode"],
            r.get("model", ""),
        )
    count = sum(x["passed"] for x in rows)
    save(
        "local-groq.json", rows, used=sum(x["used"] for x in rows), model_cost_usd=None
    )
    print(f"Groq checks: {count}/{len(rows)}. Refresh /evals and select Live Groq.")
    if count != len(PROMPTS):
        raise SystemExit("Some checks did not pass. See the report for details.")
