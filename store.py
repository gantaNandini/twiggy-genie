"""Identity, SQLite transactions and the immutable catalogue."""

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ROOT = Path(__file__).resolve().parent
HOSTED = os.getenv("TWIGGY_HOSTED") == "1" or os.getenv("VERCEL") == "1"
if not HOSTED:
    load_dotenv(ROOT / ".env")
DB = os.getenv("TWIGGY_DB", str(ROOT / "twiggy.db"))
CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Hyderabad": (17.385, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
uid: ContextVar[str] = ContextVar("user_id")
web_turn: ContextVar[bool] = ContextVar("web_turn", default=False)
# Only catalogue fields needed by commerce reach the tools.
VENUE_FIELDS = (
    "id",
    "name",
    "cuisine",
    "city",
    "is_open",
    "open_hours",
    "price_band",
    "rating",
    "lat",
    "lng",
)
DISH_FIELDS = (
    "id",
    "name",
    "restaurant_id",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
)


def load_json(filename):
    return json.loads((ROOT / "data" / filename).read_text(encoding="utf-8"))


def validate_dataset(restaurants, dishes):
    restaurant_ids = {r["id"] for r in restaurants}
    if len(restaurant_ids) != len(restaurants):
        raise ValueError("Duplicate restaurant IDs")
    if len({d["id"] for d in dishes}) != len(dishes):
        raise ValueError("Duplicate dish IDs")
    for d in dishes:
        if d["restaurant_id"] not in restaurant_ids:
            raise ValueError(f"Invalid restaurant for {d['id']}")
        if d["price"] <= 0 or d["prep_minutes"] <= 0:
            raise ValueError(f"Invalid price or prep time for {d['id']}")
        if d["veg_type"] not in {"veg", "egg", "nonveg"} or not isinstance(
            d["allergens"], list
        ):
            raise ValueError("Missing or invalid dietary labels")
    return True


def catalogue():
    venues = load_json("restaurants.json")
    items = load_json("dishes.json")
    validate_dataset(venues, items)
    return (
        {r["id"]: {key: r[key] for key in VENUE_FIELDS} for r in venues},
        {d["id"]: {key: d[key] for key in DISH_FIELDS} for d in items},
    )


restaurant_index, dish_index = catalogue()
restaurants = list(restaurant_index.values())
dishes = list(dish_index.values())
menus = {rid: [] for rid in restaurant_index}
for dish in dishes:
    menus[dish["restaurant_id"]].append(dish)

if __name__ == "__main__":
    print("Total restaurants:", len(restaurants))
    print("Total dishes:", len(dishes))
    print("Cities:", sorted({r["city"] for r in restaurants}))
    print("Dataset validation successful")
    print("R001:", restaurant_index["R001"]["name"])
    print("D0001:", dish_index["D0001"]["name"], dish_index["D0001"]["price"])


class Rule(ValueError):
    """A safe, user-facing rejection."""


def normalize(values):
    aliases = {
        "peanuts": "peanut",
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "eggs": "egg",
        "milk": "dairy",
        "lactose": "dairy",
        "soya": "soy",
        "tree_nuts": "tree_nut",
        "shell_fish": "shellfish",
        "wheat": "gluten",
        "almond": "tree_nut",
        "cashew": "tree_nut",
    }
    for nut in (
        "almonds",
        "cashews",
        "walnut",
        "walnuts",
        "pistachio",
        "pistachios",
        "hazelnut",
        "hazelnuts",
        "treenuts",
        "treenut",
    ):
        aliases[nut] = "tree_nut"
    aliases.update(
        {
            "moongphali": "peanut",
            "mungfali": "peanut",
            "prawn": "shellfish",
            "shrimp": "shellfish",
            "crab": "shellfish",
            "anda": "egg",
            "doodh": "dairy",
        }
    )
    out = set()
    for value in values:
        key = value.strip().lower().replace("-", "_").replace(" ", "_")
        if key in {"nut", "nuts"}:
            out.update(["tree_nut", "peanut"])
        else:
            out.add(aliases.get(key, key))
    if out - {"peanut", "egg", "tree_nut", "dairy", "gluten", "shellfish", "soy"}:
        raise Rule(
            "Unknown allergen. Only peanut, tree_nut, dairy, gluten, egg, shellfish and soy are labelled."
        )
    return sorted(out)


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(Schema):
    city: str = "Bengaluru"
    address: str = Field(default="City centre", min_length=1, max_length=160)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=24)
    budget: int | None = Field(default=None, ge=0, le=100000, strict=True)

    @field_validator("city")
    @classmethod
    def city_name(cls, value):
        city = value.strip().title()
        city = {"Bangalore": "Bengaluru", "New Delhi": "Delhi", "Bombay": "Mumbai"}.get(
            city, city
        )
        if city not in CENTRES:
            raise ValueError("Unsupported city")
        return city

    @field_validator("allergens")
    @classmethod
    def clean(cls, value):
        return normalize(value)

    @model_validator(mode="after")
    def coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both coordinates")
        return self


@contextmanager
def db(write=False):
    if HOSTED:
        from pg_store import transaction

        with transaction(write) as conn:
            yield conn
        return
    conn = sqlite3.connect(DB, timeout=8, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    finally:
        conn.close()  # rolls back on exceptions


def init():
    schema = """
        CREATE TABLE IF NOT EXISTS users(
          id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT, profile TEXT NOT NULL,
          cart TEXT NOT NULL DEFAULT '{}', limits TEXT NOT NULL DEFAULT '{}',
          revision INTEGER NOT NULL DEFAULT 0, pending TEXT, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS account_setup(
          owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, completed REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(
          digest TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE, expires REAL);
        CREATE TABLE IF NOT EXISTS previews(
          id TEXT PRIMARY KEY, owner TEXT UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          revision INTEGER, snapshot TEXT, expires REAL, stage INTEGER);
        CREATE TABLE IF NOT EXISTS offers(
          id TEXT PRIMARY KEY, owner TEXT UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          revision INTEGER, args TEXT, expires REAL);
        CREATE TABLE IF NOT EXISTS orders(
          id TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE,
          snapshot TEXT NOT NULL, created REAL, cancelled INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS invites(
          owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          digest TEXT UNIQUE NOT NULL, restaurant TEXT NOT NULL, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS contributions(
          invite TEXT REFERENCES invites(digest) ON DELETE CASCADE,
          guest TEXT REFERENCES users(id) ON DELETE CASCADE,
          PRIMARY KEY(invite, guest));
        CREATE TABLE IF NOT EXISTS taste_settings(owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,enabled INTEGER NOT NULL,since REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS chats(
          id TEXT PRIMARY KEY,owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL,updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS turns(
          id INTEGER PRIMARY KEY,chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
          sent REAL NOT NULL,prompt TEXT NOT NULL,response TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS chats_by_user ON chats(owner,updated DESC);
        CREATE INDEX IF NOT EXISTS turns_by_chat ON turns(chat,id);
        CREATE INDEX IF NOT EXISTS history ON orders(owner,created DESC);
        """
    if HOSTED:
        # PostgreSQL REAL loses seconds at Unix epoch scale.
        schema = schema.replace(" REAL", " DOUBLE PRECISION").replace(
            "id INTEGER PRIMARY KEY", "id BIGSERIAL PRIMARY KEY"
        )
        schema += "CREATE TABLE IF NOT EXISTS model_calls(owner TEXT NOT NULL, sent DOUBLE PRECISION NOT NULL);"
        with db(True) as c:
            for statement in schema.split(";"):
                if statement.strip():
                    c.execute(statement)
    else:
        with db() as c:
            c.executescript("PRAGMA journal_mode=WAL;" + schema)


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=2**15,
        r=8,
        p=3,
        maxmem=64 * 1024**2,
    )
    return salt + "." + digest.hex()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(c, owner):
    token = secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (digest(token), owner, time.time() + 86400),
    )
    return {"token": token}


def create(profile, email=None, password=None):
    owner = secrets.token_hex(16)
    hashed = hash_password(password) if password else None
    with db(True) as c:
        result = c.execute(
            "INSERT INTO users(id,email,password,profile,created) VALUES(?,?,?,?,?) ON CONFLICT(email) DO NOTHING",
            (owner, email, hashed, profile.model_dump_json(), time.time()),
        )
        if not result.rowcount:
            raise Rule("Email already registered")
        return issue(c, owner)


def login(email, password):
    with db() as c:
        row = c.execute(
            "SELECT id,password FROM users WHERE email=?", (email,)
        ).fetchone()
    candidate = hash_password(password, row["password"].split(".")[0] if row else None)
    if not row or not secrets.compare_digest(row["password"], candidate):
        raise Rule("Invalid email or password")
    with db(True) as c:
        return issue(c, row["id"])


def authenticate(header):
    scheme, _, token = header.partition(" ")
    if scheme.lower() == "bearer" and token:
        with db() as c:
            row = c.execute(
                "SELECT owner FROM sessions WHERE digest=? AND expires>?",
                (digest(token), time.time()),
            ).fetchone()
            if row:
                return row["owner"]


def user(c):
    row = c.execute("SELECT * FROM users WHERE id=?", (uid.get(),)).fetchone()
    return row, Profile.model_validate_json(row["profile"])


def invalidate(c):
    c.execute("DELETE FROM offers WHERE owner=?", (uid.get(),))
    c.execute("DELETE FROM previews WHERE owner=?", (uid.get(),))
    c.execute(
        "UPDATE users SET pending=NULL, revision=revision+1 WHERE id=?", (uid.get(),)
    )


def save_profile(p, *, onboarding=False):
    with db(True) as c:
        if onboarding:
            row, previous = user(c)
            if not row["email"]:
                raise Rule("Sign in with a registered account.")
            # The completion marker and profile update commit together. Old
            # accounts get one review. Unchanged profiles keep their cart.
            result = c.execute(
                "INSERT INTO account_setup VALUES(?,?) ON CONFLICT(owner) DO NOTHING",
                (uid.get(), time.time()),
            )
            if not result.rowcount:
                raise Rule("Setup is already complete. Reload to continue.")
            if previous == p:
                return
        invalidate(c)
        c.execute("DELETE FROM invites WHERE owner=?", (uid.get(),))
        c.execute(
            "UPDATE users SET profile=?, cart='{}', limits='{}' WHERE id=?",
            (p.model_dump_json(), uid.get()),
        )
