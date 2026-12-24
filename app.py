"""ASGI entry point. The API and MCP share one bearer-authentication boundary."""

import asyncio
import json
import secrets
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.datastructures import Headers

import commerce
import delivery
import dish_search
import genie
import group
import history
import meal
import planner
import reporting
import taste
import web_session as web
from security import Boundary, RateWindow
from store import (
    HOSTED,
    ROOT,
    Diet,
    Profile,
    Rule,
    Schema,
    authenticate,
    create,
    db,
    digest,
    init,
    login,
    save_profile,
    uid,
    user,
)

remote = commerce.mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(api):
    try:
        init()
        api.state.boot = secrets.token_hex(8)
        async with commerce.mcp.session_manager.run():
            yield
    finally:
        if HOSTED:
            from pg_store import close

            close()


app = FastAPI(title="Twiggy Commerce", lifespan=lifespan)
api = app
app.window = RateWindow()
api.include_router(reporting.router)
api.include_router(group.router)
api.include_router(history.router)
api.include_router(taste.router)
api.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@api.get("/", include_in_schema=False)
def index(request: Request):
    return web.home(request)


@api.get("/health")
def health():
    # This is a liveness check. Do not keep Neon's compute awake for probes.
    return {"ok": True}


@api.get("/ready")
def ready():
    try:
        with db() as c:
            c.execute("SELECT id FROM users LIMIT 1").fetchone()
    except Exception:
        return JSONResponse({"ok": False}, 503, headers={"Cache-Control": "no-store"})
    return JSONResponse(
        {
            "ok": True,
            "release": "v8.1",
            "boot": getattr(api.state, "boot", None),
            "storage": "postgresql" if HOSTED else "sqlite",
            "groq_configured": planner.enabled() and planner.provider() == "Groq",
        },
        headers={"Cache-Control": "no-store"},
    )


@api.exception_handler(Rule)
async def rejected(request, error):
    return JSONResponse({"detail": str(error)}, status_code=409)


class Credentials(Schema):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=128)


class Signup(Credentials):
    profile: Profile = Field(default_factory=Profile)


@api.post("/api/eval/token")
def test_token(profile: Profile):
    return create(profile)


@api.post("/api/signup")
def signup(body: Signup, request: Request):
    if not body.password.strip():
        raise Rule("Choose a password with a visible character.")
    return web.signed_in(
        request, create(body.profile, body.email.lower(), body.password)
    )


@api.post("/api/login")
def signin(body: Credentials, request: Request):
    return web.signed_in(request, login(body.email.lower(), body.password))


@api.post("/api/logout")
def logout(request: Request):
    with db(True) as c:
        c.execute(
            "DELETE FROM sessions WHERE digest=? AND owner=?",
            (request.state.session_digest, uid.get()),
        )
    response = JSONResponse({"ok": True})
    if request.state.browser:
        response.delete_cookie(web.COOKIE)
    return response


class FirstProfile(Profile):
    city: str
    address: str = Field(min_length=1, max_length=160, pattern=r"\S")
    diet: Diet
    allergens: list[str] = Field(max_length=24)
    budget: int = Field(ge=0, le=100000, strict=True)


@api.put("/api/onboarding")
def onboard(data: FirstProfile):
    values = data.model_dump()
    values["address"] = values["address"].strip()
    save_profile(Profile(**values), onboarding=True)
    return {"ok": True}


@api.get("/api/profile")
def profile():
    with db() as c:
        row, p = user(c)
    return {
        "profile": p,
        "email": row["email"],
        "review_saved": p != Profile(),
        "onboarded": bool(web.identity(uid.get())["ready"]),
        "model_available": planner.enabled(),
        "model_provider": planner.provider() if planner.enabled() else None,
    }


@api.put("/api/profile")
def update(profile: Profile):
    save_profile(profile)
    return profile


# REST adapters share signatures, validation and invariants with MCP.
# HTTP query parameters arrive as strings. Parse bounded integers here while
# preserving strict integer validation on the MCP JSON transport.
class Filters(Schema):
    dish_category: dish_search.Category | None = None
    include_dishes: bool = False
    cuisine: str | None = None
    veg: bool = False
    min_rating: float = Field(default=0, ge=0, le=5)
    max_price: int | None = Field(default=None, ge=0, le=100000)
    max_eta: int | None = Field(default=None, ge=1, le=600)
    query: str = ""
    diet: Diet | None = None
    exclude_allergens: list[str] = Field(default_factory=list)
    min_spice: int = Field(default=0, ge=0, le=5)
    max_spice: int = Field(default=5, ge=0, le=5)
    city: str | None = None


class Add(Schema):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    replace_dish_id: str | None = None
    max_total: int | None = Field(default=None, ge=0, le=100000)
    exclude_allergens: list[str] = Field(default_factory=list)
    diet: Diet | None = None
    max_eta: int | None = Field(default=None, ge=1, le=600)


class Edit(Schema):
    dish_id: str | None = None
    quantity: int = Field(default=0, ge=0, le=50)
    clear: bool = False


@api.get("/api/search-vocabulary")
def search_vocabulary():
    return dish_search.vocabulary()


@api.get("/api/restaurants")
def restaurants(filters: Annotated[Filters, Query()]) -> commerce.Results:
    return commerce.search_restaurants(**filters.model_dump())


@api.get("/api/dishes/{dish_id}/journey")
def dish_journey(dish_id: str) -> delivery.Journey:
    from store import dish_index

    dish = dish_index.get(dish_id)
    if not dish:
        raise Rule("Dish not found.")
    menu = commerce.get_menu(dish["restaurant_id"], available_only=True)
    item = next((x for x in menu.dishes if x.id == dish_id), None)
    with db() as c:
        _, p = user(c)
    if not item or menu.restaurant.city != p.city:
        raise Rule("Dish unavailable for this delivery point.")
    return delivery.journey(menu.restaurant, p, item.eta_minutes)


@api.post("/api/cart")
def add(line: Annotated[Add, Query()]) -> commerce.Cart:
    return commerce.add_to_cart(**line.model_dump())


@api.patch("/api/cart")
def edit(change: Annotated[Edit, Query()]) -> commerce.Cart:
    return commerce.edit_cart(**change.model_dump())


api.get("/api/restaurants/{restaurant_id}/menu")(commerce.get_menu)
api.get("/api/cart")(commerce.view_cart)
api.post("/api/orders/preview")(commerce.preview_order)
api.get("/api/orders")(commerce.recent_orders)
api.get("/api/orders/{order_id}")(commerce.track_order)
api.post("/api/orders/{order_id}/cancel")(commerce.cancel_order)


class Approval(Schema):
    confirmation_id: str = Field(min_length=1, max_length=128)


@api.post("/api/orders")
def place(body: Approval):
    return commerce.place_order(body.confirmation_id)


class Turn(Schema):
    adjust: meal.Adjust | None = None
    remember: bool = Field(False, strict=True)
    thread_id: str | None = Field(default=None, min_length=1, max_length=64)
    use_model: bool = Field(False, strict=True)
    message: str = Field(min_length=1, max_length=1200)
    approval: str | None = Field(default=None, max_length=128)


def event(kind, payload):
    return f"event: {kind}\ndata: {json.dumps(payload)}\n\n"


@api.post("/api/chat")
async def chat(body: Turn):
    state = history.last_meal(body.thread_id)
    with db() as c:
        _, delivery_profile = user(c)

    async def stream():
        queue = asyncio.Queue()

        async def emit(kind, data):
            await queue.put(event(kind, data))
            await asyncio.sleep(0)

        async def generate():
            try:
                answer = await genie.run(
                    body.message,
                    body.approval,
                    emit,
                    body.use_model,
                    state,
                    body.adjust,
                )
                delivery.attach(answer, delivery_profile)
                meal.explain(answer, state, delivery_profile)
                if body.remember:
                    try:
                        answer["thread_id"] = history.save(
                            body.thread_id, body.message, answer
                        )
                    except Exception:
                        # A transcript failure must not mask the outcome of an order.
                        answer["unsaved"] = True
                await emit(
                    "format", {"card": bool(answer.get("cart") or answer.get("order"))}
                )
                for word in answer["message"].split(" "):
                    await emit("delta", word + " ")
                    if not answer.get("cart") and not answer.get("order"):
                        await asyncio.sleep(0.012)
                await emit("answer", answer)
            except Exception:
                import logging

                logging.getLogger(__name__).exception("Chat failure")
                await emit(
                    "answer",
                    {
                        "kind": "error",
                        "message": "Something went wrong. Check your cart and orders before retrying.",
                    },
                )
            finally:
                await queue.put(None)

        task = asyncio.create_task(generate())
        try:
            while (line := await queue.get()) is not None:
                yield line
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@api.get("/api/orders/{order_id}/events")
async def follow(order_id: str):
    commerce.track_order(order_id)

    async def stream():
        last = None
        while True:
            order = commerce.track_order(order_id)
            if last != order.status:
                last = order.status
                yield event("status", order.model_dump())
            if last in {"DELIVERED", "CANCELLED"}:
                return
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


PUBLIC = {"/api/eval/token", "/api/signup", "/api/login"}


async def dispatch(scope, receive, send, downstream):
    path = scope.get("path", "")
    is_mcp = path.rstrip("/") == "/mcp"
    if (
        scope["type"] != "http"
        or not is_mcp
        and (not path.startswith("/api") or path in PUBLIC)
    ):
        return await downstream(scope, receive, send)
    headers = Headers(scope=scope)
    browser = not is_mcp and "authorization" not in headers
    if browser:
        raw = web.browser_token(Request(scope))
        auth = "Bearer " + raw
    else:
        auth = headers.get("authorization", "")
        raw = auth.partition(" ")[2]
    owner = authenticate(auth)
    account = web.identity(owner)
    if browser and account and not account["email"]:
        owner = None
    if not owner:
        return await JSONResponse(
            {"detail": "Valid bearer token required"},
            401,
            headers={"WWW-Authenticate": "Bearer"},
        )(scope, receive, send)
    if not account["ready"] and (scope["method"], path) not in {
        ("GET", "/api/profile"),
        ("PUT", "/api/onboarding"),
        ("POST", "/api/logout"),
    }:
        return await JSONResponse(
            {"detail": "Complete your food preferences first."}, 403
        )(scope, receive, send)
    scope.setdefault("state", {}).update(browser=browser, session_digest=digest(raw))
    token = uid.set(owner)
    try:
        if is_mcp:
            await remote({**scope, "path": "/mcp"}, receive, send)
        else:
            await downstream(scope, receive, send)
    finally:
        uid.reset(token)


@api.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # FastAPI's default includes invalid input, which can contain credentials.
    return JSONResponse(
        {"detail": "Invalid fields. Check required values, types and limits."}, 422
    )


class Access:
    def __init__(self, downstream):
        self.downstream = downstream

    async def __call__(self, scope, receive, send):
        await dispatch(scope, receive, send, self.downstream)


# Security headers and limits wrap both the API and the MCP transport.
app.add_middleware(Access)
app.add_middleware(Boundary)
