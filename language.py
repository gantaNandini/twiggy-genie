"""Normalize common dictation and typing variants before searching the menu."""

import re

# Keep corrections narrow. Arbitrary fuzzy substitutions in food names can be unsafe.
SPELLINGS = {
    "sncak": "snack",
    "sanck": "snack",
    "snak": "snack",
    "snaks": "snack",
    "snacks": "snack",
    "snac": "snack",
    "evng": "evening",
    "evning": "evening",
    "evenin": "evening",
    "spciy": "spicy",
    "spcy": "spicy",
    "spicey": "spicy",
    "spiccy": "spicy",
    "spicyy": "spicy",
    "midl": "mild",
    "mildd": "mild",
    "miled": "mild",
    "eggs": "egg",
    "eggless": "no egg",
    "peenuts": "peanuts",
    "peanutes": "peanuts",
    "peantus": "peanuts",
    "penuts": "peanuts",
    "biriyani": "biryani",
    "biriani": "biryani",
    "biryanee": "biryani",
    "biryaani": "biryani",
    "biriyanis": "biryani",
    "briyani": "biryani",
    "biryanis": "biryani",
    "dosas": "dosa",
    "lemonrice": "lemon rice",
    "chiken": "chicken",
    "chickn": "chicken",
    "chikcen": "chicken",
    "paneeer": "paneer",
    "hyd": "hyderabad",
    "idly": "idli",
    "idlis": "idli",
    "alergic": "allergic",
    "egitarian": "eggetarian",
    "anda": "egg",
    "ande": "egg",
    "birayni": "biryani",
    "biryaniii": "biryani",
    "biriyaniis": "biryani",
    "bryani": "biryani",
    "birynai": "biryani",
    "briyanis": "biryani",
    "chikn": "chicken",
    "murgh": "chicken",
    "murg": "chicken",
    "panir": "paneer",
    "panneer": "paneer",
    "panner": "paneer",
    "dosae": "dosa",
    "dosai": "dosa",
    "dosha": "dosa",
    "dosey": "dosa",
    "sambhar": "sambar",
    "sambaar": "sambar",
    "sambharidli": "idli sambar",
    "iddly": "idli",
    "idlys": "idli",
    "idlisambar": "idli sambar",
    "desert": "dessert",
    "desssert": "dessert",
    "deserts": "dessert",
    "sweets": "sweet",
    "mithaai": "mithai",
    "meetha": "mithai",
    "browny": "brownie",
    "brownies": "brownie",
    "choco": "chocolate",
    "gulabjamun": "gulab jamun",
    "jamuns": "jamun",
    "rasmalayi": "rasmalai",
    "panipuri": "pani puri",
    "golgappa": "pani puri",
    "golgappas": "pani puri",
    "puchka": "pani puri",
    "bhelpuri": "bhel puri",
    "pavbhaji": "pav bhaji",
    "vadapav": "vada pav",
    "puriyaan": "puri",
    "parathas": "paratha",
    "parantha": "paratha",
    "cholebhature": "chole bhature",
    "chili": "chilli",
    "kadhai": "kadai",
    "noodle": "noodles",
    "rolls": "roll",
    "salads": "salad",
    "shrimp": "prawn",
    "prawns": "prawn",
    "shrimps": "prawn",
    "khichadi": "khichdi",
    "poori": "puri",
    "puriya": "puri",
}
MEAT = r"(?:chicken|mutton|meats?|poultry|seafood|fish|prawns?|beef|pork|lamb|nonveg)"
NEGATIVE = r"(?:no|without|avoid|exclude|skip|except|not|bina|free of|can't have)"
SNACK = r"\b(?:snack|nashta|nasta|munchies|tea time|teatime|evening (?:bite|tiffin)|something to munch|quick bite|light bite)\b"


def normalize_food(text):
    text = text.casefold().replace("’", "'").replace("–", "-")
    text = re.sub(r"\b[a-z]+\b", lambda m: SPELLINGS.get(m[0], m[0]), text)
    text = re.sub(r"\bras[ -]+malai\b", "rasmalai", text)
    text = re.sub(r"\bgol[ -]+gapp(?:a|e|as)\b", "pani puri", text)
    return text


def normalize_request(text):
    text = normalize_food(text)
    text = re.sub(r"\bnon[ -]veg(?:etarian)?\b", "nonveg", text)
    text = re.sub(
        r"\b(?:do not|don't|dont|should not|shouldn't|must not|mustn't|cannot|can't|not|never)\s+(?:want|eat|like|include|give me|put|use|contain|add|have|prefer|with)\s+(?:any\s+)?",
        "no ",
        text,
    )
    text = (
        re.sub(
            r"\b(?:not (?:that|too|very|so|much|super|overly)|low) spicy\b",
            "mild",
            text,
        )
        if not re.search(r"\b(?:swap|replace|make it|make that)\b", text)
        else text
    )
    text = re.sub(r"\b(?:meat[ -]free|no nonveg)\b", "no meat", text)
    return text


def ignore_meat_terms(text):
    """A negated list is a filter, never a list of query words."""
    term = rf"(?:(?:any|all|any kind of)\s+)?{MEAT}\b"
    listing = rf"\b{NEGATIVE}\s+{term}(?:\s*(?:,\s*(?:and |or )?|\s+(?:or|and)\s+|/)\s*{term})*"
    text, n = re.subn(listing, "no meat", text)
    return text, bool(n)
