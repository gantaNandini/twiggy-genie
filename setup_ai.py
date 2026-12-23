"""Interactive, local-only Groq setup. No web API ever accepts an API key."""

import asyncio
import getpass
import os
import re
import sys
import tempfile
from pathlib import Path


def key_path():
    # Keep local credentials outside the repository and any project archive.
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "TwiggyGenie" / "v4-groq.dpapi"
    return Path.home() / ".config" / "twiggy-genie" / "groq-v4.key"


def protect(data, *, decrypt=False):
    if sys.platform != "win32":
        return data
    import ctypes as ct
    from ctypes import wintypes

    class Blob(ct.Structure):
        _fields_ = [("length", wintypes.DWORD), ("data", ct.c_void_p)]

    buffer = ct.create_string_buffer(data)
    source = Blob(len(data), ct.addressof(buffer))
    result = Blob()
    dll = ct.WinDLL("crypt32", use_last_error=True)
    fn = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    fn.argtypes = [
        ct.POINTER(Blob),
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        wintypes.DWORD,
        ct.POINTER(Blob),
    ]
    fn.restype = wintypes.BOOL
    # UI_FORBIDDEN, current Windows user scope.
    if not fn(ct.byref(source), None, None, None, None, 1, ct.byref(result)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(result.data, result.length)
    finally:
        free = ct.windll.kernel32.LocalFree
        free.argtypes = [ct.c_void_p]
        free.restype = ct.c_void_p
        free(result.data)


def load_key():
    path = key_path()
    if not path.is_file():
        return ""
    return protect(path.read_bytes(), decrypt=True).decode("ascii")


def save_key(value):
    path = key_path()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    blob = protect(value.encode("ascii"))
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".setup-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(blob)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def ask():
    if sys.platform == "win32":
        try:
            from tkinter import Tk, simpledialog

            root = Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            try:
                return (
                    simpledialog.askstring(
                        "Twiggy Genie | Groq setup",
                        "Paste your Groq API key here (Ctrl+V).\nOnly Groq will receive the key.\nIt is saved for your Windows user after verification.",
                        show="*",
                        parent=root,
                    )
                    or ""
                ).strip()
            finally:
                root.destroy()
        except (ImportError, RuntimeError):
            pass
        except Exception as exc:
            if exc.__class__.__name__ != "TclError":
                raise
    if not sys.stdin.isatty():
        sys.exit("Open setup directly from an interactive terminal.")
    return getpass.getpass(
        "Paste the Groq API key (hidden), then press Enter: "
    ).strip()


def verify_key(key):
    import planner

    model = os.getenv("GROQ_MODEL") or planner.DEFAULT_MODEL
    print("Checking Groq with one sample food request...", flush=True)
    decision = asyncio.run(
        planner.propose(
            "Use search_restaurants. Find a mild vegetarian dosa under 350 rupees, no peanuts.",
            credentials=(planner.BASE, model, key),
        )
    )
    if not isinstance(decision.value, planner.Search):
        reason = (
            decision.mode if decision.value is None else "No search tool call received"
        )
        sys.exit(
            "Groq verification failed. "
            + reason
            + ". Check your free plan, key or connection. No new key was saved."
        )
    print(
        "GROQ VERIFIED | "
        + model
        + " | search_restaurants"
        + (f" | {decision.tokens} tokens" if decision.tokens is not None else "")
    )


def setup():
    print("Create a key at https://console.groq.com/keys on the Free plan.")
    print("Keep it private. Do not put it in chat, the project or GitHub.")
    print("This checks one API request and saves the key outside the project.")
    key = ask()
    if not key:
        sys.exit("Setup cancelled. No changes made.")
    if not re.fullmatch(r"gsk_[A-Za-z0-9_-]{16,240}", key):
        sys.exit(
            "Expected a Groq key beginning with gsk_. Check your copy and try again."
        )
    verify_key(key)
    save_key(key)
    if (
        os.getenv("GROQ_API_KEY", "").strip()
        and os.getenv("GROQ_API_KEY").strip() != key
    ):
        print(
            "A different GROQ_API_KEY in the environment or .env takes priority. Remove it to use the saved key."
        )
    print(
        "Saved for this computer. Starting Twiggy Genie. Switch on Groq AI above the message box."
    )


def configured_key():
    """One precedence order for launch, provider diagnostics and live tests."""
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).with_name(".env"))
    return os.getenv("GROQ_API_KEY", "").strip() or load_key()


def check():
    key = configured_key()
    if not key:
        sys.exit("Run SETUP-AI.cmd first.")
    verify_key(key)
