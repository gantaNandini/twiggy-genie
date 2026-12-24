"""Private chat transcripts. Old messages have no approval capabilities."""

import json
import re
import secrets
import time

from fastapi import APIRouter, HTTPException, Query

import commerce
from store import db, uid

router = APIRouter(prefix="/api")


def clean(s):
    return re.sub(
        r"(?i)(?:gsk_[\w-]+|sk-[\w-]{8,}|bearer\s+[\w.-]+|[\w-]{28,})", "[private]", s
    )


def owned(c, key):
    if not c.execute(
        "SELECT 1 FROM chats WHERE id=? AND owner=?", (key, uid.get())
    ).fetchone():
        raise HTTPException(404, "Chat not found")


def check_thread(key):
    with db() as c:
        owned(c, key)


def save(key, message, answer):
    # Store only what is needed to render a transcript. Never store preview tokens or raw traces.
    user = clean(message)
    shown = {
        k: answer[k]
        for k in (
            "meal",
            "kind",
            "message",
            "choices",
            "quantity",
            "criteria",
            "highlight",
            "journey",
        )
        if k in answer
    }
    if cart := answer.get("cart"):
        shown["message"] = (
            "Reviewed "
            + ", ".join(f"{x['quantity']} × {x['name']}" for x in cart["items"])
            + f" from {cart['restaurant_name']} · ₹{cart['total']} · {cart['eta_minutes']} min"
        )
    if answer.get("order"):
        shown["order_id"] = answer["order"]["order_id"]
    shown["message"] = clean(shown["message"])
    now = time.time()
    with db(True) as c:
        if key:
            owned(c, key)
        else:
            key = secrets.token_urlsafe(18)
            c.execute(
                "INSERT INTO chats VALUES(?,?,?,?)", (key, uid.get(), user[:84], now)
            )
        c.execute(
            "INSERT INTO turns(chat,sent,prompt,response) VALUES(?,?,?,?)",
            (key, now, user, json.dumps(shown)),
        )
        c.execute("UPDATE chats SET updated=? WHERE id=?", (now, key))
    return key


@router.get("/chats")
def threads(offset: int = Query(default=0, ge=0)):
    with db() as c:
        rows = c.execute(
            "SELECT id,title,updated,(SELECT count(*) FROM turns WHERE chat=chats.id) AS count FROM chats WHERE owner=? ORDER BY updated DESC LIMIT 31 OFFSET ?",
            (uid.get(), offset),
        ).fetchall()
        return {"items": [dict(r) for r in rows[:30]], "more": len(rows) > 30}


@router.get("/chats/{key}")
def transcript(key: str):
    with db() as c:
        owned(c, key)
        return {
            "turns": [
                dict(
                    sent=t["sent"], prompt=t["prompt"], answer=json.loads(t["response"])
                )
                for t in c.execute(
                    "SELECT * FROM turns WHERE chat=? ORDER BY id", (key,)
                )
            ]
        }


@router.delete("/chats/{key}")
def forget(key: str):
    with db(True) as c:
        owned(c, key)
        c.execute("DELETE FROM chats WHERE id=? AND owner=?", (key, uid.get()))
    return {"deleted": True}


@router.get("/purchases")
def purchases(offset: int = Query(default=0, ge=0)):
    with db() as c:
        rows = c.execute(
            "SELECT * FROM orders WHERE owner=? ORDER BY created DESC LIMIT 11 OFFSET ?",
            (uid.get(), offset),
        ).fetchall()
        return {
            "orders": [commerce.order(x) for x in rows[:10]],
            "more": len(rows) > 10,
        }


def last_meal(key):
    if not key:
        return {}
    with db() as c:
        owned(c, key)
        row = c.execute(
            "SELECT response FROM turns WHERE chat=? ORDER BY id DESC LIMIT 1", (key,)
        ).fetchone()
    return json.loads(row["response"]).get("meal", {}) if row else {}
