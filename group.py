"""One guest addition per account per invitation. Only the host can check out."""

import json
import secrets
import time

from fastapi import APIRouter
from pydantic import Field

from commerce import Quantity, commit_cart, current, inspect_dish, location
from store import Profile, Rule, Schema, db, digest, menus, restaurant_index, uid, user

router = APIRouter(prefix="/api/group")


class Invitation(Schema):
    code: str = Field(min_length=32, max_length=80)


class Pick(Invitation):
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    quantity: Quantity = 1


@router.post("/invite")
def open_invite():
    with db(True) as c:
        cart = current(*user(c))
        if not cart.items:
            raise Rule("Start a cart first.")
        code = secrets.token_urlsafe(32)
        c.execute("DELETE FROM invites WHERE owner=?", (uid.get(),))
        c.execute(
            "INSERT INTO invites VALUES(?,?,?,?)",
            (uid.get(), digest(code), cart.items[0].restaurant_id, time.time() + 900),
        )
    return {"code": code}


@router.delete("/invite")
def revoke():
    with db(True) as c:
        c.execute("DELETE FROM invites WHERE owner=?", (uid.get(),))
    return {"closed": True}


@router.get("/status")
def host_status():
    with db() as c:
        row, _ = user(c)
        live = c.execute(
            "SELECT 1 FROM invites WHERE owner=? AND expires>?",
            (uid.get(), time.time()),
        ).fetchone()
        return {"live": bool(live), "revision": row["revision"]}


def eligible(c, code):
    invite = c.execute(
        "SELECT * FROM invites WHERE digest=? AND expires>?",
        (digest(code), time.time()),
    ).fetchone()
    if not invite or invite["owner"] == uid.get():
        raise Rule("Open a valid invitation in a different guest session.")
    if c.execute(
        "SELECT 1 FROM contributions WHERE invite=? AND guest=?",
        (invite["digest"], uid.get()),
    ).fetchone():
        raise Rule("You already added a dish to this group.")
    host = c.execute("SELECT * FROM users WHERE id=?", (invite["owner"],)).fetchone()
    p = Profile.model_validate_json(host["profile"])
    _, guest = user(c)
    restaurant = location(restaurant_index[invite["restaurant"]], p)
    limits = json.loads(host["limits"])
    old = current(host, p)
    choices = []
    for d in menus[restaurant.id]:
        item = inspect_dish(d, restaurant, p, limits)
        if not item.available:
            continue
        if old.budget is not None and old.total + item.price > old.budget:
            continue
        # Delivery goes to the host. Guest dietary restrictions and personal
        # contribution budget still apply, regardless of their home city.
        visitor = guest.model_copy(update={"city": p.city})
        if inspect_dish(d, restaurant, visitor, {}).available:
            choices.append(item)
    return host, p, guest, restaurant, choices


@router.post("/menu")
def group_menu(invitation: Invitation):
    with db() as c:
        _, _, _, venue, items = eligible(c, invitation.code)
        # Do not disclose names of diners, cart contents, address or coordinates.
        return {
            "restaurant": venue.name,
            "city": venue.city,
            "choices": [
                x.model_dump(
                    include={
                        "id",
                        "name",
                        "price",
                        "allergens",
                        "veg_type",
                        "spice_level",
                    }
                )
                for x in items
            ],
        }


@router.post("/add")
def contribute(pick: Pick):
    with db(True) as c:
        host, p, guest, _, items = eligible(c, pick.code)
        item = next((x for x in items if x.id == pick.dish_id), None)
        if not item or (
            guest.budget is not None and item.price * pick.quantity > guest.budget
        ):
            raise Rule("This selection is unavailable or exceeds a limit.")
        cart = json.loads(host["cart"])
        cart[item.id] = cart.get(item.id, 0) + pick.quantity
        c.execute(
            "INSERT INTO contributions VALUES(?,?)", (digest(pick.code), uid.get())
        )
        # The checked, server-side grant selects the host, never a request user ID.
        binding = uid.set(host["id"])
        try:
            commit_cart(c, p, cart, json.loads(host["limits"]))
        except Rule:
            raise Rule("This quantity would exceed a cart limit.")
        finally:
            uid.reset(binding)
    return {
        "added": item.name,
        "quantity": pick.quantity,
        "subtotal": pick.quantity * item.price,
    }
