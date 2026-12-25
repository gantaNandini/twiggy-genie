"""A constrained, local dialogue policy. Only a standalone affirmative can order."""

import json
import re
import time

from mcp.server.fastmcp.exceptions import ToolError

import ai_menu
import alternatives
import cart_feedback
import delivery
import dish_search
import meal
import multi
import multilingual
import planner
from commerce import cap, change_meal_limit, diet_ok, mcp
from language import SNACK, ignore_meat_terms, normalize_request
from recommendations import choose, save_offer, shortlist
from store import Rule, db, normalize, uid, user, web_turn
from store import dish_index as dishes
from store import restaurant_index as restaurants

YES = {"yes", "yes please", "confirm", "haan", "han", "haan ji", "ji haan"}
NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "ten": 10,
    "ek": 1,
    "do": 2,
    "teen": 3,
}
VOCAB = {
    w for d in dishes.values() for w in d["name"].lower().split(" (")[0].split()
} - {"veg", "egg"}
CUISINES = {r["cuisine"].lower() for r in restaurants.values()}
ALLERGY = r"tree[ _-]?nuts?|peanuts?|groundnuts?|dairy|milk|lactose|gluten|eggs?|shellfish|soy(?:a)?|nuts?|wheat"


def parse(text):
    """Extract only whitelisted catalogue concepts. Unknown goals trigger a question."""
    text = normalize_request(multilingual.translate(text))
    text, meat_free = ignore_meat_terms(text)
    text = re.sub(r"\bnon[ -]veg(?:etarian)?\b", "nonveg", text)
    text = re.sub(r"\b(?:moongphali|mungfali|moongfali)\b", "peanut", text)
    text = re.sub(r"\b(?:doodh|dudh)\b", "milk", text)
    text = re.sub(r"\banda\b", "egg", text)
    text = re.sub(
        r"\b(?:do not|don['’]?t|dont) (?:want|eat|include|give me) (?:any )?",
        "no ",
        text,
    )
    text = re.sub(
        r"\b(?:one|a|two|three|four|five|six|seven|eight|nine) hundred\b",
        lambda m: str(
            {
                "a": 1,
                "one": 1,
                "two": 2,
                "three": 3,
                "four": 4,
                "five": 5,
                "six": 6,
                "seven": 7,
                "eight": 8,
                "nine": 9,
            }[m[0].split()[0]]
            * 100
        ),
        text,
    )
    text = text.replace("biryanis", "biryani").replace("dosas", "dosa")
    text = re.sub(r"\b(under|below|within|in) (\d+) (min(?:ute)?s?)\b", r"\2 \3", text)
    if re.search(
        r"\b(sesame|mustard|celery|lupin|sulphites?|kiwi|cashews?|almonds?|walnuts?|pistachios?|hazelnuts?)\b",
        text,
    ):
        raise Rule(
            "I can’t verify that ingredient from the menu labels. Please check directly with the restaurant."
        )
    if re.search(
        r"\b(pizza|burgers?|sushi|pasta|tacos?|sandwich|momos?|samosas?|coffee|ice cream)\b",
        text,
    ):
        raise Rule(
            "I couldn’t find that dish in this catalogue. Which other dish would you like?"
        )
    text = re.sub(
        r"\b(under|below|within|in|less than|up to|max)\s+(\d+)\s*(?:min(?:ute)?s?)\b",
        r"\2 minutes",
        text,
    )
    text = re.sub(
        r"(\d+)\s*(?:mins?|minutes?)\s*(?:ke andar|se kam)", r"\1 minutes", text
    )
    text = re.sub(
        r"\b(?:budget is|at most|no more than|not more than|no higher than|max spend|spend at most)\s*",
        "up to ",
        text,
    )
    text = re.sub(r"(\d+)\s*(?:rupaye|rupees|rs)\s*(ke andar|se kam)", r"\1 \2", text)
    eta = re.search(r"(\d+)\s*min", text)
    cost = re.search(
        r"(under|below|less than|up to|budget(?: of)?|within|max(?:imum)?|₹|rs\.?)\s*(?:₹|rs\.?)?\s*([\d,]+)(?![\d,]|\s*min)",
        text,
    )
    if not cost:
        cost = re.search(
            r"(inr|around)?\s*([\d,]+)\s*(?:rupees|rs\b|ke andar|se kam)", text
        )
    budget = (
        int(cost[2].replace(",", ""))
        - int(cost[1] in ("under", "below", "less than") or cost[0].endswith("se kam"))
        if cost
        else None
    )
    exclusions = []
    for match in re.finditer(r"\b(" + ALLERGY + r")\b", text):
        prefix = re.split(
            r"[.!?;]|\b(?:but|however|instead|i want|i wanted|i prefer|i would like)\b",
            text[: match.start()],
        )[-1]
        # An egg request can follow a negated meat list even without punctuation.
        prefix = re.sub(r"no meat\s*$", "", prefix)
        if re.search(
            r"\b(no |without |allerg\w* (?:to )?|avoid |exclude |bina |free of |can't have )[^.]{0,38}$",
            prefix,
        ) or re.match(r"[ -]?(free|allerg|nahi|mat|ke bina)", text[match.end() :]):
            exclusions.append(match[0].replace("treenut", "tree_nut"))
    if "vegan" in text:
        raise Rule("The menus lack vegan labels. I can’t verify a vegan meal.")
    if "allerg" in text and not exclusions:
        raise Rule(
            "I can’t verify that allergy. Which labelled allergen should I exclude?"
        )
    diet = next(
        (
            d
            for d in ["jain", "eggetarian", "nonveg", "veg"]
            if re.search(r"\b" + d + r"(?:etarian)?\b", text)
        ),
        None,
    )
    egg_requested = bool(re.search(r"\begg\b", text)) and "egg" not in exclusions
    if diet != "jain":
        if re.search(r"\b(pure veg|shakahari|vegetarian|veg)\b", text):
            diet = "veg"
        elif meat_free or re.search(r"\bno meat\b", text):
            diet = "eggetarian" if egg_requested or diet == "eggetarian" else "veg"
    mild = bool(
        re.search(
            r"\b(mild|less spicy|not spicy|non spicy|no spice|kam tikha|kam teekha|low spice|light)\b",
            text,
        )
    )
    hot = not mild and bool(
        re.search(r"\b(spicy|hot|teekha|teekhi|tikha|masaledar)\b", text)
    )
    cuisine = next(
        (
            c
            for c in sorted(CUISINES - {"desserts", "biryani"})
            if re.search(r"\b" + c + r"\b", text)
        ),
        None,
    )
    dessert = bool(re.search(r"\b(desserts?|sweet|meetha|mithai)\b", text))
    target = re.split(
        r"\b(?:for something|instead of the old one try|swap .+? for|replace .+? with)\b",
        text,
    )[-1]
    exclusions = normalize(exclusions)
    terms = [
        w
        for w in re.findall("[a-z]+", target)
        if (w in VOCAB or w == "egg") and w not in exclusions
    ]
    terms = list(dict.fromkeys(terms))
    if diet == "nonveg" and not terms and not re.search(SNACK, text):
        # Nonveg profiles allow vegetarian food too. Explicit requests should find meat.
        terms = ["chicken"]
    restaurant = next(
        (
            r["id"]
            for r in restaurants.values()
            if re.search(r"\b" + re.escape(r["name"].lower()) + r"\b", text)
        ),
        None,
    )
    if re.search(r"\bfrom [a-z ]+ \d+\b", text) and not restaurant:
        raise Rule(
            "I couldn’t find that exact restaurant. Which restaurant or cuisine should I try?"
        )
    if not restaurant and re.search(r"\br\d{3}\b", text):
        restaurant = re.search(r"\br\d{3}\b", text)[0].upper()
    if restaurant and restaurant in restaurants:
        name = restaurants[restaurant]["name"].lower()
        terms = [w for w in terms if w not in name.split() or text.count(w) > 1]
        if "sweet" in name and "dessert" not in text and text.count("sweet") == 1:
            dessert = False
    if dessert:
        terms.append("dessert")
    quantity = 1
    number = re.search(
        r"\b(?:for |make it |get me |order |add |^)(\d+|one|two|three|four|five|six|ten|ek|do|teen)\b(?!\s*(?:min|rupees|rs|ke andar|se kam))",
        text,
    )
    if number:
        quantity = int(number[1]) if number[1].isdigit() else NUMBERS[number[1]]
    if re.match(r"^do (you|i|we|not)\b", text):
        quantity = 1
    if (
        not 1 <= quantity <= 50
        or budget is not None
        and not 0 <= budget <= 100000
        or eta
        and not 1 <= int(eta[1]) <= 600
    ):
        raise Rule("Check the quantity (1–50), budget and delivery time.")
    rating = re.search(
        r"(?:rating|rated|at least|above)\s*(?:of |above )?([0-5](?:\.\d+)?)\b", text
    )
    return multilingual.correction(
        text,
        {
            "min_rating": float(rating[1]) if rating else 0,
            "query": " ".join(terms),
            "cuisine": cuisine,
            "diet": diet,
            "exclude_allergens": normalize(exclusions),
            "min_spice": 4 if hot else 0,
            "max_spice": 2 if mild else 5,
            "max_eta": int(eta[1]) if eta else None,
            "max_total": budget,
            "quantity": quantity,
            "restaurant": restaurant,
        },
    )


def reply(kind, message, **extras):
    return dict(kind=kind, message=message, **extras)


async def run(message, approval, emit, use_model=False, state=None, adjust=None):
    if state is None:
        state = {}
    # Interpret a bare number as a serving count only immediately after
    # asking that question. A price with currency is still a budget change.
    if state.pop("awaiting_quantity", False) and not adjust:
        number = re.fullmatch(
            r"(?:for |make it )?(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen)(?: (?:people|servings?|portions?))?",
            message.strip().lower().rstrip(".!"),
        )
        if number:
            token = number[1]
            servings = (
                int(token)
                if token.isdecimal()
                else {**NUMBERS, "seven": 7, "eight": 8, "nine": 9}[token]
            )
            if not 1 <= servings <= 50:
                state["awaiting_quantity"] = True
                return reply(
                    "clarify", "How many servings would you like, from 1 to 50?"
                )
            adjust = meal.Adjust(quantity=servings)
    # Edits can only initiate a fresh search. Never interpret the accompanying text as an action.
    if adjust:
        message = "Refresh meal choices"
        use_model = False
    budget_review = state.pop("review_budget", False)
    original = message
    if not adjust and not re.match(
        r"(?i)^(review |first$|second$|third$|option )", message.strip()
    ):
        message = multilingual.translate(message)
    web_turn.set(True)

    async def call(tool, **args):
        public = {
            k: v for k, v in args.items() if v is not None and k != "confirmation_id"
        }
        await emit("tool", {"name": tool, "args": public})
        _, data = await mcp.call_tool(tool, args)
        return data

    async def preview():
        # An edited search never silently changes the existing cart. Check the
        # latest meal limits before issuing a new checkout credential.
        if state.get("plan"):
            actual = await call("view_cart")
            issues = cart_feedback.reasons(state["plan"], actual)
            if issues:
                return await cart_feedback.blocked(
                    call, meal.effective(state, p, actual), actual, issues
                )
        data = await call("preview_order")
        cart = data["cart"]
        lines = ", ".join(f"{x['quantity']} × {x['name']}" for x in cart["items"])
        note = (
            " I’ll ask twice because this exceeds ₹2,000."
            if cart["extra_confirmation_required"]
            else ""
        )
        return reply(
            "preview",
            f"{lines} from {cart['restaurant_name']} · ₹{cart['total']} · {cart['eta_minutes']} min. Deliver to {cart['address']}, {cart['city']}? Say yes to confirm.{note}",
            approval=data["confirmation_id"],
            cart=cart,
        )

    def offer(dish, venue, alternate):
        args = {
            "quantity": qty,
            "replace_dish_id": old["id"] if old else None,
            "max_total": budget,
            **{k: plan[k] for k in ("exclude_allergens", "diet", "max_eta")},
        }
        short = {
            k: dish[k]
            for k in (
                "id",
                "name",
                "price",
                "spice_level",
                "rating",
                "veg_type",
                "allergens",
                "eta_minutes",
            )
        }
        short["venue"] = venue
        key = save_offer(
            row["revision"],
            dict(picks=[short], args=args, search=plan, egg=egg, snack=snack),
        )
        intro = (
            f"I couldn’t find that exact dish on our open {p.city} menus. You might like "
            if alternate
            else "I found "
        )
        if alternate:
            # Explain conflicts using the catalogue, never restaurant descriptions.
            matching = [
                d
                for d in dishes.values()
                if dish_search.matches(d, plan["query"].split())
                and (
                    not plan["cuisine"]
                    or restaurants[d["restaurant_id"]]["cuisine"].lower()
                    == plan["cuisine"]
                )
            ]
            blocked = [
                a
                for a in plan["exclude_allergens"]
                if matching and all(a in d["allergens"] for d in matching)
            ]
            if blocked:
                intro = f"Every matching dish lists {', '.join(blocked)}. Another option is "
        total = qty * dish["price"] + remaining
        action = "Swap and review" if old else "Add and review"
        return reply(
            "refused" if alternate else "suggestion",
            f"{intro}{qty} × {dish['name']} at {venue} · ₹{total} total · {dish['eta_minutes']} min. {action} the cart?",
            offer=key,
            highlight=short,
            quantity=qty,
        )

    text = " ".join(message.lower().split()).strip("!?. ")
    text = re.sub(
        r"^(?:ab |actually |please )?(?:do kar do|do kar dena|make that a pair)$",
        "make it two",
        text,
    )
    text = re.sub(
        r"^(?:actually |please )?(make (?:it|that) \w+)(?: instead)?$", r"\1", text
    )
    if text in {
        "cart dikhao",
        "mera cart dikhao",
        "show me my cart",
        "show my cart",
        "review my cart",
    }:
        text = "review cart"
    if text in {"cart khali karo", "cart clear karo", "empty my cart", "start again"}:
        text = "clear cart"
    if text in {"mera order kahan hai", "order kahan hai"}:
        text = "track"
    if text in {"mera usual", "phir se wahi"}:
        text = "my usual"
    with db(True) as c:
        row, p = user(c)
        offer_row = c.execute(
            "SELECT * FROM offers WHERE owner=? AND id=? AND expires>? AND revision=?",
            (uid.get(), approval, time.time(), row["revision"]),
        ).fetchone()
        c.execute("DELETE FROM offers WHERE owner=?", (uid.get(),))
        if text not in YES:
            if row["pending"]:
                c.execute(
                    "DELETE FROM previews WHERE owner=? AND id=?",
                    (uid.get(), row["pending"]),
                )
            c.execute("UPDATE users SET pending=NULL WHERE id=?", (uid.get(),))
    try:
        packet = json.loads(offer_row["args"]) if offer_row else {}
        if packet.get("related"):
            if text in YES or text == alternatives.BUTTON.lower():
                return await alternatives.show(call, packet, state, p, row["revision"])
            packet = {}
            offer_row = None
        if text == alternatives.BUTTON.lower():
            return reply(
                "clarify",
                "That search has expired. Which dish would you like to check again?",
            )
        if packet.get("search_only"):
            # A yes to a search question only repeats discovery, never a cart action.
            if text in YES:
                text = (
                    "suggest biryani"
                    if not packet.get("change")
                    else "Refresh meal choices"
                )
                use_model = False
                if packet.get("change"):
                    adjust = meal.Adjust.model_validate(packet["change"])
                    state.update(packet["meal"])
            packet = {}
            offer_row = None
        if not state and packet.get("picks"):
            state.update(meal.previous(packet))
        prior = state.copy()
        budget_prompt = packet.get("budget_prompt")
        if (
            budget_prompt
            or (
                (not prior or not re.search(r"\d", text))
                and re.search(
                    r"\b(?:change|update|adjust|set|increase|raise|lower|reduce|edit|modify)\b.{0,38}\b(?:budget|spending limit|cart (?:value|limit|amount|total)|value of (?:my |the )?(?:cart|card))\b",
                    text,
                )
            )
            or re.fullmatch(
                r"(?:set (?:my |the )?cart budget(?: to)?(?: ₹?\d+)?|change my cart budget|.*change the value of my (?:card|cart))",
                text,
            )
        ):
            amount = re.fullmatch(
                r"(?:(?:please )?(?:set|change|update|adjust|increase|reduce|raise|lower) (?:my |the )?(?:cart )?budget (?:to )?)?(?:₹|rs\.?\s*)?([0-9]{1,6})(?: rupees| rs)?",
                text,
            )
            if amount:
                try:
                    updated = change_meal_limit(int(amount[1]))
                    if state.get("plan"):
                        state["plan"]["max_total"] = updated.budget
                        state["exclusive"] = False
                    return reply(
                        "info",
                        f"Your cart limit is now ₹{updated.budget}. You have ₹{updated.budget - updated.total} left for this meal.",
                        suggestions=["Review cart"]
                        if updated.items
                        else ["Suggest a dosa", "Suggest an evening snack"],
                    )
                except Rule as exc:
                    return reply(
                        "clarify",
                        str(exc),
                        preferences=True,
                        budget_prompt=save_offer(
                            row["revision"], {"budget_prompt": True}
                        ),
                    )
            if not budget_prompt or text in YES:
                cart = await call("view_cart")
                current = (
                    f"Your current limit is ₹{cart['budget']}."
                    if cart["budget"] is not None
                    else "There’s no current limit."
                )
                return reply(
                    "clarify",
                    current + " What total budget would you like for this cart?",
                    budget_prompt=save_offer(row["revision"], {"budget_prompt": True}),
                    preferences=True,
                )
            packet = {}
            offer_row = None
        if (
            re.match(
                r"^(where (?:is|are|does|will|would|from|exactly)|which (?:restaurant|location|area)|how (?:far|long|many (?:min|km|kilo))|(?:what|show|tell|which|can you).{0,55}(?:distance|rating|rated|coming from|location|nearest|closest|delivery time|map)|(?:show )?(?:map|distance|ratings?|eta)$)",
                text,
            )
            and not re.search(
                r"\b(?:minutes? or less|under|without|no |allerg|exclude|avoid|below|within|budget|order|delivery person|rider)\b",
                text,
            )
            and (
                packet.get("picks")
                or not re.search(
                    r"\b(?:where can|where is my food|where is the food|where is my delivery)\b",
                    text,
                )
            )
        ):
            check = delivery.details(packet, await call("view_cart"), p, text)
            if check.get("choices"):
                check["offer"] = save_offer(row["revision"], packet)
            return check
        if "picks" in packet:
            selected = choose(text, packet)
            if selected:
                await call("add_to_cart", dish_id=selected["id"], **packet["args"])
                return await preview()
            if text in YES and len(packet["picks"]) == 1:
                await call(
                    "add_to_cart", dish_id=packet["picks"][0]["id"], **packet["args"]
                )
                return await preview()
            if text in YES:
                return reply(
                    "clarify",
                    "Which dish should I add for review?",
                    choices=packet["picks"],
                    quantity=packet["args"]["quantity"],
                    offer=save_offer(row["revision"], packet),
                )
        elif re.fullmatch(r"review .+", text) and text not in {
            "review cart",
            "review order",
        }:
            return reply(
                "clarify",
                "That selection is no longer active. Would you like to see fresh choices?",
            )
        if text in YES and budget_review and not approval:
            return reply(
                "clarify",
                "What total should I use for the next search? Your profile limit will still apply.",
                edit_meal=True,
            )
        if text in YES:
            if offer_row:
                await call("add_to_cart", **json.loads(offer_row["args"]))
                return await preview()
            if not approval or approval != row["pending"]:
                return reply(
                    "clarify",
                    "There’s no active preview here. Would you like to review the cart?",
                )
            receipt = await call("place_order", confirmation_id=approval)
            if not receipt["order"]:
                return reply(
                    "confirm_again",
                    receipt["message"],
                    approval=receipt["second_confirmation_id"],
                )
            order = receipt["order"]
            return reply(
                "placed",
                f"Order {order['order_id']} placed. I’ll keep you updated here.",
                order=order,
            )
        if re.match(r"^(yes|haan|confirm)\b", text):
            return reply(
                "clarify",
                "I paused checkout. What would you like to change before reviewing again?",
            )
        if text in {"no", "nope", "nahi", "stop", "never mind", "cancel"}:
            return reply(
                "declined", "I haven’t placed an order. Your cart is unchanged."
            )
        if text in {
            "checkout",
            "preview",
            "review",
            "preview order",
            "order now",
            "review cart",
            "place order",
            "view cart",
            "cart",
        }:
            return await preview()
        # "cancel it" means the placed order only when nothing is waiting in the cart.
        cancel = re.fullmatch(
            r"(?:(?:can|could|will) (?:you|u) )?(?:please |pls )?cancel(?: (it|that|this))?"
            r"(?: (?:the |my |this |that )?order)?(?: tg-[a-f0-9]+)?(?: please| pls)?[ ?.!]*",
            text,
        )
        if cancel and cancel[1] and "order" not in text:
            if (await call("view_cart"))["items"]:
                cancel = None
        if cancel or re.match(
            r"^(track\b|where (?:is|s|are) (?:my |the )?(?:food|order|delivery|rider)|status\b|cancel order|cancel my order)",
            text,
        ):
            history = (await call("recent_orders"))["orders"]
            if not history:
                return reply(
                    "clarify", "I couldn’t find an order. What would you like to eat?"
                )
            match = re.search(r"tg-[a-f0-9]+", text)
            oid = match[0].upper() if match else history[0]["order_id"]
            order = await call(
                "cancel_order" if cancel or text.startswith("cancel") else "track_order",
                order_id=oid,
            )
            return reply(
                "tracking",
                f"{oid} · {order['status'].replace('_', ' ').lower()}",
                order=order,
            )
        cart = await call("view_cart")
        items = cart["items"]
        if re.fullmatch(
            r"(?:hi+|hey+|hello+|hlo|hlk|hii|namaste|good (?:morning|afternoon|evening))(?: (?:there|genie|twiggy))?",
            text,
        ):
            if items:
                return reply(
                    "clarify",
                    f"Hi! You have {len(items)} selection(s) in your cart. Would you like to review it or change something?",
                    suggestions=["Review cart", "Clear cart"],
                )
            return reply(
                "clarify",
                f"Hi! I can look through open restaurants in {p.city}. What sounds good today?",
                suggestions=[
                    "Suggest something spicy",
                    "Find a light meal",
                    "Suggest a dessert",
                ],
            )
        if text in {"double it", "double that", "double the quantity"}:
            if len(items) != 1:
                return reply("clarify", "Which dish should I double?")
            text = f"make it {items[0]['quantity'] * 2}"
        if text in {"clear", "start over", "empty cart", "clear cart", "clear my cart"}:
            await call("edit_cart", clear=True)
            return reply("cleared", "Your cart is empty.")
        if re.fullmatch(
            r"(?:please |order |get me )?(?:my |the |my last )?(?:usual|reorder|same as last time|last order)(?: please)?",
            text,
        ):
            last = next(
                (
                    o
                    for o in (await call("recent_orders"))["orders"]
                    if o["status"] != "CANCELLED"
                ),
                None,
            )
            if not last:
                return reply(
                    "clarify", "No past order yet. Which dish would you like to try?"
                )
            if items or len(last["cart"]["items"]) != 1:
                return reply(
                    "clarify",
                    "I can repeat one dish into an empty cart. Which dish should I use?",
                )
            x = last["cart"]["items"][0]
            recheck = (
                {
                    k: prior["plan"][k]
                    for k in ("exclude_allergens", "diet", "max_total", "max_eta")
                }
                if prior
                else {}
            )
            await call(
                "add_to_cart", dish_id=x["id"], quantity=x["quantity"], **recheck
            )
            return await preview()
        text = normalize_request(text)
        if items and re.fullmatch(
            r"(?:make (?:it|that) |a little )?(?:less spicy|mild|milder)", text
        ):
            text = "swap for something less spicy"
        if (
            re.search(
                r"\b(?:famous|known for|signature|speciality|specialty|iconic)\b", text
            )
            and ("hyderabad" in text or (p.city == "Hyderabad" and "here" in text))
            and re.match(r"^(what|which|tell me|do you know|why|how)", text)
            and "biryani" not in text
        ):
            return reply(
                "info",
                "Hyderabad is famous for Hyderabadi biryani. Shall I check the biryanis available in your delivery city, "
                + p.city
                + "?",
                suggestions=["Suggest biryani"],
                search_prompt=save_offer(row["revision"], {"search_only": True}),
            )
        personal = text in {
            "suggest from my favourites",
            "suggest from my favorites",
            "personal picks",
            "what do i usually like",
            "suggest my usual",
            "my favourites",
            "my favorites",
            "my personal picks",
        }
        if personal and items:
            return reply(
                "clarify",
                "You already have a cart. Would you like to review it first?",
                suggestions=["Review cart", "Clear cart"],
            )
        wanted = [] if personal or adjust else multi.foods(text, parse)
        if wanted:
            whole = parse(text)
            names = [multi.label(plan) for _, plan in wanted]
            limit = cap(whole["max_total"], cart["budget"], p.budget)
            picks = None
            if not items:
                picks = await multi.find(call, whole, wanted, limit)
            if picks:
                state.clear()
                for dish, quantity in picks:
                    await call(
                        "add_to_cart",
                        dish_id=dish["id"],
                        quantity=quantity,
                        max_total=whole["max_total"],
                        **{
                            k: whole[k]
                            for k in ("exclude_allergens", "diet", "max_eta")
                        },
                    )
                return await preview()
            why = (
                "Your cart already has a dish, so I’ll take these one at a time."
                if items
                else f"No single open restaurant in {p.city} has {' and '.join(names)} within your limits, and a cart holds one restaurant."
            )
            return reply(
                "clarify",
                f"{why} Which should I find first?",
                suggestions=[f"Suggest {n}" for n in names],
            )
        snack = bool(re.search(SNACK, text))
        # Listing labels for an existing selection is a read-only question.
        labels_only = bool(
            (items or packet.get("picks"))
            and re.search(r"\ballergens?\b", text)
            and re.match(
                r"^(what|which|does|do |list|tell|show|any |are |can you)", text
            )
        )
        plan = parse(re.sub(r"\ballergens?\b", "labels", text) if labels_only else text)
        if labels_only and (
            plan["exclude_allergens"]
            or plan["max_total"] is not None
            or plan["diet"]
            or plan["max_eta"]
        ):
            return reply(
                "clarify",
                "Please use Preferences to set any allergy and then request a fresh search with your limits.",
            )
        words = plan["query"].split()
        if (
            prior
            and "biryani" in prior["plan"]["query"].split()
            and len(words) == 1
            and words[0] in {"paneer", "chicken", "mutton", "egg", "dum"}
            and not re.search(
                r"\b(anything else|something else|different dish|instead of biryani)\b",
                text,
            )
        ):
            words.append("biryani")
            plan["query"] = " ".join(words)
        regional = (
            p.city == "Hyderabad" and "biryani" in words and "hyderabadi" in words
        )
        # The only literal "Hyderabadi" name in this catalogue contains chicken.
        # Treat a broad city request as a style, keeping explicitly named ingredients.
        if regional and "chicken" not in words:
            plan["query"] = " ".join(w for w in words if w != "hyderabadi")
        local_lunch = (
            p.city == "Hyderabad"
            and not prior
            and not items
            and re.fullmatch(r"(?:suggest |find )?(?:a )?lunch(?: under ₹?\d+)?", text)
        )
        original_plan = plan.copy()
        if (
            not items
            and prior
            and re.fullmatch(
                r"make (it|that) (?:one|two|three|four|five|six|ten|\d+)", text
            )
        ):
            text = "suggest " + text
        if (
            prior
            and not items
            and re.fullmatch(r"(?:actually )?₹?\d{2,5}(?: rupees)?", text)
        ):
            plan["max_total"] = int(re.search(r"\d+", text)[0])
        if prior and (
            amount := re.search(
                r"\b(?:change|increase|raise|lower|reduce|set|update|adjust) (?:my |the )?budget (?:to )?₹?(\d{1,6})",
                text,
            )
        ):
            plan["max_total"] = int(amount[1])
        if not adjust and not personal and (amb := meal.ambiguity(text, plan, prior)):
            combined, snack = meal.merge(plan, prior, text, snack, None)
            meal.capture(state, combined, snack, text, None, prior)
            return amb
        different = bool(
            prior
            and re.search(
                r"\b(something different|anything different|other options|other dishes|something else|anything else|different dish)\b",
                text,
            )
        )
        suggestion = None
        # Exact cart edits, checkout and high-risk writes remain local.
        local_edit = re.match(
            r"^(make (?:it|that) (?:[0-9]+|one|two|three|four|five|six|ten|do|ek|teen)$|set to |remove |delete |change to |swap |replace |yes\b|nope\b)",
            text,
        )
        if (
            use_model
            and not local_edit
            and not personal
            and not different
            and not local_lunch
        ):
            context = planner.context(items, packet)
            if prior:
                context["previous_search"] = {
                    k: prior["plan"][k]
                    for k in (
                        "quantity",
                        "query",
                        "min_spice",
                        "max_spice",
                        "max_total",
                        "max_eta",
                        "cuisine",
                    )
                }
            decision = await planner.propose(original, context)
            await emit("planner", decision.status())
            if labels_only:
                item = (
                    decision.value.item_number
                    if isinstance(decision.value, planner.Question)
                    else None
                )
                return ai_menu.facts(
                    planner.Question(topic="allergens", item_number=item),
                    cart,
                    packet,
                    row["revision"],
                )
            if (
                isinstance(decision.value, planner.Question)
                and decision.value.topic == "clarify"
                and (
                    plan["exclude_allergens"]
                    or plan["diet"]
                    or plan["max_total"] is not None
                )
            ):
                merged, snack = meal.merge(plan, prior, text, snack, None)
                meal.capture(state, merged, snack, text, None, prior)
                return reply(
                    "clarify",
                    "Which dish or cuisine should I look for with those preferences?",
                    suggestions=["Suggest a dosa", "Suggest an evening snack"],
                )
            if isinstance(decision.value, planner.Question):
                if decision.value.topic == "order_status":
                    recent = (await call("recent_orders"))["orders"]
                    if not recent:
                        return reply("info", "There are no orders on this account yet.")
                    latest = await call("track_order", order_id=recent[0]["order_id"])
                    return reply(
                        "tracking",
                        f"Your most recent order is {latest['status'].replace('_', ' ').lower()}.",
                        order=latest,
                    )
                if packet.get("picks") and (
                    plan["exclude_allergens"]
                    or plan["diet"]
                    or plan["max_total"] is not None
                    or plan["max_eta"]
                ):
                    # Do not reissue approval for old picks when the user adds a new limit.
                    return reply(
                        "clarify",
                        "I paused the previous choices because the requirements may have changed. Can you name the dish and your limits together?",
                    )
                return ai_menu.facts(decision.value, cart, packet, row["revision"])
            suggestion = decision.value
            if suggestion:
                snack = snack or suggestion.snack

        if (
            not suggestion
            and packet.get("picks")
            and re.fullmatch(
                r"(?:which|what)(?: one)?(?: of (?:these|those|them))? (?:is |arrives |comes )?(?:the )?(?:quickest|fastest|soonest|cheapest|least expensive|mildest|least spicy)",
                text,
            )
        ):
            topic = (
                "price"
                if re.search("cheapest|expensive", text)
                else "spice"
                if re.search("spicy|mildest", text)
                else "eta"
            )
            return ai_menu.facts(
                planner.Question(topic=topic), cart, packet, row["revision"]
            )
        if labels_only:
            return ai_menu.facts(
                planner.Question(topic="allergens"), cart, packet, row["revision"]
            )
        is_edit = bool(
            items
            and re.match(
                r"^(make (?:it|that) |change to |set to |remove |delete |swap |replace )",
                text,
            )
        )
        has_signal = (
            meal.signal(plan, text, snack)
            or (
                prior
                and re.search(r"same choices|^make it|instead|again|cheaper", text)
            )
            or personal
            or different
            or adjust
            or suggestion
        )
        if prior and not has_signal and not is_edit and not local_edit:
            return reply(
                "clarify",
                "Would you like to change the dish, price or spice level?",
                suggestions=["Show the same choices", "Suggest an evening snack"],
            )
        if not is_edit:
            plan, snack = meal.merge(plan, prior, text, snack, adjust)
        if personal:
            suggestion = meal.from_history(plan)
            if suggestion is None:
                return reply(
                    "clarify",
                    "I don’t have any remembered deliveries yet. What are you in the mood for?",
                    suggestions=["Suggest a dosa", "Suggest an evening snack"],
                )
            plan.update(query="", cuisine=None, restaurant=None)
            snack = False
        if suggestion:
            qty_user = plan["quantity"]
            plan = planner.restrict(plan, suggestion)
            if not personal:
                plan = meal.forget_dish(plan, prior, text)
            if re.search(
                r"\b(only one|one serving|just one|for one|make it one|make it 1)\b",
                text,
            ):
                plan["quantity"] = qty_user
            if plan["min_spice"] > plan["max_spice"]:
                return reply("clarify", "Would you like a mild dish or a spicy one?")
        # Older saved plans and model replies may represent sweets as a cuisine.
        if (plan["cuisine"] or "").lower() == "desserts":
            plan["cuisine"] = None
            if "dessert" not in plan["query"].split():
                plan["query"] = (plan["query"] + " dessert").strip()
        dessert = "dessert" in plan["query"].split()
        biryani = "biryani" in plan["query"].split()
        if biryani:
            snack = False
            if (
                "biryani" in original_plan["query"].split()
                and not original_plan["cuisine"]
            ):
                plan["cuisine"] = None
        if not is_edit and has_signal:
            meal.capture(state, plan, snack, text, adjust, prior)
            if personal:
                state["personal"] = True
        if (
            not suggestion
            and not is_edit
            and not local_edit
            and (
                adjust
                or (prior and has_signal and not re.match(r"^(order|add)\b", text))
                or meal.natural_sort(text) != "relevance"
            )
        ):
            suggestion = planner.Search(sort_by=meal.natural_sort(text))
        # Broad requests offer several catalogue choices. A specific order
        # with an explicit quantity still follows the normal cart preview path.
        if (
            biryani
            and not is_edit
            and not items
            and plan["quantity"] == 1
            and (
                plan["query"] == "biryani"
                or not re.search(r"\b(order|add|get me)\b", text)
            )
        ):
            suggestion = suggestion or planner.Search(sort_by=meal.natural_sort(text))
            if p.city == "Hyderabad" and plan["query"] == "biryani":
                suggestion.preferred = ["Hyderabadi Chicken Biryani"]
        if local_lunch:
            suggestion = planner.Search()
        assisted = suggestion is not None
        if (
            not is_edit
            and items
            and not adjust
            and (original_plan["exclude_allergens"] or original_plan["diet"])
            and not original_plan["query"]
            and not original_plan["cuisine"]
            and not snack
        ):
            safety = await call(
                "set_constraints",
                exclude_allergens=original_plan["exclude_allergens"],
                diet=original_plan["diet"],
                max_total=original_plan["max_total"],
                max_eta=original_plan["max_eta"],
            )
            if safety["removed"]:
                return reply(
                    "clarify",
                    "I removed items that conflict with your new limits. What would you like instead?",
                )
            return await preview()
        # A follow-up that changes just a limit is not an instruction to add
        # another serving of the previously mentioned dish.
        if (
            prior
            and items
            and not is_edit
            and not adjust
            and not snack
            and not original_plan["query"]
            and not original_plan["cuisine"]
            and (
                original_plan["max_total"] is not None
                or original_plan["max_eta"] is not None
            )
            and original_plan["min_spice"] == 0
            and original_plan["max_spice"] == 5
            and not re.search(
                r"\b(suggest|find|order|add|show|something|recommend)\b", text
            )
        ):
            if (
                cart["budget"] is not None
                and original_plan["max_total"] is not None
                and original_plan["max_total"] > cart["budget"]
            ):
                return reply(
                    "clarify",
                    f"Your cart still has a ₹{cart['budget']} limit. Would you like to change the cart budget?",
                    suggestions=["Change my cart budget", "Review cart"],
                )
            return await preview()
        egg = "egg" in plan["query"].split()
        qty = plan.pop("quantity")
        rid = plan.pop("restaurant")
        budget = plan.pop("max_total")
        edit = re.fullmatch(
            r"(?:make (?:it|that)|change to|set to) (\w+)(?: please)?", text
        )
        remove = text.startswith(("remove ", "delete "))
        swap = bool(items) and bool(
            re.search(r"\b(swap|replace|instead|less spicy|milder|cheaper)\b", text)
        )
        old = None
        if edit or remove or swap:
            options = (
                items
                if len(items) <= 1
                else [
                    i
                    for i in items
                    if any(
                        w in text.split()
                        for w in i["name"].lower().split()
                        if w in VOCAB
                    )
                ]
            )
            if len(options) != 1:
                return reply("clarify", "Which dish would you like to change?")
            old = options[0]
            if edit or remove:
                if edit and (edit[1].isdigit() or edit[1] in NUMBERS):
                    qty = int(edit[1]) if edit[1].isdigit() else NUMBERS[edit[1]]
                if edit and not (edit[1].isdigit() or edit[1] in NUMBERS):
                    return reply("clarify", "How many servings would you like?")
                changed = await call(
                    "edit_cart", dish_id=old["id"], quantity=0 if remove else qty
                )
                if state and changed["items"] and len(changed["items"]) == 1:
                    state["plan"]["quantity"] = changed["items"][0]["quantity"]
                return (
                    await preview()
                    if changed["items"]
                    else reply("cleared", "Removed. Your cart is empty.")
                )
            qty = old["quantity"]
            if "less spicy" in text or "mild" in text:
                if old["spice_level"] == 0:
                    return reply("refused", "This is already the lowest spice level.")
                plan.update(
                    min_spice=0,
                    max_spice=min(plan["max_spice"], old["spice_level"] - 1),
                )
        if (
            not assisted
            and not snack
            and not swap
            and not plan["query"]
            and not plan["cuisine"]
            and not rid
            and (
                plan["exclude_allergens"]
                or budget is not None
                or plan["max_eta"]
                or plan["diet"]
            )
            and (
                items
                or not re.search(
                    r"\b(order|add|lunch|food|meal|dinner|snack|breakfast|spicy|light|mild|teekha|tikha|khana|something|suggest|find|chahiye)\b",
                    text,
                )
            )
        ):
            constraints = await call(
                "set_constraints",
                max_total=budget,
                exclude_allergens=plan["exclude_allergens"],
                diet=plan["diet"],
                max_eta=plan["max_eta"],
            )
            if constraints["removed"]:
                return reply(
                    "clarify",
                    "I removed items that no longer fit: "
                    + ", ".join(constraints["removed"])
                    + ". What should I try instead?",
                )
            if constraints["cart"]["items"]:
                return await preview()
            return reply(
                "clarify",
                "I’ll keep those limits for this cart. What dish or cuisine would you like?",
            )
        if not (
            assisted
            or snack
            or rid
            or swap
            or plan["query"]
            or plan["cuisine"]
            or plan["diet"]
            or plan["min_spice"] > 1
            or plan["max_spice"] < 5
            or budget is not None
            or re.search(
                r"\b(breakfast|lunch|dinner|snack|recommend|surprise|khana)\b", text
            )
        ):
            return reply(
                "clarify",
                "What sounds good to you — a cuisine, a dish or a spice level?",
                suggestions=[
                    "Suggest a dosa",
                    "Find something spicy",
                    "Suggest a light lunch",
                ],
            )
        if items and (adjust or (different and not old)):
            if len(items) > 1:
                return reply(
                    "clarify",
                    "Your cart contains multiple dishes. Which dish should I change?",
                )
            old = items[0]
        if old and state:
            if is_edit:
                prev = prior["plan"]
                plan["exclude_allergens"] = normalize(
                    plan["exclude_allergens"] + prev["exclude_allergens"]
                )
                plan["diet"] = max([plan["diet"], prev["diet"]], key=meal.RANK.index)
                budget = cap(budget, prev["max_total"])
                plan["max_eta"] = cap(plan["max_eta"], prev["max_eta"])
                revised = dict(plan, restaurant=rid, max_total=budget, quantity=qty)
                meal.capture(state, revised, snack, text, None, prior)
            state["replacing"] = old["id"]
        remaining = cart["total"] - (old["subtotal"] if old else 0)
        limit = cap(budget, cart["budget"])
        if limit is not None and limit <= remaining:
            held = (
                f"Your cart already holds ₹{remaining} and the limit for this request is ₹{limit}, "
                "so there’s no budget left for that addition."
            )
            return reply(
                "refused",
                held + " Clear the cart to start a new order, or change the budget.",
                suggestions=["Clear cart", "Review cart", "Change my cart budget"],
            )
        max_price = (limit - remaining) // qty if limit is not None else None
        if "cheaper" in text and old:
            max_price = cap(max_price, old["price"] - 1)
        if remaining:
            if rid and rid != items[0]["restaurant_id"]:
                raise Rule("Clear the cart before switching restaurants.")
            rid = items[0]["restaurant_id"]
        plan["exclude_allergens"] = normalize(
            plan["exclude_allergens"] + cart["exclusions"]
        )
        plan["max_eta"] = cap(plan["max_eta"], cart["eta_limit"])
        if cart["requested_diet"]:
            ranks = ["nonveg", "eggetarian", "veg", "jain"]
            plan["diet"] = max(
                [plan["diet"] or "nonveg", cart["requested_diet"]], key=ranks.index
            )
        if not items and qty > 1 and limit is not None and state.get("plan"):
            smaller = await alternatives.smaller_portion(
                call, plan, state, row["revision"], qty, limit, rid, snack
            )
            if smaller:
                return smaller
        if not items and (egg or (snack and not plan["query"] and not plan["cuisine"])):
            picks = await shortlist(
                call, plan, limit, p, row["revision"], egg, snack, rid, qty
            )
            if picks:
                if (
                    budget is not None
                    and budget == limit
                    and re.search(r"\b(under|below|less than)\b", text)
                ):
                    picks["criteria"] = [
                        f"under ₹{limit + 1}"
                        if criterion == f"₹{limit} max"
                        else criterion
                        for criterion in picks.get("criteria", [])
                    ]
                if picks.get("kind") == "refused":
                    await meal.adjustments(call, picks, state, p, cart)
                return picks
            return reply(
                "refused",
                f"I couldn’t find a snack on our open {p.city} menus within those limits. Would you like to browse other dishes?",
            )
        if assisted:
            answer = await ai_menu.discover(
                call,
                plan,
                suggestion,
                limit,
                qty,
                rid,
                row["revision"],
                p,
                cart,
                old,
                remaining,
                max_price,
                skip=prior.get("shown", []) if different else (),
                local_lunch=bool(local_lunch),
            )
            if different and not answer:
                return reply(
                    "refused",
                    "I couldn’t find a different dish within those limits. Which preference would you like to edit?",
                )
            if answer:
                if regional and not any(
                    "Hyderabadi" in x["name"] for x in answer.get("choices", [])
                ):
                    answer["message"] = (
                        "The menu names only the chicken version “Hyderabadi”. These local biryanis fit your preferences. "
                        + answer["message"]
                    )
                if local_lunch and any(
                    "Biryani" in x["name"] for x in answer.get("choices", [])
                ):
                    answer["message"] = (
                        "I’ve included a local favourite, biryani. " + answer["message"]
                    )
                if personal:
                    answer["message"] = (
                        "From your past deliveries, checked against today’s menu. "
                        + answer["message"]
                    )
                return answer
            if personal:
                return reply(
                    "refused",
                    "Your previous dishes don’t fit today’s constraints. Would you like to try a new dish?",
                    suggestions=["Suggest an evening snack"],
                )
        result = await call("search_restaurants", **plan, max_price=max_price)
        candidates = [r for r in result["restaurants"] if not rid or rid == r["id"]]
        if not plan["query"] and not plan["cuisine"] and not rid:
            candidates.sort(key=lambda r: r["cuisine"] == "Desserts")
        if old:
            candidates.sort(key=lambda r: r["id"] != old["restaurant_id"])
        if "cheap" in text:
            candidates.sort(key=lambda r: r["min_price"])
        for r in candidates:
            menu = await call("get_menu", restaurant_id=r["id"], available_only=True)
            choices = [
                d
                for d in menu["dishes"]
                if (not old or d["id"] != old["id"])
                and dish_search.matches(d, plan["query"].split())
                and diet_ok(d, plan["diet"])
                and plan["min_spice"] <= d["spice_level"] <= plan["max_spice"]
                and (max_price is None or d["price"] <= max_price)
                and not set(d["allergens"]).intersection(plan["exclude_allergens"])
                and (not plan["max_eta"] or d["eta_minutes"] <= plan["max_eta"])
            ]
            # Use the search result when possible. Every choice is checked again on write.
            choices.sort(
                key=lambda d: (
                    d["id"] != r["recommended"]["id"],
                    -d["rating"],
                    d["price"],
                )
            )
            if not choices:
                continue
            d = choices[0]
            if (
                assisted
                or use_model
                or re.search(r"\b(?:suggest|recommend|ideas|options)\b", text)
                or re.match(
                    r"^(show|find|suggest|recommend|what|list|can you suggest)\b", text
                )
            ):
                return offer(d, r["name"], False)
            await call(
                "add_to_cart",
                dish_id=d["id"],
                quantity=qty,
                replace_dish_id=old["id"] if old else None,
                max_total=budget,
                **{k: plan[k] for k in ("exclude_allergens", "diet", "max_eta")},
            )
            return await preview()
        # Explain the gap without adding anything or raising a hard limit.
        # Limit this fallback to broad searches to preserve named dish requests.
        if (
            not items
            and not rid
            and qty == 1
            and not plan["query"]
            and not plan["cuisine"]
            and budget is not None
            and plan["min_spice"] >= 4
        ):
            lower_heat = {**plan, "min_spice": 1, "max_spice": 3}
            mild = (
                await call("search_restaurants", **lower_heat, max_price=max_price)
            )["restaurants"]
            # Search without the conversational price filter for comparison only.
            # The saved profile cap and all other constraints still apply.
            hot = (await call("search_restaurants", **plan))["restaurants"]
            floor = min((r["min_price"] for r in hot), default=None)
            ceiling = (
                f"under ₹{budget + 1}"
                if re.search(r"\b(under|below|less than)\b", text) and budget == limit
                else f"up to ₹{limit}"
            )
            intro = f"I couldn’t find a spicy dish {ceiling} in {p.city}."
            retry = None
            if floor is not None and floor > limit:
                intro += (
                    f" Spicy options that fit your other preferences start at ₹{floor}."
                )
                if not assisted:
                    prompt = f"Suggest something spicy up to ₹{floor}"
                    if plan["diet"]:
                        prompt += " " + plan["diet"]
                    if plan["exclude_allergens"]:
                        prompt += ", " + ", ".join(
                            "no " + a.replace("_", " ")
                            for a in plan["exclude_allergens"]
                        )
                    if plan["max_eta"]:
                        prompt += f" within {plan['max_eta']} minutes"
                    if plan["min_rating"]:
                        prompt += f" rated {plan['min_rating']}"
                    retry = {
                        "label": f"See spicy picks up to ₹{floor}",
                        "message": prompt,
                    }
            if mild:
                match = min(
                    mild, key=lambda r: (r["recommended"]["price"], -r["rating"])
                )
                dish = match["recommended"]
                answer = offer(dish, match["name"], True)
                answer["message"] = (
                    intro
                    + f" For ₹{dish['price']}, {match['name']} has {dish['name']} at spice {dish['spice_level']}/5, ready in about {dish['eta_minutes']} min. Would you like to try this milder option?"
                )
                answer["option_label"] = "Review " + dish["name"]
                answer["retry"] = retry
                return answer
            return reply(
                "refused",
                intro + " Your cart is unchanged. Would you like to adjust the search?",
                retry=retry,
            )
        if biryani:
            gap = await meal.biryani_gap(
                call, plan, state, p, cart, rid, qty, limit, remaining
            )
            if gap.get("alternatives"):
                gap["search_prompt"] = save_offer(
                    row["revision"],
                    {
                        "search_only": True,
                        "change": gap["alternatives"][0]["patch"],
                        "meal": state,
                    },
                )
            elif not items and not rid and state.get("plan"):
                return await alternatives.propose(
                    call, gap, plan, state, p, cart, row["revision"], qty, limit
                )
            elif gap.get("suggestions"):
                gap["search_prompt"] = save_offer(
                    row["revision"], {"search_only": True}
                )
            return gap
        if (plan["query"] or plan["cuisine"]) and not dessert:
            # Find a genuine alternative under identical constraints without changing the cart.
            # Keep a major ingredient or the requested staple when the exact dish is absent.
            shared = next(
                (
                    w
                    for w in ("chicken", "paneer", "rice", "dosa")
                    if w in plan["query"].split()
                ),
                "",
            )
            broader = {**plan, "query": shared, "cuisine": None}
            others = (await call("search_restaurants", **broader, max_price=max_price))[
                "restaurants"
            ]
            alt = next(
                (
                    r
                    for r in others
                    if r["cuisine"] != "Desserts"
                    and (
                        not shared or shared in r["recommended"]["name"].lower().split()
                    )
                    and (not rid or rid == r["id"])
                    and (not old or r["recommended"]["id"] != old["id"])
                ),
                None,
            )
            if alt:
                alternate = offer(alt["recommended"], alt["name"], True)
                await meal.adjustments(call, alternate, state, p, cart)
                return alternate
        if dessert:
            alternate = reply(
                "refused",
                f"Your cart is from {cart['restaurant_name']}, which has no dessert within your limits, "
                "and a cart holds one restaurant. Review it first or clear it to switch."
                if items
                else f"I couldn’t find a dessert within your limits on our open {p.city} menus.",
                suggestions=["Review cart", "Clear cart"] if items else [],
            )
            await meal.adjustments(call, alternate, state, p, cart)
            if not items and not rid and state.get("plan"):
                return await alternatives.propose(
                    call, alternate, plan, state, p, cart, row["revision"], qty, limit
                )
            return alternate
        note = (
            f" Your limit is ₹{limit} for the whole cart." if limit is not None else ""
        )
        if items and rid:
            note += f" This cart is tied to {cart['restaurant_name']}. You can browse that menu or clear the cart to switch restaurants."
        elif plan["query"] and not rid:
            wanted = plan["query"]
            matches = [
                d
                for d in dishes.values()
                if restaurants[d["restaurant_id"]]["city"] == p.city
                and restaurants[d["restaurant_id"]]["is_open"]
                and all(w in d["name"].lower().split() for w in wanted.split())
            ]
            if not matches:
                note += (
                    f" None of the open restaurants in this catalogue list {wanted}."
                )
            elif all(
                set(d["allergens"]).intersection(plan["exclude_allergens"])
                for d in matches
            ):
                note += " Every matching dish lists an allergen you excluded."
            elif all(
                not diet_ok(d, p.diet) or not diet_ok(d, plan["diet"]) for d in matches
            ):
                note += " The matching dishes conflict with your diet."
            elif limit is not None and min(x["price"] for x in matches) * qty > limit:
                note += f" Even the least expensive listed portion costs ₹{min(x['price'] for x in matches)}."
        if qty > 1:
            note += " Any total over ₹2,000 needs two approvals."
        alternate = reply(
            "refused",
            f"I checked the open menus we have in {p.city} and couldn’t find that combination.{note} Would you like to change your search?",
            suggestions=["Change my cart budget", "Suggest an evening snack"]
            if not items
            else ["Review cart", "Change my cart budget"],
        )
        await meal.adjustments(call, alternate, state, p, cart)
        return alternate
    except (Rule, ToolError, ValueError) as e:
        reason = str(e).split(": ", 1)[-1] if isinstance(e, ToolError) else str(e)
        return reply(
            "refused",
            reason
            if len(reason) < 180
            else "Please check the dish, quantity or filters.",
        )
