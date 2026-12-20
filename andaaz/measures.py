"""Turns dadi's "andaaz" (thoda sa, ek mutthi, chutki bhar...) into real estimates.

This table is the agent's grounding: instead of letting the model invent numbers,
the Strands agent calls `estimate_quantity` (see agent.py), which looks up here.
Every number is a home-kitchen estimate and is always shown as one in the UI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict

# --- What kind of ingredient is it? -------------------------------------------------

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "aromatic": ["adrak", "adarak", "ginger", "lehsun", "garlic", "hari mirch", "green chilli", "green chillies", "pudina",
                 "mint", "tulsi", "kadi patta", "curry leaves"],
    "spice": [
        "chai patti", "tea leaves", "elaichi", "ilaychi", "elaychi", "cardamom", "namak", "salt", "haldi", "turmeric", "mirch", "chilli",
        "chili", "jeera", "cumin", "dalchini", "cinnamon", "laung", "clove", "kesar",
        "saffron", "jaiphal", "nutmeg", "masala", "hing", "ajwain", "saunf", "fennel",
        "pepper", "kali mirch", "adrak powder", "sonth", "baking soda", "soda",
    ],
    "fat": ["makhan ka", "ghee", "ghi", "oil", "tel", "butter", "makhan", "makkhan", "malai"],
    "sweetener": ["cheeni", "chini", "sugar", "shakkar", "gud", "gur", "jaggery", "shahad", "honey", "mishri", "boora"],
    "liquid": ["doodh", "milk", "paani", "pani", "water", "cream", "dahi", "curd", "chai", "kewra", "gulab jal", "rose water"],
    "nuts": [
        "kaju", "cashew", "badam", "almond", "kishmish", "raisin", "pista", "pistachio",
        "akhrot", "walnut", "makhane", "makhana", "chironji", "dry fruit", "dryfruit", "nuts", "meva", "mewa",
        "moongphali", "peanut",
    ],
    "flour": ["atta", "aata", "maida", "meda", "besan", "sooji", "suji", "rava", "flour", "chawal ka aata", "makki",
              # dry powders are measured by weight too
              "milk powder", "baking powder", "cocoa powder", "cocoa", "custard powder", "corn flour", "cornflour",
              "coffee powder", "powdered sugar", "icing sugar"],
    "produce": [
        "gajar", "carrot", "aloo", "potato", "pyaaz", "onion", "tamatar", "tomato", "matar", "peas",
        "methi", "palak", "sarson", "adrak", "adarak", "ginger", "lehsun", "garlic", "dhaniya", "coriander",
        "mooli", "radish", "shakarkandi", "sweet potato", "til", "sesame", "bathua", "nariyal", "coconut",
    ],
    "khoya": ["mawa", "khoya", "khoa", "paneer", "milk solids"],
}


def categorize(ingredient: str) -> str:
    text = ingredient.lower()
    # longest keyword first so "kali mirch" beats "mirch", "chawal ka aata" beats "aata"
    best: tuple[int, str] | None = None
    for category, words in CATEGORY_KEYWORDS.items():
        for w in words:
            if re.search(rf"\b{re.escape(w)}", text) and (best is None or len(w) > best[0]):
                best = (len(w), category)
    return best[1] if best else "other"


# --- What does the vague phrase mean? -----------------------------------------------

@dataclass
class Estimate:
    phrase: str
    ingredient: str
    category: str
    quantity: str           # human friendly, e.g. "1/2 tsp" or "2-3 tbsp"
    metric: str             # e.g. "~2 g" or "~30 ml"
    confidence: str         # "low" | "medium" | "high"
    note: str               # why, and how to adjust

    def to_dict(self) -> dict:
        return asdict(self)


# phrase pattern -> canonical measure key. Order matters (more specific first).
PHRASES: list[tuple[str, str]] = [
    (r"chutki|pinch|chimti", "pinch"),
    (r"mutthi|muthi|mutti|handful|haath bhar", "handful"),
    (r"katori|katoree|bowl", "katori"),
    (r"glass|gilas", "glass"),
    (r"cup|kap\b|pyala|pyaala", "cup"),
    (r"karchi|kadchi|ladle", "ladle"),
    (r"bada chammach|bada chamach|bade chammach|bade chamach|badi chammach|serving spoon", "bigspoon"),
    (r"tukda|tukde|gaanth|piece", "piece"),
    (r"chhota chammach|chota chammach|chhoti chammach|chai (?:wala |ka )?chammach|teaspoon|tsp", "tsp"),
    (r"chh?ot[ia] chamm?a?ch|chh?ote chamm?a?ch|teaspoon|\btsp\b|small spoon", "tsp"),
    (r"chammach|chamach|chamcha|spoon|tbsp|tablespoon", "spoon"),
    (r"bahut (?:saara|sara|zyada|jyada)|bharpoor|bharpur|lots|plenty|khoob", "lots"),
    (r"thoda (?:zyada|jyada)|thoda adhik|a bit more", "bit_more"),
    (r"thoda(?: sa| si)?|thodi(?: si)?|thora(?: sa)?|toora|zara sa|jara sa|little|a bit", "little"),
    (r"swaad anusaar|swad anusar|swaad ke hisaab|taste ke hisaab|to taste|as per taste|andaaz se|andaz se|andaje se|jitna chahiye|jitna lage", "to_taste"),
    (r"do[- ]teen|2[- ]3|two[- ]three|ek do|1[- ]2", "few"),
]

# (measure key, category) -> (quantity, metric, confidence, note)
TABLE: dict[tuple[str, str], tuple[str, str, str, str]] = {
    ("pinch", "spice"): ("1/8 tsp", "~0.5 g", "high", "A pinch is what fits between thumb and two fingers."),
    ("pinch", "other"): ("1/8 tsp", "~0.5 g", "medium", "A pinch is what fits between thumb and two fingers."),
    ("little", "spice"): ("1/2 tsp", "~1-2 g", "medium", "Start with 1/2 tsp, taste, and add more if you want."),
    ("little", "fat"): ("1-2 tbsp", "~15-25 g", "medium", "Enough to coat the pan. Halwa usually takes more ghee later."),
    ("little", "sweetener"): ("2-3 tbsp", "~25-40 g", "low", "Add gradually and taste; sweetness is very personal."),
    ("little", "liquid"): ("1/4 cup", "~60 ml", "medium", "Add a splash at a time until it looks right."),
    ("little", "nuts"): ("2 tbsp", "~15 g", "medium", "A small sprinkle for garnish."),
    ("little", "flour"): ("2 tbsp", "~15 g", "low", "Add slowly; it thickens fast."),
    ("little", "produce"): ("1 small handful", "~50 g", "low", "Roughly one small piece or a small handful."),
    ("little", "other"): ("1 tsp", "~5 g", "low", "Generic small amount; ask the cook to confirm."),
    ("bit_more", "spice"): ("1 tsp", "~2-3 g", "low", "A little more than 'thoda'."),
    ("bit_more", "fat"): ("3 tbsp", "~40 g", "low", "A little more than 'thoda'."),
    ("bit_more", "sweetener"): ("1/4 cup", "~50 g", "low", "A little more than 'thoda'; taste as you go."),
    ("bit_more", "liquid"): ("1/2 cup", "~120 ml", "low", "A little more than 'thoda'."),
    ("bit_more", "other"): ("2 tsp", "~10 g", "low", "A little more than 'thoda'."),
    ("little", "khoya"): ("1/4 cup", "~50 g", "medium", "A small fistful of crumbled mawa. More makes it richer."),
    ("handful", "khoya"): ("1/2 cup", "~75 g", "medium", "One handful of crumbled mawa."),
    ("handful", "nuts"): ("1/4 cup", "~30 g", "high", "One adult handful of chopped dry fruit is about 30 g."),
    ("handful", "produce"): ("1/2 cup", "~40 g", "medium", "One loose handful."),
    ("handful", "flour"): ("1/4 cup", "~30 g", "medium", "One handful."),
    ("handful", "other"): ("1/4 cup", "~30 g", "medium", "One adult handful."),
    ("katori", "liquid"): ("3/4 cup", "~150 ml", "high", "A standard steel katori holds about 150 ml."),
    ("katori", "sweetener"): ("3/4 cup", "~150 g", "medium", "A steel katori of sugar is about 150 g."),
    ("katori", "flour"): ("3/4 cup", "~90 g", "medium", "A steel katori of flour or suji is about 90 g."),
    ("katori", "nuts"): ("3/4 cup", "~90 g", "medium", "A steel katori of dry fruit is about 90 g."),
    ("katori", "other"): ("3/4 cup", "~150 ml", "medium", "A standard steel katori holds about 150 ml."),
    ("glass", "liquid"): ("1 cup", "~250 ml", "high", "A regular steel glass is about 250 ml."),
    ("glass", "other"): ("1 cup", "~250 ml", "medium", "A regular steel glass is about 250 ml."),
    ("cup", "liquid"): ("1 cup", "~240 ml", "high", "Standard cup."),
    ("cup", "other"): ("1 cup", "~240 ml", "medium", "Standard cup; dry ingredients vary by weight."),
    # dry foods are measured by weight, not ml
    ("cup", "sweetener"): ("1 cup", "~200 g", "medium", "A cup of sugar is about 200 g."),
    ("cup", "flour"): ("1 cup", "~120 g", "medium", "A cup of flour, spooned in loosely, is about 120 g."),
    ("cup", "nuts"): ("1 cup", "~120 g", "medium", "A cup of chopped dry fruit is about 120 g."),
    ("cup", "khoya"): ("1 cup", "~150 g", "medium", "A cup of crumbled mawa is about 150 g."),
    ("spoon", "sweetener"): ("1 tbsp", "~12 g", "medium", "A regular eating spoon of sugar is about 12 g."),
    ("spoon", "flour"): ("1 tbsp", "~8 g", "medium", "A regular eating spoon of flour is about 8 g."),
    ("spoon", "nuts"): ("1 tbsp", "~8 g", "medium", "A spoonful of chopped dry fruit."),
    ("bigspoon", "sweetener"): ("1 1/2 tbsp", "~18 g", "medium", "A bada chammach (serving spoon) of sugar."),
    ("bigspoon", "flour"): ("1 1/2 tbsp", "~12 g", "medium", "A bada chammach (serving spoon) of flour."),
    ("tsp", "sweetener"): ("1 tsp", "~4 g", "high", "A chhoti chammach of sugar."),
    ("tsp", "flour"): ("1 tsp", "~3 g", "high", "A chhoti chammach of flour."),
    ("ladle", "fat"): ("3 tbsp", "~40 g", "medium", "One karchi (ladle)."),
    ("bigspoon", "fat"): ("1 1/2 tbsp", "~20 g", "medium", "A bada chammach (serving spoon) holds about 1 1/2 tbsp."),
    ("bigspoon", "other"): ("1 1/2 tbsp", "~22 ml", "medium", "A bada chammach (serving spoon) holds about 1 1/2 tbsp."),
    ("piece", "aromatic"): ("1 inch piece", "~10 g", "medium", "A thumb-sized piece."),
    ("piece", "fat"): ("1 tbsp", "~15 g", "low", "One small block, like a butter pat."),
    ("piece", "other"): ("1 piece", "-", "medium", "One piece."),
    ("little", "aromatic"): ("1 tsp, chopped", "~5 g", "medium", "A small amount, finely chopped or grated."),
    ("few", "aromatic"): ("2-3", "-", "high", "Two or three."),
    ("ladle", "other"): ("3 tbsp", "~45 ml", "medium", "One serving spoon / karchi."),
    ("tsp", "spice"): ("1 tsp", "~2-3 g", "high", "One small (chai) spoon."),
    ("tsp", "other"): ("1 tsp", "~5 ml", "high", "One small (chai) spoon."),
    ("spoon", "spice"): ("1 tsp", "~2-3 g", "low", "'Chammach' with spices usually means a small spoon."),
    ("spoon", "other"): ("1 tbsp", "~15 ml", "medium", "A regular eating spoon is roughly 1 tbsp."),
    ("lots", "fat"): ("1/2 cup", "~100 g", "low", "Halwa-style 'bharpoor ghee'. Reduce if you like it lighter."),
    ("lots", "nuts"): ("1/2 cup", "~60 g", "low", "Generous garnish."),
    ("lots", "sweetener"): ("3/4 cup", "~150 g", "low", "Very sweet; taste first."),
    ("lots", "liquid"): ("1 L", "~1 L", "low", "Enough to cover the main ingredient fully."),
    ("lots", "other"): ("1 cup", "~200 g", "low", "A generous amount; ask the cook to confirm."),
    ("to_taste", "spice"): ("start with 1/4 tsp", "~1 g", "low", "Dadi means 'by feel'. Start small, taste, adjust."),
    ("to_taste", "sweetener"): ("start with 1/2 cup per kg of main ingredient", "~100 g/kg", "low", "Taste after it dissolves and adjust."),
    ("to_taste", "other"): ("start small and taste", "-", "low", "Dadi means 'by feel'. Start small, taste, adjust."),
    ("few", "spice"): ("2-3 pieces", "-", "high", "e.g. 2-3 elaichi pods, crushed."),
    ("few", "other"): ("2-3", "-", "high", "Two or three pieces."),
}

# Fallbacks: a category we have no row for borrows from a similar one.
CATEGORY_FALLBACK = {"aromatic": "other", "spice": "other", "fat": "other", "sweetener": "other", "liquid": "other",
                     "nuts": "other", "flour": "other", "produce": "other", "khoya": "other", "other": "other"}


def measure_key(phrase: str) -> str | None:
    text = phrase.lower()
    for pattern, key in PHRASES:
        if re.search(pattern, text):
            return key
    return None


def estimate(phrase: str, ingredient: str) -> Estimate:
    """Best-guess real measurement for a vague phrase and an ingredient."""
    category = categorize(ingredient)
    key = measure_key(phrase)
    if key is None:
        return Estimate(phrase, ingredient, category, "unknown", "-", "low",
                        "Phrase not recognised. Ask the cook, or estimate from the step's context.")
    row = TABLE.get((key, category)) or TABLE.get((key, CATEGORY_FALLBACK[category]))
    if row is None:  # e.g. ("pinch","fat") -> try generic
        row = TABLE.get((key, "other"))
    if row is None:
        return Estimate(phrase, ingredient, category, "unknown", "-", "low",
                        "No rule for this combination. Ask the cook.")
    qty, metric, conf, note = row
    if category == "flour" and "of flour" in note and not re.search(
            r"\b(?:atta|aata|maida|meda|besan|flour|chawal ka aata|makki)\b", ingredient.lower()):
        note = note.replace("of flour", f"of {_powder_name(ingredient)}")  # powdered sugar is not flour
    return Estimate(phrase, ingredient, category, qty, metric, conf, note)


def _powder_name(ingredient: str) -> str:
    text = ingredient.lower()
    for w in sorted(CATEGORY_KEYWORDS["flour"], key=len, reverse=True):
        if re.search(rf"\b{re.escape(w)}", text):
            return w
    return "it"


# --- "do cup", "aadha katori", "do teen chammach": how many of the measure -----------------

QUARTER = re.compile(r"chauthai|chothai|chawth|chautha|chauthaai|\bpaav\b|\bpav\b|quarter", re.I)
COUNT_WORDS = {"ek": 1, "do": 2, "doo": 2, "teen": 3, "tin": 3, "aadhe": 0.5, "adhe": 0.5, "adhi": 0.5, "char": 4, "chaar": 4, "paanch": 5, "chhe": 6, "aadha": 0.5,
               "aadhi": 0.5, "adha": 0.5, "dedh": 1.5, "dhai": 2.5, "half": 0.5, "one": 1, "two": 2, "three": 3}
_COUNT_RE = re.compile(r"^\s*((?:\d+(?:\.\d+)?|" + "|".join(COUNT_WORDS) + r")(?:\s*(?:-|se)?\s*(?:\d+|"
                       + "|".join(COUNT_WORDS) + r"))?)\s+", re.I)


def count_of(phrase: str) -> tuple[float, float] | None:
    """'do cup' -> (2, 2), 'do teen chammach' -> (2, 3), 'ek chauthai cup' -> (0.25, 0.25), 'cup' -> None."""
    if QUARTER.search(phrase):
        return (0.25, 0.25)
    m = _COUNT_RE.match(phrase.lower())
    if not m:
        return None
    nums = [float(w) if w[0].isdigit() else COUNT_WORDS[w] for w in re.findall(r"\d+(?:\.\d+)?|[a-z]+", m.group(1))
            if w[0].isdigit() or w in COUNT_WORDS]
    if not nums:
        return None
    return (nums[0], nums[-1])


def _frac(x: float) -> str:
    from fractions import Fraction
    f = Fraction(x).limit_denominator(4)
    whole, rest = divmod(f.numerator, f.denominator)
    if rest == 0:
        return str(whole)
    return (f"{whole} " if whole else "") + f"{rest}/{f.denominator}"


def _parse_num(text: str) -> float | None:
    from fractions import Fraction
    try:
        return float(sum(Fraction(p) for p in text.split()))
    except (ValueError, ZeroDivisionError):
        return None


_UNITS_PLURAL = {"cup": "cups"}


def scale(quantity: str, metric: str, lo: float, hi: float) -> tuple[str, str]:
    """Multiply a table quantity by her count: ('3/4 cup', '~150 g') x 2 -> ('1 1/2 cups', '~300 g')."""
    if lo == hi == 1:
        return quantity, metric
    m = re.match(r"^(\d+(?: \d+/\d+|/\d+)?)(?:-(\d+(?: \d+/\d+|/\d+)?))?\s+(\S.*)$", quantity)
    if not m or quantity.startswith("start"):
        return quantity, metric
    a = _parse_num(m.group(1))
    b = _parse_num(m.group(2)) if m.group(2) else a
    unit = m.group(3)
    if a is None or b is None:
        return quantity, metric
    q_lo, q_hi = a * lo, b * hi
    if unit.split()[0] in _UNITS_PLURAL and q_hi > 1:
        unit = _UNITS_PLURAL[unit.split()[0]] + unit[len(unit.split()[0]):]
    # "3-4 1/2 tbsp" reads like 3 and 4.5 or 3-4 and a half: say "3 to 4 1/2 tbsp"
    dash = " to " if " " in _frac(q_lo) + _frac(q_hi) else "-"
    qty = f"{_frac(q_lo)}{dash}{_frac(q_hi)} {unit}" if q_lo != q_hi else f"{_frac(q_lo)} {unit}"
    mm = re.match(r"^~(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?\s*(\S+)$", metric or "")
    if mm:
        ma, mb = float(mm.group(1)), float(mm.group(2) or mm.group(1))
        m_lo, m_hi = round(ma * lo), round(mb * hi)
        metric = f"~{m_lo}-{m_hi} {mm.group(3)}" if m_lo != m_hi else f"~{m_lo} {mm.group(3)}"
    return qty, metric


def find_phrases(text: str) -> list[tuple[str, str]]:
    """Vague-amount phrases present in a transcript, as (matched words, measure key), first match per key."""
    out, seen = [], set()
    low = text.lower()
    for pattern, key in PHRASES:
        m = re.search(pattern, low)
        if m and key not in seen:
            seen.add(key)
            out.append((m.group(0), key))
    return out


def describe(key: str) -> str:
    """'spice: 1/2 tsp; fat: 1-2 tbsp; ...' for one measure key."""
    return "; ".join(f"{cat}: {row[0]} ({row[1]})" for (k, cat), row in TABLE.items() if k == key)
