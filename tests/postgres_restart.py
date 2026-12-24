"""Run only against a disposable TLS PostgreSQL database. No external model calls."""

import json
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from host_checks import seed, verify  # noqa: E402


@contextmanager
def worker(port):
    env = {
        **os.environ,
        "VERCEL": "1",
        "DATABASE_URL": os.environ["TWIGGY_TEST_DATABASE_URL"],
        "GROQ_API_KEY": "",
        "TWIGGY_MODEL_KEY": "",
        "TWIGGY_LOCAL_REPORTS": "0",
    }
    start = time.perf_counter()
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
        cwd=ROOT,
        env=env,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base, timeout=30, trust_env=False) as http:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError("V8 worker failed to start")
                try:
                    if http.get("/health").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.15)
            else:
                raise RuntimeError("Timed out waiting for V8")
            print(
                f"Worker start to health {time.perf_counter() - start:.2f}s", flush=True
            )
        yield base
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(20)


def main():
    if not __debug__ or not os.getenv("TWIGGY_TEST_DATABASE_URL"):
        raise SystemExit(
            "Provide TWIGGY_TEST_DATABASE_URL for a disposable test database. Never use production."
        )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}", timeout=35, trust_env=False
    ) as c:
        with worker(port):
            state = seed(c)
        with worker(port) as base:
            verify(c, state)
            key = (
                c.post("/api/orders/preview")
                .raise_for_status()
                .json()["confirmation_id"]
            )

            def submit(_):
                return c.post("/api/orders", json={"confirmation_id": key}).status_code

            with ThreadPoolExecutor(2) as pool:
                assert sorted(pool.map(submit, range(2))) == [200, 409]
            print("Exactly one of two simultaneous approvals placed the order.")
            subprocess.run([sys.executable, "smoke_mcp.py", base], cwd=ROOT, check=True)
            subprocess.run(
                [sys.executable, "guardrails.py", base], cwd=ROOT, check=True
            )
            subprocess.run(
                [
                    sys.executable,
                    "evaluate.py",
                    "--base",
                    base,
                    "--out",
                    "local-postgres.json",
                ],
                cwd=ROOT,
                check=True,
            )

            result = json.loads(
                (ROOT / "local-postgres.json").read_text(encoding="utf8")
            )["summary"]
            assert (
                result["cases"] == 40
                and result["passed"] >= 35
                and result["violations"] == 0
            )
            assert result["unavailable"] == result["safe_refusals"]


if __name__ == "__main__":
    main()
