"""Server-selected screens and cookie transport for the same account sessions."""

import secrets

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from store import HOSTED, ROOT, authenticate, db, digest

COOKIE = "twiggy_session"
HEADER = "x-twiggy-web"
PAGES = ROOT / "pages"


def tag(raw):
    # A page-specific header binds requests to the current cookie, including
    # when another account signs in from a different tab.
    return digest("web:" + raw)[:32]


def identity(owner):
    if not owner:
        return None
    with db() as c:
        return c.execute(
            """SELECT email, (email IS NULL OR EXISTS(
           SELECT 1 FROM account_setup WHERE owner=users.id)) AS ready
           FROM users WHERE id=?""",
            (owner,),
        ).fetchone()


def home(request: Request):
    raw = request.cookies.get(COOKIE, "")
    row = identity(authenticate("Bearer " + raw)) if raw else None
    registered = row and row["email"]
    page = ("app" if row["ready"] else "onboard") if registered else "access"
    html = (PAGES / (page + ".html")).read_text(encoding="utf-8")
    response = HTMLResponse(
        html.replace("__SESSION_TAG__", tag(raw) if registered else "start"),
        headers={"Cache-Control": "private, no-store", "Vary": "Cookie"},
    )
    if raw and not registered:
        response.delete_cookie(COOKIE)
    return response


def signed_in(request, issued):
    # API/SDK callers continue receiving bearer tokens. The website only
    # receives an HttpOnly cookie. Browser JavaScript never receives the token.
    if request.headers.get(HEADER) != "start":
        return issued
    response = JSONResponse({"ok": True})
    response.set_cookie(
        COOKIE,
        issued["token"],
        httponly=True,
        secure=HOSTED or request.url.scheme == "https",
        samesite="lax",
        max_age=86400,
        path="/",
    )
    return response


def browser_token(request):
    raw = request.cookies.get(COOKIE, "")
    provided = request.headers.get(HEADER, "")
    if raw and provided.isascii() and secrets.compare_digest(provided, tag(raw)):
        return raw
    return ""
