"""Small, testable language layer. Unrecognized free-form text can still go to Groq."""

import re
import unicodedata

# Replace longer phrases first. Keep original text for the transcript and model.
WORDS = {
    "एलर्जी": "allergy",
    "ఎలర్జీ": "allergy",
    "అలెర్జీ": "allergy",
    "సోయా": "soy",
    "గ్లూటెన్": "gluten",
    "వేరుశనగలు": "peanut",
    "వేరుశనగ": "peanut",
    "పల్లిలేకుండా": "no peanut",
    "अंडे के बिना": "no egg",
    "अंडा नहीं": "no egg",
    "मूंगफली": "peanut",
    "मूँगफली": "peanut",
    "मूंगफली के बिना": "no peanut",
    "मूंगफली के बगैर": "no peanut",
    "बिना मूंगफली": "no peanut",
    "मूंगफली नहीं": "no peanut",
    "बिना": "without",
    "नहीं चाहिए": "nahi",
    "मत डालना": "nahi",
    "के बिना": "ke bina",
    "अंडे": "egg",
    "अंडा": "egg",
    "अण्डा": "egg",
    "चिकन": "chicken",
    "मांस": "meat",
    "मटन": "mutton",
    "शाकाहारी": "vegetarian",
    "वेज": "veg",
    "जैन": "jain",
    "दूध": "milk",
    "सोया": "soy",
    "ग्लूटेन": "gluten",
    "कम मसालेदार": "mild",
    "कम तीखा": "mild",
    "तीखा नहीं": "mild",
    "ज्यादा तीखा नहीं": "mild",
    "हल्का": "mild",
    "हल्की": "mild",
    "तीखा": "spicy",
    "मसालेदार": "spicy",
    "चटपटा": "spicy",
    "डोसा": "dosa",
    "दोसा": "dosa",
    "इडली": "idli",
    "सांभर": "sambar",
    "बिरयानी": "biryani",
    "पनीर": "paneer",
    "मसाला": "masala",
    "चावल": "rice",
    "मिठाई": "dessert",
    "नाश्ता": "snack",
    "खाना": "food",
    "सुझाओ": "suggest",
    "बताओ": "suggest",
    "दिखाओ": "show",
    "मुझे": "suggest",
    "चाहिए": "please",
    "दो लोगों": "for two",
    "दो": "two",
    "एक": "one",
    "मिनट": "minutes",
    "रुपये": "rupees",
    "रुपए": "rupees",
    "बजट": "budget",
    "से कम": "se kam",
    "के अंदर": "ke andar",
    "के नीचे": "se kam",
    "तक": "ke andar",
    "के भीतर": "ke andar",
    "नहीं": "nahi",
    "वही": "same",
    "अभी": "now",
    "बदले": "instead",
    "सबसे सस्ता": "cheapest",
    "जल्दी": "fastest",
    "వేరుశెనగలు": "peanut",
    "వేరుశెనగ": "peanut",
    "వేరుసెనగలు": "peanut",
    "వేరుసెనగ": "peanut",
    "పల్లీలు": "peanut",
    "పల్లీ": "peanut",
    "పల్లిలు": "peanut",
    "లేకుండా": "ke bina",
    "వద్దు": "nahi",
    "ఉండకూడదు": "nahi",
    "కాకుండా": "nahi",
    "కావాలి": "please",
    "మాంసం": "meat",
    "మాంసాహారం": "nonveg",
    "చికెన్": "chicken",
    "మటన్": "mutton",
    "శాకాహారం": "vegetarian",
    "శాకాహారి": "vegetarian",
    "వెజ్": "veg",
    "జైన్": "jain",
    "పాలు": "milk",
    "గుడ్డు": "egg",
    "గుడ్లు": "egg",
    "ఎగ్": "egg",
    "కారం తక్కువగా": "mild",
    "కారం తగ్గించు": "mild",
    "కారం తక్కువ": "mild",
    "తక్కువ కారం": "mild",
    "కారం వద్దు": "mild",
    "ఎక్కువ కారం వద్దు": "mild",
    "కారంగా": "spicy",
    "కారం": "spicy",
    "దోసెలు": "dosa",
    "దోసె": "dosa",
    "దోస": "dosa",
    "ఇడ్లీ": "idli",
    "ఇడ్లి": "idli",
    "సాంబార్": "sambar",
    "బిర్యానీ": "biryani",
    "బిర్యాని": "biryani",
    "బిరియాని": "biryani",
    "బిరియానీ": "biryani",
    "హైదరాబాదీ": "hyderabadi",
    "హైదరాబాద్": "hyderabad",
    "హైదరాబాది": "hyderabadi",
    "हैदराबादी": "hyderabadi",
    "हैदराबाद": "hyderabad",
    "बिरियानी": "biryani",
    "పనీర్": "paneer",
    "మసాలా": "masala",
    "అన్నం": "rice",
    "చిరుతిండి": "snack",
    "స్నాక్స్": "snack",
    "టిఫిన్": "snack",
    "భోజనం": "food",
    "స్వీట్": "dessert",
    "సూచించు": "suggest",
    "చూపించు": "show",
    "చెప్పు": "suggest",
    "నాకు": "suggest",
    "రెండు": "two",
    "ఒకటి": "one",
    "నిమిషాల్లో": "minutes",
    "నిమిషాలలో": "minutes",
    "నిమిషాలు": "minutes",
    "నిమిషాల": "minutes",
    "రూపాయల": "rupees",
    "రూపాయలు": "rupees",
    "లోపల": "ke andar",
    "లోపు": "ke andar",
    "వరకు": "ke andar",
    "కంటే తక్కువ": "se kam",
    "బడ్జెట్": "budget",
    "మార్చు": "instead",
    "త్వరగా": "fastest",
    "చౌకగా": "cheapest",
}
PATTERN = re.compile(
    "|".join(re.escape(x) for x in sorted(WORDS, key=len, reverse=True))
)


def translate(text):
    s = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text.casefold()
    )
    s = PATTERN.sub(lambda m: " " + WORDS[m[0]] + " ", s)
    s = re.sub(r"\s+", " ", s).strip(" ।!?.,")
    for pattern, replacement in [
        (
            r"\b(?:palli(?:lu|la)?|verusenaga(?:lu)?|ground nuts?|mungphali|moongphali|mungfali|moongfali)\b",
            "peanut",
        ),
        (r"\b(?:guddu|gudlu|anda|ande)\b", "egg"),
        (r"\b(?:doodh|dudh)\b", "milk"),
        (r"\b(?:kuch aur|inkemaina|ఇంకేదైనా|कुछ और)\b", "something different"),
        (
            r"\b(?:ab |actually )?(?:do kar do|do kar dena|two instead|two please)\b",
            "make it two",
        ),
        (
            r"\b(?:kaaram|karam) (?:takkuva|thakkuva)(?:ga)?\b|\b(?:zyada|jyada) (?:teekha|tikha) nahi\b",
            "mild",
        ),
        (r"\b(?:karamga|kaaramga)\b", "spicy"),
        (
            r"\b(?:bina|without) (peanuts?|milk|gluten|soy|egg|chicken|mutton|meat|dairy)\b",
            r"no \1",
        ),
        (
            r"\b(peanuts?|milk|gluten|soy|egg|chicken|mutton|meat|dairy)\s+(?:bilkul )?(?:ke bina|nahi+n?|nhi|mat(?: daalna)?|lekunda|vaddu|oddu)\b",
            r"no \1",
        ),
        (
            r"\b(\d+)\s*(?:minutes?|mins?)\s*(?:ke andar|lo|lopu|mein|me|se kam)\b",
            r"\1 minutes",
        ),
        (
            r"(?:₹\s*|rs\.?\s*)?(\d+)\s*(?:(?:rs|rupaye|rupees|rupayalu)\s*)?(se kam|ke andar|tak|lopu|lopala)\b",
            lambda m: ("under " if m[2] == "se kam" else "up to ") + m[1],
        ),
        (r"\b(?:zyada|bahut) (?:teekha|tikha)\b", "spicy"),
        (r"\b(?:thoda|thora|konchem) (?:kam teekha|kam tikha)\b", "mild"),
        (r"\b(?:peanut|groundnut)[ -]free\b", "no peanut"),
        (r"\b(?:a bit |a little |slightly )?spicier\b", "spicy"),
        (r"\b(?:milder|mildly spiced)\b", "mild"),
        (r"\b(?:i have |my )(?:a )?budget (?:is |of )?(?:only )?", "budget "),
        (
            r"\b(?:actually|make it|change it to|change that to|increase it to|bring it down to)\s+₹?([1-9]\d{1,4})\b(?!\s*(?:min|second))",
            r"actually up to \1",
        ),
        (r"\b(?:idly|idlis)\b", "idli"),
    ]:
        s = re.sub(pattern, replacement, s)
    # Last explicit correction wins for the same dimension, keeping all exclusions.
    s = re.sub(r"spicy and not (?:that |too |very )?spicy", "mild", s)
    s = re.sub(
        r"(?:not (?:that|too|very|so|much|super|overly) spicy|not spicy|kam teekha|kam tikha)",
        "mild",
        s,
    )
    s = re.sub(r"\b(\d+),(?=\d{3}\b)", r"\1", s)
    s = re.sub(r"(?<=\d),(?!\d)", " ", s)
    return " ".join(s.split())


def correction(s, plan):
    parts = re.split(
        r"\b(?:actually|on second thought|i meant|instead make it|rather|scratch that|change that to)\b",
        s,
    )
    if len(parts) > 1:
        for clause in parts[1:]:
            if re.search(r"\b(spicy|teekha|tikha)\b", clause) and "mild" not in clause:
                plan.update(min_spice=4, max_spice=5)
            elif "mild" in clause:
                plan.update(min_spice=0, max_spice=2)
            if found := re.search(
                r"(under|below|up to|budget(?: of| is)?|₹)\s*₹?\s*(\d{1,6})\b(?!\s*min)",
                clause,
            ):
                plan["max_total"] = int(found[2]) - int(found[1] in ("under", "below"))
            if eta := re.search(r"(\d+)\s*min", clause):
                plan["max_eta"] = int(eta[1])
    if "medium spice" in s or "moderately spicy" in s:
        plan.update(min_spice=2, max_spice=3)
    return plan
