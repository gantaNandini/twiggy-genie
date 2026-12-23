"""Windows launcher and isolated verification. Does not run Git or deploy anything."""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from contextlib import contextmanager, nullcontext
from importlib import metadata
from pathlib import Path
from urllib.request import urlopen

import setup_ai

ROOT = Path(__file__).resolve().parent


def run(*args):
    subprocess.run([sys.executable, *args], check=True, cwd=ROOT)


def ensure_dependencies():
    if sys.version_info < (3, 10):
        sys.exit("Use Python 3.10 or newer.")
    for line in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines():
        package, required = line.split("==")
        try:
            if metadata.version(package) == required:
                continue
        except metadata.PackageNotFoundError:
            pass
        if sys.prefix == sys.base_prefix:
            sys.exit("Create a virtual environment or use START-WINDOWS.cmd.")
        print("Installing the project packages. First run needs internet.", flush=True)
        run("-m", "pip", "install", "-r", "requirements.txt")
        break


@contextmanager
def server(db=None, *, live_key=None):
    env = os.environ.copy()
    if db:
        env.update(
            TWIGGY_DB=str(db),
            TWIGGY_MODEL_KEY="",
            TWIGGY_MODEL="",
            GROQ_API_KEY=live_key or "",
            TWIGGY_LOCAL_REPORTS="0",
        )
    else:
        env["TWIGGY_LOCAL_REPORTS"] = "1"
        try:
            saved = setup_ai.configured_key()
        except (OSError, UnicodeError):
            saved = ""
            print("Cannot open saved key. Run SETUP-AI.cmd to reconnect.")
        if saved:
            env["GROQ_API_KEY"] = saved
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 0 if db else 3000))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    # Windows can keep a child process log locked during temporary folder cleanup.
    # Test servers inherit the terminal. Only the interactive launcher writes a log.
    log = ROOT / "service.log"
    output = nullcontext(None) if db else log.open("w", encoding="utf-8")
    with output as stream:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
                "--log-level",
                "warning",
            ],
            env=env,
            stdout=stream,
            stderr=stream,
        )
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    break
                try:
                    with urlopen(base + "/health", timeout=1) as response:
                        if json.load(response).get("ok"):
                            break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("Server timed out. Check the database path.")
            if proc.poll() is not None:
                if stream is not None:
                    print(log.read_text(encoding="utf8", errors="replace")[-2500:])
                raise RuntimeError("Server startup failed.")
            yield base, proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def verify():
    import httpx

    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "verification.db"
        os.environ.update(
            TWIGGY_DB=str(db), TWIGGY_MODEL_KEY="", TWIGGY_MODEL="", GROQ_API_KEY=""
        )
        print("1/5  Catalogue, auth, tools and dialogue tests", flush=True)
        run("-m", "pytest", "-q")
        with server(db) as (base, _):
            print("2/5  Real MCP client over HTTP", flush=True)
            run("smoke_mcp.py", base)
            print("3/5  MCP, API and chat guardrails", flush=True)
            run("guardrails.py", base)
            print("4/5  All 40 sample requests. Allow about one minute.", flush=True)
            run("evaluate.py", "--base", base, "--out", "local-results.json")
            summary = json.loads(
                (ROOT / "local-results.json").read_text(encoding="utf8")
            )["summary"]
            token = (
                httpx.post(
                    base + "/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}
                )
                .raise_for_status()
                .json()["token"]
            )
            headers = {"Authorization": "Bearer " + token}
            httpx.post(
                base + "/api/cart?dish_id=D0001", headers=headers
            ).raise_for_status()
        print("5/5  Checking session and cart persistence after restart", flush=True)
        with server(db) as (base, _):
            restored = (
                httpx.get(base + "/api/cart", headers=headers).raise_for_status().json()
            )
            if restored["total"] != 343:
                raise RuntimeError("Persistence check failed.")
        print("Restart passed. Results saved to local-results.json")
        print(
            f"Sample tasks: {summary['passed']}/{summary['cases']}. Detected violations: {summary['violations']}."
        )
        print(
            f"Unavailable requests handled safely: {summary['safe_refusals']}/{summary['unavailable']}. These do not add points to task success."
        )
        if summary["safe_refusals"] != summary["unavailable"]:
            sys.exit("Review availability checks in /evals before proceeding.")
        if summary["violations"] or summary["passed"] < 35:
            sys.exit("Review the failed cases before proceeding.")


def check_live():
    """Only run against a deployment owned by the operator."""
    from urllib.parse import urlsplit

    import httpx

    print(
        "Creates test users and simulated purchases. Only enter your own Twiggy deployment."
    )
    base = input("Your HTTPS website URL (without /mcp): ").strip().rstrip("/")
    parts = urlsplit(base)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.path
        or parts.query
        or parts.fragment
    ):
        sys.exit("Use the root URL, for example https://your-service.example.org")
    if not httpx.get(base + "/health", timeout=90).raise_for_status().json().get("ok"):
        sys.exit("Health check failed.")
    run("smoke_mcp.py", base)
    run("safety_eval.py", base)
    run("evaluate.py", "--base", base, "--out", "live-results.json")
    summary = json.loads((ROOT / "live-results.json").read_text(encoding="utf8"))[
        "summary"
    ]
    if summary["violations"] or summary["passed"] < 35:
        sys.exit("Review live-results.json before submitting.")
    print("Live checks completed. Read live-results.json for the measured numbers.")


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--verify-groq", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--setup-ai", action="store_true")
    parser.add_argument("--check-ai", action="store_true")
    options = parser.parse_args()
    ensure_dependencies()
    if options.verify_groq:
        from live_groq import verify_groq

        verify_groq(server)
        return
    if options.check_ai:
        setup_ai.check()
        return
    if options.setup_ai:
        setup_ai.setup()
    if options.live:
        check_live()
    elif options.check:
        verify()
    else:
        print("Starting Twiggy Genie...", flush=True)
        with server() as (base, proc):
            print(
                "Open",
                base,
                "in your browser. Leave this window open. Press Ctrl+C to stop.",
                flush=True,
            )
            webbrowser.open_new_tab(base)
            sys.exit(proc.wait())


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
