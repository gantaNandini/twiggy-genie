"""Taste summaries come from the current account's delivered meals only."""

import json
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from statistics import median

from fastapi import APIRouter

from store import Schema, db, dish_index, restaurant_index, uid

router = APIRouter(prefix="/api/taste")
IST = timezone(timedelta(hours=5, minutes=30))


def period(timestamp):
    hour = datetime.fromtimestamp(timestamp, IST).hour
    return (
        "breakfast"
        if 5 <= hour < 11
        else "lunch"
        if 11 <= hour < 16
        else "evening snack"
        if 16 <= hour < 19
        else "dinner"
    )


@router.get("")
def summary():
    now = time.time()
    slot = period(now)
    with db() as c:
        setting = c.execute(
            "SELECT * FROM taste_settings WHERE owner=?", (uid.get(),)
        ).fetchone()
        enabled = not setting or bool(setting["enabled"])
        since = setting["since"] if setting else 0
        rows = (
            c.execute(
                "SELECT snapshot,created FROM orders WHERE owner=? AND cancelled=0 AND created>? AND created<=? ORDER BY created DESC LIMIT 50",
                (uid.get(), since, now - 60),
            ).fetchall()
            if enabled
            else []
        )
    dishes = Counter()
    cuisines = Counter()
    spices = Counter()
    timely = Counter()
    spending = []
    for row in rows:
        cart = json.loads(row["snapshot"])
        spending.append(cart["total"])
        for line in cart["items"]:
            dish = dish_index.get(line["id"])
            if not dish:
                continue
            name = dish["name"].split(" (")[0]
            dishes[name] += line["quantity"]
            spices[dish["spice_level"]] += line["quantity"]
            if slot == period(row["created"]):
                timely[name] += line["quantity"]
        if cart["items"]:
            cuisines[
                restaurant_index[cart["items"][0]["restaurant_id"]]["cuisine"]
            ] += 1
    return dict(
        enabled=enabled,
        count=len(rows),
        favourites=dishes.most_common(5),
        cuisines=cuisines.most_common(3),
        spice=spices.most_common(1)[0][0] if spices else None,
        typical=round(median(spending)) if spending else None,
        period=slot,
        timely=[x[0] for x in timely.most_common(3)],
    )


class Switch(Schema):
    enabled: bool


@router.put("")
def switch(body: Switch):
    with db(True) as c:
        c.execute(
            "INSERT INTO taste_settings(owner,enabled,since) VALUES(?,?,0) ON CONFLICT(owner) DO UPDATE SET enabled=excluded.enabled",
            (uid.get(), int(body.enabled)),
        )
    return summary()


@router.delete("")
def clear():
    with db(True) as c:
        c.execute(
            "INSERT INTO taste_settings(owner,enabled,since) VALUES(?,1,?) ON CONFLICT(owner) DO UPDATE SET since=excluded.since",
            (uid.get(), time.time()),
        )
    return summary()
