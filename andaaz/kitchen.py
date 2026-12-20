"""Grounding for small local models.

A 1.7B-8B model on a laptop gets the gist of dadi's voice note but slips on details: it calls
elaichi "cumin", lists "chammach" (a spoon) as an ingredient, shuffles steps and copies the same
"medium · 20 min" onto every step. Big models on Bedrock rarely do this.

This module fixes that without trusting the model more than needed:

* `GLOSSARY` gives the model the meaning of her kitchen words before it writes.
* `ingredient_amounts` reads the transcript itself and looks up every vague amount in the
  kitchen table (measures.py), so the numbers come from the table, not from the model.
* `clean` checks the model's recipe against the transcript afterwards: correct names, grounded
  amounts, no utensils as ingredients, steps in the order she said them, and heat or time only
  where she actually said it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import measures
from .schema import Ingredient, Recipe

# --- Her words -> simple English ------------------------------------------------------------

FOODS: dict[str, str] = {
    "gajar": "carrots", "doodh": "milk", "dudh": "milk", "ghee": "ghee (clarified butter)", "ghi": "ghee",
    "cheeni": "sugar", "chini": "sugar", "shakkar": "sugar", "gud": "jaggery", "gur": "jaggery",
    "elaichi": "green cardamom", "ilaichi": "green cardamom", "kaju": "cashews", "badam": "almonds",
    "kishmish": "raisins", "pista": "pistachios", "akhrot": "walnuts", "makhane": "fox nuts",
    "mawa": "mawa (milk solids)", "khoya": "khoya (milk solids)", "khoa": "khoya (milk solids)", "khowa": "khoya (milk solids)", "khova": "khoya (milk solids)",
    "paneer": "paneer", "malai": "fresh cream", "dahi": "curd", "makhan": "butter",
    "namak": "salt", "haldi": "turmeric", "jeera": "cumin", "mirch": "chilli", "lal mirch": "red chilli powder",
    "kali mirch": "black pepper", "dalchini": "cinnamon", "laung": "cloves", "kesar": "saffron",
    "jaiphal": "nutmeg", "saunf": "fennel seeds", "ajwain": "carom seeds", "hing": "asafoetida",
    "adrak": "ginger", "lehsun": "garlic", "pyaaz": "onion", "tamatar": "tomato", "aloo": "potato",
    "matar": "peas", "palak": "spinach", "sarson": "mustard greens", "methi": "fenugreek",
    "dhaniya": "coriander", "til": "sesame seeds", "gond": "edible gum", "atta": "whole wheat flour",
    "aata": "whole wheat flour", "maida": "refined flour", "besan": "gram flour", "sooji": "semolina",
    "suji": "semolina", "makki": "maize flour", "chai patti": "tea leaves", "paani": "water", "pani": "water",
    "tel": "oil", "sarson ka tel": "mustard oil", "baking powder": "baking powder", "baking soda": "baking soda",
    "meetha soda": "baking soda", "meda": "refined flour", "maeda": "refined flour",
    # English kitchen words, for cooks who say the ingredient list in English
    "sugar": "sugar", "powdered sugar": "powdered sugar", "powder sugar": "powdered sugar", "icing sugar": "icing sugar", "brown sugar": "brown sugar",
    "milk": "milk", "milk powder": "milk powder", "condensed milk": "condensed milk", "salt": "salt",
    "cooking oil": "cooking oil", "oil": "oil", "butter": "butter", "flour": "flour", "all purpose flour": "refined flour",
    "vanilla essence": "vanilla essence", "vanilla": "vanilla essence", "vanilla extract": "vanilla extract", "cocoa powder": "cocoa powder",
    "curd": "curd", "yogurt": "yogurt", "cream": "cream", "egg": "egg", "eggs": "eggs", "honey": "honey",
    "corn flour": "corn flour", "cornflour": "corn flour", "chocolate": "chocolate", "rice": "rice", "water": "water", "gulab jal": "rose water", "rooh afza": "rose syrup", "custard": "custard powder", "adarak": "ginger", "ilaychi": "green cardamom",
    "elaychi": "green cardamom", "dhaniya": "coriander", "lahsun": "garlic", "pyaz": "onion", "suji": "semolina", "moongphali": "peanuts", "nariyal": "coconut",
    "bathua": "bathua greens", "hari mirch": "green chillies", "tulsi": "holy basil (tulsi)", "pudina": "mint",
    "kadi patta": "curry leaves", "makki ka aata": "maize flour", "makki ki roti": "makki ki roti (to serve)", "imli": "tamarind", "rai": "mustard seeds",
    "chawal": "rice", "moong dal": "split moong lentils", "masoor dal": "red lentils", "toor dal": "pigeon peas (toor dal)",
    "arhar dal": "pigeon peas (arhar dal)", "chana dal": "split chickpeas", "urad dal": "black gram (urad dal)", "chana": "chickpeas",
    "rajma": "kidney beans", "gobhi": "cauliflower", "baingan": "aubergine", "nimbu": "lemon", "shahad": "honey",
    "kesar": "saffron", "garam masala": "garam masala", "dhaniya patti": "coriander leaves", "sooji ka": "semolina",
}

# "carrots" -> "gajar": lets us recognise an ingredient the model already wrote in English.
# English words added for English speakers that are the same food as one of her Hindi words
_ENGLISH_KEYS = {"sugar", "milk", "salt", "oil", "butter", "curd", "rice", "water", "honey"}
_CANON = {k: h for k in _ENGLISH_KEYS
          for h in [next((x for x, v in FOODS.items() if v == FOODS[k] and x not in _ENGLISH_KEYS), None)] if h}

ENGLISH_TO_KEY: dict[str, str] = {}
for _k, _v in FOODS.items():
    for _w in {_v.split(" (")[0].lower(), _v.split(" (")[0].lower().rstrip("s")}:
        ENGLISH_TO_KEY.setdefault(_w, _k)


def food_keys(text: str, mentioned: list[str] | None = None) -> list[str]:
    """Her words in an ingredient name, or the English names mapped back to her words."""
    # "sugar" in a model-written step is her "cheeni": one food (the `mentioned` step below picks her spelling)
    keys = keys_in(text, FOODS)
    t = _UTENSILS.sub(lambda m: "#" * len(m.group(0)), _words(text))
    t = re.sub(r"(?<= )full cream(?= (?:doodh|dudh|milk) )", lambda m: "#" * len(m.group(0)), t)
    for k in keys:  # "Mawa (milk solids)": the word "milk" here explains mawa, it isn't doodh
        for w in _words(FOODS[k]).split():
            t = t.replace(f" {w} ", " ")
    for eng, k in sorted(ENGLISH_TO_KEY.items(), key=lambda kv: -len(kv[0])):
        if f" {eng} " in t or f" {eng}s " in t:
            if k not in keys and FOODS[k] not in {FOODS[x] for x in keys}:
                keys.append(k)
    if mentioned is not None:  # prefer the spelling she used ("doodh", not "dudh")
        keys = [next((m for m in mentioned if FOODS[m] == FOODS[k]), k) for k in keys]
    return list(dict.fromkeys(keys))


_UTENSILS = re.compile(r"(?<= )(?:butter paper|baking paper|parchment paper|oil paper|cake tin|baking tin|baking tray|"
                       r"oven tray|milk pan|doodh ka bartan|chai channi|chai ki channi|tea strainer|rice cooker|"
                       r"atta chhanni|aate ki chhanni|oil brush|ghee brush)(?= )", re.I)

# Utensils and measures: never ingredients on their own.
NOT_FOOD: dict[str, str] = {
    "kadhai": "wok (kadhai)", "chammach": "spoon", "chamach": "spoon", "chamcha": "spoon",
    "katori": "small bowl (~150 ml)", "mutthi": "handful", "chutki": "pinch", "glass": "glass (~250 ml)",
    "karchi": "ladle", "kaddukas": "grater", "patila": "deep pot", "tawa": "griddle",
}

COOKING_WORDS: dict[str, str] = {
    "bhoon": "roast/sauté, stirring", "bhun": "roast/sauté, stirring", "aanch": "flame", "dheemi": "low",
    "tez": "high", "kaddukas kar": "grate", "chheel": "peel", "kut ke": "crushed", "pisi hui": "ground",
    "kinare chhodne": "ghee separates at the edges (it's done)", "sukh": "dries up", "patla": "runny",
    "kaccha pan": "raw smell/taste", "gehra": "darker",
}

# Phrases that mean "this amount is exact" (ek kilo, 1 litre, 200 gram ...).
_NUM = r"(?:\d+(?:\.\d+)?|ek|do|doo|teen|tin|char|chaar|paanch|aadha|adha|dedh|dhai|half|one|two|three)"
EXACT_RE = re.compile(rf"\b{_NUM}\s*(?:kilo|kg|kilogram|litre|liter|ltr|gram|grams|gm|ml|g)\b"
                      # a written-recipe amount: "1 1/2 cup", "1/4 teaspoon", "8 to 10 drops"
                      r"|(?<![\d/])(?:\d+\s+\d/\d|\d/\d)(?![\d/])\s*(?:cups?|teaspoons?|tsp|tablespoons?|tbsp)\b"
                      r"(?:\s+of\b)?|(?<![\d/])\d+(?:\s*(?:to|-)\s*\d+)?(?![\d/])\s*(?:teaspoons?|tablespoons?|drops?)\b"
                      r"(?:\s+of\b)?", re.I)

HEAT_WORDS = re.compile(r"\baa?n?ch\b|dhh?[ie]e?m[ie]? aaj|\baanch|\baach|flame|\bgas\b|\bgais\b|dhh?[ie]e?m|\btez\b|\bslow\b|\bhigh\b|\blow\b|\bmedium\b", re.I)
TIME_WORDS = re.compile(r"minute|minat|\bmin\b|ghant|second|\bder\b|\bhour|\bhr\b|\d", re.I)
GENERIC_CUES = ("well combined", "well mixed", "flavor should be balanced", "flavour should be balanced",
                "aroma should be pleasant", "mixture should be smooth")

_QUALIFIERS = ("full cream", "red", "delhi", "desi", "ground", "pisi", "crushed", "chopped", "grated", "fresh")


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z\u0900-\u097f ]+", " ", text.lower()) + " "


def keys_in(text: str, table: dict[str, str]) -> list[str]:
    """Glossary keys that appear in text as whole words, longest first, no overlaps."""
    t = _words(text)
    if table is FOODS:  # "butter paper", "cake tin", "chai channi": things she uses, not food
        t = _UTENSILS.sub(lambda m: "#" * len(m.group(0)), t)
        # "full cream doodh" is a kind of milk: no separate "cream" in the recipe
        t = re.sub(r"(?<= )full cream(?= (?:doodh|dudh|milk) )", lambda m: "#" * len(m.group(0)), t)
    found: dict[str, int] = {}
    for k in sorted(table, key=len, reverse=True):
        if (i := t.find(f" {k} ")) >= 0:
            found[k] = i
            # blank out what this key covered, so "milk" still counts where she says it alone,
            # but not inside "milk powder"
            t = re.sub(rf"(?<= ){re.escape(k)}(?= )", lambda m: "#" * len(m.group(0)), t)
    # keep transcript order so "kaju badam kishmish" stays in that order
    keys = sorted(found, key=found.get)
    if table is FOODS:  # "milk" and "doodh" are one food: one key, so amounts and names line up
        keys = list(dict.fromkeys(_CANON.get(k, k) for k in keys))
    return keys


def glossary_for(transcript: str) -> str:
    """The glossary lines that matter for this transcript, for the prompt."""
    lines = [f"- {k} = {v}" for k, v in FOODS.items() if k in keys_in(transcript, FOODS)]
    lines += [f"- {k} = {v} (a utensil or measure, NOT an ingredient)" for k in keys_in(transcript, NOT_FOOD)
              for v in [NOT_FOOD[k]]]
    lines += [f"- {k} = {v}" for k in keys_in(transcript, COOKING_WORDS) for v in [COOKING_WORDS[k]]]
    return "\n".join(lines)


# --- Amounts, read straight from the transcript --------------------------------------------

@dataclass
class Amount:
    key: str                  # glossary key, e.g. "cheeni"
    phrase: str               # her words, e.g. "ek katori"
    quantity: str             # e.g. "3/4 cup (~150 g)"
    note: str
    exact: bool
    strong: bool = True   # said right next to the food ("thoda sa ghee"), not a few words away


_WORD_NUM = {"ek": "1", "do": "2", "doo": "2", "tin": "3", "teen": "3", "char": "4", "chaar": "4", "paanch": "5", "aadha": "1/2",
             "adha": "1/2", "dedh": "1 1/2", "dhai": "2 1/2", "half": "1/2", "one": "1", "two": "2", "three": "3"}
_UNIT = {"kilo": "kg", "kilogram": "kg", "liter": "litre", "ltr": "litre", "gram": "g", "grams": "g", "gm": "g",
         "teaspoon": "tsp", "teaspoons": "tsp", "tablespoon": "tbsp", "tablespoons": "tbsp",
         "of": "", "drop": "drops"}


def _exact(text: str) -> str:
    """'ek kilo' -> '1 kg', 'aadha litre' -> '1/2 litre'."""
    words = text.lower().split()
    return " ".join(x for w in words if (x := _UNIT.get(w, _WORD_NUM.get(w, w))))


def _clauses(transcript: str) -> list[list[str]]:
    sentences = re.split(r"(?<=[.!?।])\s+|\n+", transcript)
    return [[c.strip() for c in re.split(r",|;|\baur\b|\bya\b", s) if c.strip()] for s in sentences if s.strip()]


def _pos(key: str, words: str) -> int:
    """Where a food appears in normalised text, by her word or its English name (-1 if absent)."""
    names = [key] + [e for e, k in ENGLISH_TO_KEY.items() if k == key or FOODS[k] == FOODS[key]]
    hits = [words.find(f" {n} ") for n in names] + [words.find(f" {n}s ") for n in names[1:]]
    hits = [h for h in hits if h >= 0]
    return min(hits) if hits else -1


def _end(key: str, words: str) -> int:
    p = _pos(key, words)
    return p + 1 + len(words[p + 1:].split(" ", 1)[0]) if p >= 0 and key not in words[p:p + len(key) + 2] \
        else p + len(key) + 1


_NEGATED = re.compile(r"\b(?:bina|without|no)\s+(\w+(?:\s+\w+)?)", re.I)
_COUNT_FOOD = re.compile(r"\b(\d+|ek|do|doo|teen|tin|chaar|char|paanch|chhe|aadha|aadhi|dedh)"
                         r"(?:[\s-]+(\d+|do|teen|tin|chaar|char|paanch|chhe))?\s+(?:bhi\s+)?(?:(?:bada|badi|bade|chhota|"
                         r"chhoti|chhote|medium|sabut|hari|lal)\s+)?$", re.I)


def negated(transcript: str) -> set[str]:
    """Foods she only mentions as 'bina X ke' (without X)."""
    t = _words(transcript)
    out = set()
    for k in keys_in(transcript, FOODS):
        total = t.count(f" {k} ")
        neg = len(re.findall(rf"\b(?:bina|without|no)\s+(?:\w+\s+)?{re.escape(k)}\b", transcript.lower()))
        if total and neg >= total:
            out.add(k)
    return out


# Words that can sit between an amount and its food: "ek katori, suji", "two cups of milk", "ek litre full cream doodh"
_FILLER_WORDS = {"ka", "ki", "ke", "sa", "si", "se", "bhar", "of", "the", "a", "an", "fresh", "full", "cream", "desi",
                 "lal", "hari", "safed", "kata", "kati", "kata hua", "pisi", "pisa", "hui", "hua", "baarik", "mota",
                 "sukha", "sukhe", "chopped", "grated", "ground", "wala", "wali", "wale", "sabut", "pure", "khaas"}
_COUNT_PREFIX = re.compile(r"(?:\b(?:ek|do|doo|teen|tin|chaar|char|paanch|aadhi|aadha|aadhe|adha|adhi|adhe|dedh|dhai|"
                           r"one|two|three|half|a|chauthai|chothai|chawth|chautha|paav|pav|quarter|(?<![\d/])\d+(?:\.\d+)?(?![\d/]))"
                           r"\s+(?:se\s+|hai\s+|ka\s+|of\s+)?(?:(?:chhota|chhoti|chhote|bada|badi|choti|chota)\s+)?)+$",
                           re.I)
_CONCRETE_FIRST = ("to_taste", "little", "bit_more", "lots")


def _food_spans(sentence: str, skip: set[str]) -> list[tuple[int, int, str]]:
    """(start, end, key) for every food named in the sentence, by her word or its English name."""
    low = sentence.lower()
    spans = []
    for key in food_keys(sentence):
        if key in skip or "(to serve)" in FOODS[key]:
            continue
        names = [key] + [e for e, k in ENGLISH_TO_KEY.items() if FOODS[k] == FOODS[key]]
        for n in sorted(set(names), key=len, reverse=True):
            for m in re.finditer(rf"\b{re.escape(n)}s?\b", low):
                if not any(st <= m.start() < en for st, en, _ in spans):
                    spans.append((m.start(), m.end(), key))
    return sorted(spans)


def _amount_spans(sentence: str) -> list[tuple[int, int, str | None]]:
    """(start, end, measure key or None for an exact amount) for every amount said in the sentence."""
    low = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", sentence.lower())  # "do-char": same length, positions stay
    found = [(m.start(), m.end(), None) for m in EXACT_RE.finditer(low)]
    for pattern, mkey in measures.PHRASES:
        for m in re.finditer(pattern, low):
            start, end = m.start(), m.end()
            # "chini se thoda kam", "thoda zyada": a comparison with another amount, not an amount
            if mkey in ("little", "bit_more", "lots") and (
                    re.match(r"\s*(?:sa |si )?(?:kam|zyada|jyada|jada|adhik|more|less)\b", low[end:])
                    or re.search(r"\b(?:se|than)\s+$", low[:start])):
                continue
            # "ek bowl men chhan len", "katori mein nikaal lo": a container she uses, not an amount
            if re.match(r"\s+(?:men|mein|me|main|mai|mei|into|in)\b", low[end:]) and mkey in (
                    "katori", "glass", "cup", "bowl", "bigspoon", "spoon", "handful"):
                continue
            if pre := _COUNT_PREFIX.search(low[:start]):
                start = pre.start() if pre.group(0).strip() else start
            if post := re.match(r"\s+(?:bhar|sa|si)\b", low[end:]):
                end += post.end()
            found.append((start, end, mkey))
    # longest wins where two overlap ("do teen bade chammach" over "do teen")
    found.sort(key=lambda f: (-(f[1] - f[0]), f[0]))
    chosen: list[tuple[int, int, str | None]] = []
    for f in found:
        if all(f[1] <= c[0] or f[0] >= c[1] for c in chosen):
            chosen.append(f)
    return sorted(chosen)


def _gap_words(text: str) -> list[str]:
    return re.findall(r"[a-z\u0900-\u097f]+", text.lower())


def _run(spans: list, i: int, owned: set[int] = frozenset()) -> list[str]:
    """'kaju badam kishmish', 'adrak lehsun', 'kaju, badam, kishmish': foods named one after another share one
    amount, unless a neighbour has its own ('ek glass paani, namak swaad anusaar')."""
    def joined(a: int, b: int, added: int) -> bool:
        gap = _SENT[spans[a][1]:spans[b][0]].strip().lower()
        return gap in ("", "aur", "and") or (gap in (",", ", aur", ", and") and added not in owned)
    keys = [spans[i][2]]
    j = i
    while j + 1 < len(spans) and joined(j, j + 1, j + 1):
        j += 1
        keys.append(spans[j][2])
    j = i
    while j - 1 >= 0 and joined(j - 1, j, j - 1):
        j -= 1
        keys.insert(0, spans[j][2])
    return list(dict.fromkeys(keys))


_SENT = ""


def ingredient_amounts(transcript: str) -> dict[str, list[Amount]]:
    """For each food she mentions: every amount she gave for it, looked up in the kitchen table.

    Hindi word order decides which food an amount belongs to: right before its food ("ek katori suji",
    "thoda sa, ghee"), or else right after it ("ghee daal, do teen bade chammach").
    """
    global _SENT
    out: dict[str, list[Amount]] = {}
    skip = negated(transcript)
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+", transcript):
        _SENT = sentence
        foods = _food_spans(sentence, skip)
        if not foods:
            continue
        low = sentence.lower()
        used_foods: set[int] = set()

        strong_hit: dict[tuple[int, int], bool] = {}

        def target_of(start: int, end: int) -> int | None:
            after = [i for i, f in enumerate(foods) if f[0] >= end]
            before = [i for i, f in enumerate(foods) if f[1] <= start]
            if after and all(w in _FILLER_WORDS for w in _gap_words(low[end:foods[after[0]][0]])) \
                    and len(_gap_words(low[end:foods[after[0]][0]])) <= 3:
                strong_hit[(start, end)] = True
                return after[0]
            if before and len(_gap_words(low[foods[before[-1]][1]:start])) <= 6:
                strong_hit[(start, end)] = len(_gap_words(low[foods[before[-1]][1]:start])) <= 2
                return before[-1]
            if after and len(_gap_words(low[end:foods[after[0]][0]])) <= 3:
                strong_hit[(start, end)] = False
                return after[0]
            return None

        spans_here = _amount_spans(sentence)
        owned = {t for st, en, _ in spans_here if (t := target_of(st, en)) is not None}
        for start, end, mkey in spans_here:
            phrase = sentence[start:end].strip(" ,")
            target = target_of(start, end)
            if target is None:
                continue
            used_foods.add(target)
            for key in _run(foods, target, owned):
                if mkey is None:
                    out.setdefault(key, []).append(Amount(key, phrase, _exact(phrase), "", True))
                    continue
                est = measures.estimate(phrase, key)
                if est.quantity == "unknown":
                    continue
                qty, metric = est.quantity, est.metric
                if (cnt := measures.count_of(phrase)) and mkey not in ("few", "little", "bit_more", "lots", "to_taste"):
                    qty, metric = measures.scale(qty, metric, *cnt)
                out.setdefault(key, []).append(Amount(key, phrase, qty + (f" ({metric})" if metric not in ("-", "") else ""),
                                                      est.note, False, strong_hit.get((start, end), True)))
        # "do hari mirch", "ek pyaaz": a plain count right before a food is exact
        for i, (fs, fe, key) in enumerate(foods):
            if i in used_foods or key in out and any(a.exact for a in out[key]):
                continue
            if c := _COUNT_FOOD.search(" " + low[:fs]):
                count_start = c.start() - 1
                if not any(e > count_start for _, e, _ in _amount_spans(low[:fs])):
                    n = _WORD_NUM.get(c.group(1).lower(), c.group(1))
                    if c.group(2):  # "do char elaichi": 2-4
                        n += "-" + _WORD_NUM.get(c.group(2).lower(), c.group(2))
                    out.setdefault(key, []).append(Amount(key, f"{c.group(0).strip()} {sentence[fs:fe]}", n, "", True))
    for key, amts in out.items():
        # a concrete amount beats "andaaz se / swaad anusaar" said about the same food
        if any(measures.measure_key(a.phrase) not in _CONCRETE_FIRST for a in amts if not a.exact):
            amts = [a for a in amts if a.exact or measures.measure_key(a.phrase) != "to_taste"]
            # ...and a passing "thoda" a few words away from the food is talk, not a second amount
            amts = [a for a in amts if a.exact or a.strong or measures.measure_key(a.phrase) not in _CONCRETE_FIRST]
        if any(a.exact for a in amts):  # "ek kilo gajar": that's the amount
            amts = [a for a in amts if a.exact][:1]
        # a long voice note repeats itself: one amount per kind of measure, two at most ("thoda sa" + "do chammach")
        seen_kind, trimmed = set(), []
        for a in amts:
            kind = "exact" if a.exact else measures.measure_key(a.phrase)
            if kind not in seen_kind:
                seen_kind.add(kind)
                trimmed.append(a)
        # if there are more than two, keep the most measurable: exact, then cups/spoons/handfuls, then "thoda"
        rank = lambda a: 0 if a.exact else 2 if measures.measure_key(a.phrase) in _CONCRETE_FIRST else 1  # noqa: E731
        keep = sorted(trimmed, key=rank)[:2]
        amts = [a for a in trimmed if a in keep]  # her order
        seen, uniq = set(), []
        for a in amts:
            if (a.phrase.lower(), a.quantity) not in seen:
                seen.add((a.phrase.lower(), a.quantity))
                uniq.append(a)
        out[key] = uniq
    return out


def amounts_hint(transcript: str) -> str:
    lines = []
    for key, amts in ingredient_amounts(transcript).items():
        for a in amts:
            lines.append(f'- {key}: she said "{a.phrase}" = {a.quantity}' + ("" if a.exact else " (estimate)"))
    return "\n".join(lines)


# --- Checking the model's recipe against the transcript ------------------------------------

def _english(keys: list[str]) -> str:
    return ", ".join(FOODS[k] for k in keys)


def _rename(ing: Ingredient, keys: list[str], output_language: str) -> None:
    if output_language == "hindi" or not keys:
        return  # Devanagari names: leave the model's wording
    text = f"{ing.name} {ing.local_name or ''}".lower()
    correct = [FOODS[k].split(" (")[0].lower() for k in keys]
    paren = re.search(r"\(([^)]*)\)", ing.name)
    if paren and paren.group(1).strip().lower() in keys:
        base = re.sub(r"\s*\([^)]*\)", "", ing.name).strip()
        if base.lower() in keys:  # "Ghee (ghee)": say what it is instead
            ing.name = base + (f" ({gloss(keys[0])})" if gloss(keys[0]).lower() != keys[0] else "")
        else:  # "Semolina (suji)": English name with her word, already right
            ing.name, ing.local_name = base, paren.group(1).strip().lower()
            if output_language == "hinglish":
                ing.name, ing.local_name = f"{ing.local_name.capitalize()} ({base.lower()})", None
        return
    bracket_ok = not paren or any(c in paren.group(1).lower() or gloss(k).lower() in paren.group(1).lower()
                                  for k, c in zip(keys, correct)) or (
        all(q in _QUALIFIERS for q in re.findall(r"[a-z]+(?: cream)?", paren.group(1).lower())))
    her_word_shown = output_language != "hinglish" or any(k in ing.name.lower() for k in keys)
    if all(c in text for c in correct) and bracket_ok and her_word_shown:
        return  # already right
    extras = [q.replace("delhi", "Delhi") for q in _QUALIFIERS
              if q in (paren.group(1) if paren else ing.name).lower()]
    local = " ".join(keys)
    english = _english(keys)
    if extras:
        english = " ".join(extras) + " " + english
    if output_language == "english":
        ing.name, ing.local_name = english[:1].upper() + english[1:], local
    else:  # hinglish
        inner = (" ".join(extras) + " " if extras else "") + ", ".join(gloss(k) for k in keys)
        ing.name, ing.local_name = f"{local[:1].upper() + local[1:]} ({inner})", None


def gloss(key: str) -> str:
    """What to put in brackets after her word: 'mawa' -> 'milk solids', 'cheeni' -> 'sugar'."""
    v = FOODS[key]
    m = re.match(rf"{re.escape(key)}\s*\((.*)\)$", v)
    return m.group(1) if m else v.split(" (")[0]


_FOOD_RUN = re.compile(r"\b((?:(?:" + "|".join(sorted(map(re.escape, FOODS), key=len, reverse=True))
                       + r")\b[\s,]*(?:and\s+|aur\s+)?){2,})\(([^)]*)\)", re.I)


def _fix_words(text: str) -> str:
    """'cheeni (chickpea flour)' -> 'cheeni (sugar)', 'cumin (elaichi)' -> 'cardamom (elaichi)'."""
    wrong = {v.split(" (")[0] for v in FOODS.values()} | {"oil", "chickpea flour", "sweetener", "nuts"}

    def run(m: re.Match) -> str:
        keys = keys_in(m.group(1), FOODS)
        return f"{m.group(1).rstrip()} ({', '.join(gloss(k) for k in keys)})"
    text = _FOOD_RUN.sub(run, text)
    low = text.lower()
    present = [(k, v) for k, v in FOODS.items() if k in low]  # only foods actually in this text: fast
    for key, eng in present:
        right = gloss(key)
        text = re.sub(rf"\b({key})\s*\(([^)]*)\)",
                      lambda m: m.group(0) if right.lower() in m.group(2).lower() or "," in m.group(2)
                      else f"{m.group(1)} ({right})",
                      text, flags=re.I)
        right = eng.split(" (")[0]
        if re.search(rf"\(\s*{re.escape(key)}\s*\)", text, re.I):
            for w in wrong - {right}:
                if w.lower() in text.lower():
                    text = re.sub(rf"\b{re.escape(w)}\s*\(\s*({key})\s*\)", rf"{right} (\1)", text, flags=re.I)
    # "add 2 cups of (paani)": her word in brackets with no English before it
    _units = {"piece", "pieces", "cup", "cups", "tbsp", "tsp", "pinch", "handful", "inch", "g", "kg", "ml", "litre"}
    for key, eng in present:
        name = eng.split(" (")[0]

        def add_name(m: re.Match, key=key, name=name) -> str:
            prev = (m.group(1) or "").strip()
            if prev.lower() in name.lower().split():
                return m.group(0)
            joiner = " of " if prev.lower() in _units else " "
            return f"{prev}{joiner if prev else ''}{name} ({key})"
        text = re.sub(rf"(\b[A-Za-z]+\s+)?\(\s*{re.escape(key)}\s*\)", add_name, text, flags=re.I)
    # "(aanch)", "(tez)": glossary words the model pasted into brackets
    text = re.sub(r"\s*\(\s*(?:" + "|".join(map(re.escape, COOKING_WORDS)) + r"|tez|dheemi|dheema|kadhai|patila|patile)\s*\)",
                  "", text, flags=re.I)
    # "2 tsp of tea leaves (chai patti) of dry tea leaves (chai patti)": say it once
    for key, _ in present:
        first = re.search(rf"\(\s*{re.escape(key)}\s*\)", text, re.I)
        if first:
            rest = text[first.end():]
            rest = re.sub(rf"\s+of\s+[A-Za-z ]{{0,30}}\(\s*{re.escape(key)}\s*\)", "", rest, flags=re.I)
            text = text[:first.end()] + rest
    return text


QTY_RE = re.compile(r"\b\d+(?:[./]\d+)?(?:\s*-\s*\d+(?:/\d+)?)?\s*(?:cups?|tbsp|tsp|kg|kilo|grams?|gm|g|ml|"
                    r"litres?|liters?|l|mutthi|katori|pinch|handful)\b(?:\s+of)?", re.I)


def _short(q: str) -> str:
    return re.sub(r"\s*\(~[^)]*\)", "", q)


def _ground_quantities(instruction: str, quote: str, fallback: dict[str, str] | None = None) -> str:
    """Replace a made-up amount in a step with the one the kitchen table gives for her words
    (from this step's words, or else from the ingredient list)."""
    here = {k: [a for a in v if not a.exact] for k, v in ingredient_amounts(quote or "").items()}
    here = {k: v for k, v in here.items() if v}
    fallback = fallback or {}
    if not here and not fallback:
        return instruction

    def fix(m: re.Match) -> str:
        after = instruction[m.end():m.end() + 45]
        aw = _words(after)
        foods = [k for k in food_keys(after) if k in here or k in fallback]
        tools = keys_in(after, NOT_FOOD)
        first_food = min((_pos(k, aw) for k in foods), default=10**6)
        first_tool = min((aw.find(f" {k} ") for k in tools), default=10**6)
        if foods and first_food < first_tool:
            k = min(foods, key=lambda f: _pos(f, aw))
            return f"{_short(here[k][0].quantity) if k in here else fallback[k]} of"
        if tools:  # "3 tbsp of chamach (oil)" -> the food she measured with that spoon
            kinds = {NOT_FOOD[t] for t in tools}
            hit = [k for k, v in here.items() if kinds & {NOT_FOOD[t] for t in keys_in(v[0].phrase, NOT_FOOD)}]
            if len(hit) == 1:
                tail = re.match(r"\s*(?:" + "|".join(tools) + r")\s*(?:\([^)]*\))?", after, re.I)
                if tail:
                    nonlocal_tail.append(tail.end())
                    return f"{_short(here[hit[0]][0].quantity)} of {hit[0]}"
        return m.group(0)

    out, pos = [], 0
    for m in QTY_RE.finditer(instruction):
        nonlocal_tail: list[int] = []
        out.append(instruction[pos:m.start()])
        out.append(fix(m))
        pos = m.end() + (nonlocal_tail[0] if nonlocal_tail else 0)
    out.append(instruction[pos:])
    return "".join(out)


_HI_NUM = {"ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "chhe": 6, "saat": 7, "aath": 8,
           "nau": 9, "das": 10, "barah": 12, "pandrah": 15,
           "bees": 20, "pachees": 25, "tees": 30, "chaalis": 40, "pachaas": 50}
_SPOKEN_TIME = re.compile(r"\b((?:" + "|".join(_HI_NUM) + r"|\d+)(?:\s*(?:-|se)?\s*(?:" + "|".join(_HI_NUM)
                          + r"|\d+))?|aadha|dedh)\s+(minu?te?h?|minat|minuth|mint|min|ghanta|ghante|hour|seeti|siti|whistle)", re.I)


def spoken_time(quote: str) -> str | None:
    """'das pandrah minute' -> '10-15 min', 'aadha ghanta' -> '30 min'."""
    m = _SPOKEN_TIME.search(quote or "")
    if not m:
        return None
    num, unit = m.group(1).lower(), m.group(2).lower()
    if num == "aadha":
        return "30 min" if unit.startswith(("ghant", "hour")) else None
    if num == "dedh":
        return "1 hr 30 min" if unit.startswith(("ghant", "hour")) else None
    vals = [int(w) if w.isdigit() else _HI_NUM[w] for w in re.findall(r"\d+|[a-z]+", num) if w.isdigit() or w in _HI_NUM]
    span = "-".join(str(v) for v in vals)
    if unit.startswith(("seeti", "siti", "whistle")):
        return f"{span} whistles (pressure cooker)"
    return f"{span} hr" if unit.startswith(("ghant", "hour")) else f"{span} min"


def _position(quote: str | None, transcript_words: str) -> int | None:
    if not quote:
        return None
    w = _words(quote).split()
    for n in (5, 4, 3):
        for start in range(0, max(1, len(w) - n + 1)):
            probe = " " + " ".join(w[start:start + n]) + " "
            if len(probe) > 8 and (pos := transcript_words.find(probe)) >= 0:
                return pos
    return None


# Her own "ready when" words -> a cue a first-timer understands.
CUES: list[tuple[str, str]] = [
    (r"kacc?ha ?pan", "the raw smell is gone"),
    (r"gehra|gahra", "the colour turns a shade darker"),
    (r"chamak", "it looks glossy"),
    (r"\bsukh(?!a lage|e lage|i lage|a laga|a ho to)", "the liquid has dried up"),  # not "agar sukha lage": if dry
    (r"na (?:hi )?bahut ga+dh\w*.{0,30}?na (?:hi )?bahut patl\w*", "the syrup is neither too thick nor too thin"),
    (r"(?<!bahut )\bpatla\b", "it turns runny again (that's normal, keep going)"),
    (r"\blaa?l ho|\blaal\b.{0,12}\bho ja", "they turn reddish-brown"),
    (r"chikn[ae]|chikna", "they are smooth"),
    (r"dara+r nahi|dara+r na\b|bina dara+r", "there are no cracks"),
    (r"(?:ghee|tel|oil)\s+kinaa?re chhod|kinaa?re chhod", "the fat separates at the edges: it's done"),
    (r"khu?s?h?bu|khushboo|khusboo|mehak|mahak", "it smells fragrant"),
    (r"golden|suneh?a?ra|sunah?a?ra", "it turns golden"),
    (r"\bga+(?:dh|rh|r)a+h?\b|gaadha|gadha", "it thickens"),
    (r"\bubaal|\bubal", "it comes to a boil"),
    (r"upar tak|upar aa", "it rises to the top of the pot"),
    (r"\btaar\b", "the syrup forms a thread between two fingers"),
    (r"gal jaa|pak jaa|naram", "it is soft and cooked through"),
    (r"pighal", "it has melted"),
    (r"phool", "it puffs up"),
    (r"chipak", "it sticks together"),
]
_META_TIP = re.compile(r"exact (?:amount|time)|same order|sensory cue|transcript|glossary|mentioned|"
                       r"not an ingredient|utensil|for measuring", re.I)
_GENERIC_Q = re.compile(r"exact hai|quantity exact|is .* exact|\bquantity\b", re.I)


def _ground_cues(steps: list, language: str = "english") -> None:
    """Keep a 'ready when' only where her words for that step back it; otherwise build it from her words."""
    for s in steps:
        quote = (s.dadi_quote or "").lower()
        mine = [text for pat, text in CUES if re.search(pat, quote)]
        cue_ok = s.sensory_cue and any(
            re.search(pat, quote) for pat, _ in CUES
            if re.search(pat, s.sensory_cue.lower()) or _overlap(s.sensory_cue, quote))
        if mine:  # her words, made clear; the model's version of them is often just "Bhoon"
            if language == "hindi":
                s.sensory_cue = "; ".join(CUES_HI.get(m, m) for m in mine)
            else:
                s.sensory_cue = "; ".join(mine)
                s.sensory_cue = s.sensory_cue[:1].upper() + s.sensory_cue[1:]
        elif not cue_ok:
            s.sensory_cue = None


def _attach_orphans(steps: list, transcript: str, language: str) -> None:
    """'jab tak sunahara na ho jaaye' in a sentence no step quoted: it belongs to the step just before it."""
    tw = _words(transcript)
    starts = [_position(s.dadi_quote, tw) for s in steps]
    quoted = " ".join(_words(s.dadi_quote or "") for s in steps)
    for span in decode(transcript):
        if span.kind not in ("cue", "time"):  # amounts and heat are handled elsewhere
            continue
        said = " ".join(_words(transcript[span.start:span.end]).split())
        if f" {said} " in quoted:
            continue  # already in a step's own words
        where = tw.find(f" {said} ")
        owner = max((i for i, p in enumerate(starts) if p is not None and p <= where), default=None,
                    key=lambda i: starts[i])
        if owner is None:
            continue
        st = steps[owner]
        if span.kind == "time" and not st.time_hint:
            st.time_hint = span.label
        elif span.kind == "cue":
            text = CUES_HI.get(span.label, span.label) if language == "hindi" else span.label
            if not st.sensory_cue:
                st.sensory_cue = text[:1].upper() + text[1:]
            elif text.lower() not in st.sensory_cue.lower():
                st.sensory_cue += "; " + text


def _overlap(a: str, b: str) -> bool:
    wa = {w for w in _words(a).split() if len(w) > 4}
    return bool(wa & set(_words(b).split()))


# What she tells you to do, in her words -> a short instruction, added if the model left it out.
ACTIONS: list[tuple[str, str, str]] = [
    (r"chhaan|chhan ke|chaan ke", "strain", "Strain it"),
    (r"pila de|parosna|paros de|kha le|khao\b|\bkha\.|ke saath kha|serve", "serve", "Serve"),
]
_FILLER = re.compile(r"desired consistency|becomes fragrant|aroma is strong|until done|to taste\b", re.I)


def _drop_invented(instruction: str, said: set[str]) -> str:
    """'Add a little salt and cook...' when she never said salt: drop that part."""
    parts = re.split(r"(?<=[.!])\s+|,\s*|\s+and\s+(?=(?:add|cook|stir|put|mix|then)\b)", instruction)
    keep = []
    for p in parts:
        foods = food_keys(p) if re.match(r"\s*(?:then\s+)?(?:add|put|mix in|sprinkle|pour|use|stir in)\b", p, re.I) else []
        if foods and not any(f in said or FOODS[f] in {FOODS[x] for x in said} for f in foods):
            continue
        keep.append(p.strip().rstrip("."))
    if not keep or keep == [p.strip().rstrip(".") for p in parts]:
        return instruction
    text = ". ".join(k[:1].upper() + k[1:] for k in keep if k)
    return text + "."


def _add_actions(s) -> None:
    quote = (s.dadi_quote or "").lower()
    extra = []
    for pat, word, text in ACTIONS:
        if re.search(pat, quote) and word not in s.instruction.lower():
            extra.append(text + (" hot" if word == "serve" and "garam" in quote else ""))
    if extra:
        base = s.instruction.rstrip(".")
        if _FILLER.search(base):  # "cook until the aroma is strong" when she said "strain and serve"
            base = ""
        s.instruction = ((base + ". ") if base else "") + " and ".join(
            e if i == 0 else e[0].lower() + e[1:] for i, e in enumerate(extra)) + "."


def _mention_forgotten(steps: list) -> None:
    """A food she adds in this step's words but no step's instruction mentions: say it."""
    from .draft_lang import FOODS_HI
    all_text = " ".join(s.instruction for s in steps)
    named = set(food_keys(all_text)) | {k for k, v in FOODS_HI.items() if k in FOODS and v in all_text}
    for s in steps:
        if not re.search(r"\bdaal|\bdal de|\bdaalo|\bmila|\badd\b|\bdalna", s.dadi_quote or "", re.I):
            continue
        for k in keys_in(s.dadi_quote or "", FOODS):
            if k not in named and FOODS[k] not in {FOODS[x] for x in named}:
                s.instruction = s.instruction.rstrip(".") + f". Add {k} ({gloss(k)}) too."
                named.add(k)


def _base_name(ing: Ingredient) -> str:
    """'Namak (salt)' -> 'Namak', 'पिसी चीनी' stays whole: the name a person would say."""
    return re.sub(r"\s*\([^)]*\)", "", ing.name).strip() or ing.name


def _questions(r: Recipe, output_language: str = "hinglish") -> list:
    """Ask her about the amounts we could only estimate, least certain first."""
    from .schema import Question
    from .translit import has_devanagari
    rank = {"low": 0, "medium": 1, "high": 2}
    est = []
    for i in r.ingredients:
        if not (i.is_estimate and i.original_phrase):
            continue
        word = _base_name(i)
        phrase = i.original_phrase.split(" … ")[0]
        # rank by the food itself, whatever language its name is in ("नमक" is namak), so every language
        # asks the same questions
        key = next(iter(food_keys(f"{i.name} {i.local_name or ''}")), None) or next(
            (k for k, v in _FOODS_HI_ITEMS() if v == word), None) or (i.local_name or word).lower()
        conf = measures.estimate(phrase, key).confidence
        if conf != "high":
            est.append((rank.get(conf, 1), word, phrase, i))
    out = []
    for _, word, phrase, i in sorted(est, key=lambda e: e[0])[:3]:
        if output_language == "english":
            q = f'How much is "{phrase}" of {word[:1].lower() + word[1:]}? In spoons or katoris?'
            why = f"Right now it says {i.quantity}, a kitchen-table guess. The cook's own measure is better."
        elif output_language == "hindi" or has_devanagari(word):
            q = f'{word} "{phrase}" यानी कितना? चम्मच या कटोरी में बताइए।'
            why = f"अभी {i.quantity} लिखा है, अंदाज़े से। असली माप चाहिए।"
        else:
            q = f'{word[:1].upper() + word[1:]} "{phrase}" matlab kitna? Chammach ya katori mein batao.'
            why = f"Abhi {i.quantity} hai, kitchen table ka andaaz. Aapka asli andaaz chahiye."
        out.append(Question(question=q, why=why))
    return out


# Dishes she might name, so a copied or made-up title can be replaced with the real one.
DISHES = [
    "gajar ka halwa", "moong dal ka halwa", "sooji ka halwa", "atte ka halwa", "halwa", "masala chai", "adrak wali chai",
    "chai", "kadha", "sarson ka saag", "saag", "makki ki roti", "til ke laddoo", "gond ke laddoo", "besan ke laddoo",
    "laddoo", "pinni", "gajak", "chikki", "kheer", "phirni", "rajma", "chole", "kadhi", "dal makhani", "dal",
    "khichdi", "pulao", "biryani", "paratha", "aloo paratha", "gobhi paratha", "methi thepla", "poha", "upma",
    "dosa", "idli", "sambar", "rasam", "pakode", "pakora", "samosa", "matar paneer", "palak paneer", "paneer",
    "aloo gobhi", "baingan bharta", "bhindi", "raita", "achaar", "malpua", "gulab jamun", "jalebi", "panjiri",
    "eggless cake", "chocolate cake", "sponge cake", "cake", "cupcakes", "muffins", "brownies", "cookies", "biscuits",
    "pancakes", "sandwich", "pizza", "pasta", "maggi", "omelette", "custard", "pudding", "ice cream", "smoothie",
    "lassi", "shake",
]
_EXAMPLE_VALUES = {"dadi ka gajar ka halwa", "4-5 people", "1 hr 15 min"}


_OF = {"laddoo": "ke", "halwa": "ka", "saag": "ka", "kheer": "ki", "paratha": "ka", "pakode": "ke",
       "pakora": "ke", "raita": "ka", "achaar": "ka", "pulao": "ka", "kadha": "ka"}


def dish_in(transcript: str) -> str | None:
    t = _words(transcript)
    for d in sorted(DISHES, key=len, reverse=True):
        if d in ("dal", "daal") and not re.search(
                r" da?al (?!(?:kar|ke|ka|ki|do|de|di|diya|dena|dein|den|dijiye|lo|le|li|liya|dete|dena|rahe|raha|rahi|"
                r"sakte|dal|kr)\b)", t + " "):
            continue
        if f" {d} " in t:
            if d in _OF:  # "laddoo" alone -> "til ke laddoo", from the first food she names
                first = next((k for k in keys_in(transcript, FOODS) if k not in negated(transcript)
                              and k not in ("paani", "pani", "ghee", "tel", "namak", "cheeni", "gud")), None)
                if first:
                    return f"{first} {_OF[d]} {d}"
            return d
    m = re.search(r"\b(\w+ (?:ka|ki|ke) \w+)\s+(?:banana|banane|bana|ke liye|ki recipe)", transcript.lower())
    return m.group(1) if m else None


_TITLE_VERB = re.compile(r"\b(?:banana|banane|banaye|banaiye|kaise|bana le|recipe ki)\b", re.I)


def main_food(transcript: str) -> str | None:
    """The food the dish is built on: the first vegetable, flour, grain or khoya she names."""
    keys = [k for k in keys_in(transcript, FOODS) if k not in negated(transcript) and "(to serve)" not in FOODS[k]]
    for k in keys:
        if measures.categorize(k) in ("produce", "flour", "khoya") or k in ("moong dal", "masoor dal", "toor dal", "chana dal", "urad dal", "chawal", "rajma", "chana",
                                                                             "moong dal", "paneer", "chai patti"):
            return k
    return keys[0] if keys else None


def _title_ok(title: str, transcript: str) -> bool:
    if _TITLE_VERB.search(title):
        return False
    words = [w for w in _words(title).split() if w not in {"dadi", "nani", "maa", "mummy", "ka", "ki", "ke", "the",
                                                          "recipe", "style", "homemade", "special", "and", "with"}
             and w not in NOT_FOOD and not any(w in c.split() for c in COOKING_WORDS)]
    t = _words(transcript)
    # the dish name can add a word she didn't say ("halwa"), but its main food must be in her words
    def said(w: str) -> bool:
        return f" {w} " in t or f" {w}s " in t or (w in ENGLISH_TO_KEY and f" {ENGLISH_TO_KEY[w]} " in t)
    foods = [w for w in words if w in FOODS or w in ENGLISH_TO_KEY]
    return bool(words) and (all(said(w) for w in foods) if foods else any(said(w) for w in words))


def _minutes(hint: str | None) -> float:
    if not hint:
        return 0
    nums = [float(x) for x in re.findall(r"\d+", hint)]
    if not nums or "whistle" in hint:
        return 15 if hint and "whistle" in hint else 0
    mid = sum(nums[:2]) / len(nums[:2])
    return mid * 60 if "hr" in hint else mid


def _total_time(steps: list) -> str | None:
    mins = sum(_minutes(s.time_hint) for s in steps)
    if not mins:
        return None
    mins = int(round((mins + 10) / 5) * 5)  # + a little for prep
    return f"about {mins // 60} hr {mins % 60} min".replace(" 0 min", "") if mins >= 60 else f"about {mins} min"


_TIP_STOP = {"which", "their", "there", "these", "those", "about", "after", "before", "first", "while", "until",
             "should", "would", "could", "always", "never", "better", "little", "using", "taste"}


def _grounded_tip(tip: str, transcript: str) -> bool:
    """A 'dadi's secret' must come from her words, not from the model's general knowledge."""
    if _META_TIP.search(tip):
        return False
    t = set(_words(transcript).split())
    words = {w for w in _words(tip).split() if len(w) > 4 and w not in _TIP_STOP}
    return len(words & t) >= 2 or bool(re.search(r"[\u0900-\u097f]", tip) and len(words & t) >= 1)


CUES_HI = {
    "the raw smell is gone": "कच्चापन चला जाए", "the colour turns a shade darker": "रंग थोड़ा गहरा हो जाए",
    "it looks glossy": "चमकने लगे", "the liquid has dried up": "पानी/दूध सूख जाए",
    "it turns runny again (that's normal, keep going)": "फिर से पतला हो जाए (घबराएँ नहीं)",
    "the fat separates at the edges: it's done": "घी किनारे छोड़ने लगे: बन गया", "it smells fragrant": "खुशबू आने लगे",
    "it turns golden": "सुनहरा हो जाए", "it thickens": "गाढ़ा हो जाए", "it comes to a boil": "उबाल आ जाए",
    "it rises to the top of the pot": "ऊपर तक आ जाए", "the syrup forms a thread between two fingers": "चाशनी में तार बनने लगे",
    "it is soft and cooked through": "अच्छी तरह पक कर नरम हो जाए", "it has melted": "पिघल जाए", "it puffs up": "फूल जाए",
    "it sticks together": "आपस में चिपकने लगे",
}


_COOKING_SIGNAL = re.compile(
    r"\b(?:daal|dal|daalo|daal do|daalna|mila|bhoon|bhun|paka|pak|ubaal|ubal|garam|thanda|kaat|kat|chheel|pees|"
    r"gundh|bel|tal|fry|bake|stir|chala|dhak|nikaal|rakh|minute|minat|ghant|seeti|aanch|flame|gas|cup|katori|"
    r"chammach|mutthi|chutki|gram|kilo|litre|jab tak|tab tak|ho jaaye|add|mix|cook|heat|boil)\w*", re.I)


def focus(transcript: str, max_words: int = 700) -> tuple[str, bool]:
    """A long voice note has a lot of talk around the cooking. Keep the sentences about cooking (a food,
    an amount, an action, a time, a cue), in her order, so a small model's memory holds all of them.
    Returns (text, trimmed?)."""
    words = transcript.split()
    if len(words) <= max_words:
        return transcript, False
    sentences = [x for x in re.split(r"(?<=[.!?।])\s+|\n+", transcript) if x.strip()]
    keep = [x for x in sentences if food_keys(x) or _amount_spans(x) or _COOKING_SIGNAL.search(x)
            or any(re.search(p, x.lower()) for p, _ in CUES)]
    out, n = [], 0
    for x in keep:
        w = len(x.split())
        if n + w > max_words:
            break
        out.append(x.strip())
        n += w
    return " ".join(out), True


_SANE_QTY = re.compile(r"\d|to taste|swaad|start with|as needed|pinch|handful|ask her|a little|few|some", re.I)


def clean(recipe: Recipe, transcript: str, output_language: str = "english", refine: bool = False,
          strict: bool = True) -> Recipe:
    """Check a recipe against her actual words. Never invents content; only corrects, grounds and trims.

    strict=True (small laptop models): also fix step order, heat, time and cues.
    strict=False (big Bedrock models): only the parts that must always hold, whichever model wrote it:
    amounts come from the kitchen table, utensils aren't ingredients, no foods she didn't say,
    the title names her dish, and her own heat, time and cue words win.
    """
    r = recipe.model_copy(deep=True)
    amounts = ingredient_amounts(transcript)
    mentioned = [k for k in keys_in(transcript, FOODS) if k not in negated(transcript)]

    # 1. ingredients: drop utensils, fix names, ground amounts in the kitchen table
    kept: list[Ingredient] = []
    covered: set[str] = set()
    for ing in r.ingredients:
        text = f"{ing.name} {ing.local_name or ''}"
        keys = [k for k in food_keys(text, mentioned) if k in mentioned] or food_keys(text, mentioned)
        if not keys and keys_in(text, NOT_FOOD):
            continue  # "Chammach (oil)" is a spoon, not an ingredient
        if keys and all(k in covered for k in keys):
            continue  # duplicate
        covered.update(keys)
        _rename(ing, keys, output_language)
        found = list({(a.phrase, a.quantity, a.exact): a for k in keys for a in amounts.get(k, [])}.values())
        vague = [a for a in found if not a.exact]
        exact = [a for a in found if a.exact]
        if exact and not (refine and not ing.is_estimate):
            ing.quantity, ing.is_estimate = exact[0].quantity, False
            ing.original_phrase = ing.estimate_note = None
        elif vague and (ing.is_estimate or not refine) and not any(a.exact for a in found):
            ing.quantity = " + ".join(a.quantity for a in vague) + (" later" if len(vague) > 1 else "")
            ing.original_phrase = " … ".join(a.phrase for a in vague)
            ing.estimate_note = " ".join(dict.fromkeys(a.note for a in vague))
            ing.is_estimate = True
        elif ing.is_estimate and ing.original_phrase and not refine:
            est = measures.estimate(ing.original_phrase, " ".join(keys) or ing.name)
            if est.quantity != "unknown":
                ing.quantity = est.quantity + (f" ({est.metric})" if est.metric not in ("-", "") else "")
                ing.estimate_note = est.note
        kept.append(ing)

    # foods she clearly named that the model forgot
    for key in mentioned:
        if (key in covered or (key in ("paani", "pani") and not amounts.get(key)) or "(to serve)" in FOODS[key]
                or FOODS[key] in {FOODS[c] for c in covered}):
            continue
        vague = [a for a in amounts.get(key, []) if not a.exact]
        exact = [a for a in amounts.get(key, []) if a.exact]
        ing = Ingredient(name=key, local_name=None,
                         quantity=exact[0].quantity if exact else
                         (" + ".join(a.quantity for a in vague) if vague else "to taste"),
                         original_phrase=" … ".join(a.phrase for a in vague) or None,
                         is_estimate=not exact,
                         estimate_note=(" ".join(dict.fromkeys(a.note for a in vague)) or
                                        "Not said how much. Ask the cook.") if not exact else None)
        _rename(ing, [key], output_language)
        kept.append(ing)
        covered.add(key)
    # no "water: dog", no "Gulab Jamun: 4-6" as an ingredient of gulab jamun
    dish = (dish_in(transcript) or "").lower()
    title_words = {w for w in _words(r.title).split() if len(w) > 3 and w not in ("recipe", "dadi")}
    main = main_food(transcript)
    kept = [i for i in kept if not (title_words and set(_words(i.name).split()) <= title_words | {"recipe"}
                                    and main not in food_keys(i.name))
            and not (dish and set(_words(re.sub(r"\s*\([^)]*\)", "", i.name)).split()) <= set(dish.split()))]
    # (only when the name IS the dish: "chai patti" is an ingredient of chai, "Gulab Jamun" isn't of gulab jamun)
    for ing in kept:
        if not _SANE_QTY.search(ing.quantity):
            ing.quantity, ing.is_estimate = "ask her", True
            ing.estimate_note = ing.estimate_note or "Not said how much."

    # her order, and a capital letter: "ghee" -> "Ghee"
    tw0 = _words(transcript)
    def first_said(ing: Ingredient) -> int:
        ps = [_pos(k, tw0) for k in food_keys(f"{ing.name} {ing.local_name or ''}", mentioned)]
        ps = [p for p in ps if p >= 0]
        return min(ps) if ps else 10**6
    kept.sort(key=first_said)
    for ing in kept:
        ing.name = ing.name[:1].upper() + ing.name[1:]
    r.ingredients = kept

    # what each ingredient's amount is, for steps whose own words don't say it
    fallback: dict[str, str] = {}
    for ing in r.ingredients:
        for k in food_keys(f"{ing.name} {ing.local_name or ''}", mentioned)[:1]:
            if "+" not in ing.quantity and not ing.quantity.startswith(("start", "to taste")):
                fallback[k] = _short(ing.quantity)

    # 2. steps: her order, honest heat and time, no copy-pasted cues
    tw = _words(transcript)
    if strict:  # a "quote" she never said is the model writing its own recipe: drop it
        for s_ in r.steps:
            if s_.dadi_quote and _position(s_.dadi_quote, tw) is None:
                s_.dadi_quote = None
    pos = [_position(s.dadi_quote, tw) for s in r.steps]
    last = -1
    order = []
    for i, p in enumerate(pos):
        last = p if p is not None else last
        order.append((last, i))
    steps = [r.steps[i] for _, i in sorted(order)] if strict else list(r.steps)
    prev_quote = None
    for n, s in enumerate(steps, 1):
        s.number = n
        s.instruction = _fix_words(_ground_quantities(s.instruction, s.dadi_quote or "", fallback))
        if s.sensory_cue:
            s.sensory_cue = _fix_words(s.sensory_cue)
        said = f"{s.dadi_quote or ''}"
        if strict and s.heat not in ("none", "off") and not HEAT_WORDS.search(said):
            s.heat = "none"
        elif HEAT_WORDS.search(said):  # she said it: her word wins over the model's
            low = said.lower()
            said_heat = ("low" if re.search(r"dhh?[ie]e?m|\bslow\b|\blow\b|halki aa?n?ch", low) else
                         "high" if re.search(r"\btez\b|\bhigh\b|full aanch", low) else
                         "medium" if re.search(r"medium|\bmadhyam", low) else None)
            if said_heat:
                s.heat = said_heat
        if spoken := spoken_time(said):
            s.time_hint = spoken
        elif strict and s.time_hint and not TIME_WORDS.search(said):
            s.time_hint = None
        if s.sensory_cue and any(g in s.sensory_cue.lower() for g in GENERIC_CUES):
            s.sensory_cue = None
        if s.dadi_quote and s.dadi_quote == prev_quote:
            s.dadi_quote = None
        else:
            prev_quote = s.dadi_quote
    # a step whose words are only a piece of another step's words is a repeat
    norm = [" ".join(_words(s.dadi_quote or "").split()) for s in steps]
    steps = [s for i, s in enumerate(steps)
             if not norm[i] or not any(j != i and norm[i] in norm[j] and (len(norm[j]) > len(norm[i]) or j < i)
                                       for j in range(len(steps)) if norm[j])]
    if strict:
        steps = [s for s in steps if s.dadi_quote or keys_in(s.instruction, FOODS) or food_keys(s.instruction)
                 or re.search(r"serve|garnish|khaa", s.instruction, re.I)]  # "let it rest": she never said that
    for n, s in enumerate(steps, 1):
        s.number = n
    said = set(mentioned)
    for s in steps:
        s.instruction = _drop_invented(s.instruction, said)
        _add_actions(s)
    if strict:
        _ground_cues(steps, output_language)
    _attach_orphans(steps, transcript, output_language)
    _mention_forgotten(steps)
    r.steps = steps
    if strict:
        r.dadi_tips = [t for t in r.dadi_tips if _grounded_tip(t, transcript)]
    if not _title_ok(r.title, transcript):
        dish = dish_in(transcript)
        main = main_food(transcript)
        r.title = (" ".join(w if w in ("ka", "ki", "ke") else w.capitalize() for w in dish.split()) if dish else
                   f"{main.title()} recipe" if main else
                   ("घर की रेसिपी" if output_language == "hindi" else "Home recipe"))
    # anyone can send a recipe: "Dadi's Gajar Halwa" -> "Gajar Halwa"
    plain = re.sub(r"^(?:dadi|daadi|nani|naani|maa|mummy|mom)(?:'s|’s| ka| ki| ke)\s+|^(?:दादी|नानी|माँ) (?:का|की|के)\s+",
                   "", r.title, flags=re.I)
    if plain and plain != r.title:
        r.title = plain[:1].upper() + plain[1:]
    if r.total_time.strip().lower() in _EXAMPLE_VALUES or not re.search(r"\d", r.total_time):
        r.total_time = _total_time(r.steps) or "ask her"
    if r.servings.strip().lower() in _EXAMPLE_VALUES:
        r.servings = "about 4 (estimate)"
    if not r.questions_for_cook or all(_GENERIC_Q.search(q.question) for q in r.questions_for_cook):
        r.questions_for_cook = _questions(r, output_language)
    else:
        r.questions_for_cook = [q for q in r.questions_for_cook if not _GENERIC_Q.search(q.question)]
    for q in r.questions_for_cook:  # the amounts in a question are the model's guesses: ask plainly
        q.question = re.sub(r"\s{2,}", " ", QTY_RE.sub("", _fix_words(q.question))).replace(" ,", ",")
    # questions about amounts the table already answered well are noise; keep the rest
    for ing in r.ingredients:  # the way families spell it, not the way speech-to-text heard it
        if ing.local_name:
            ing.local_name = _LOCAL_SPELLING.get(ing.local_name.strip().lower(), ing.local_name)
        ing.name = re.sub(r"\((?:meda|maeda)\)", "(maida)", ing.name, flags=re.I)
    return r


_LOCAL_SPELLING = {"meda": "maida", "maeda": "maida", "medha": "maida"}


# --- The "Andaaz decoder": her words, with every vague amount, time and cue explained --------------

@dataclass
class Span:
    start: int
    end: int
    kind: str      # "amount" | "heat" | "time" | "cue"
    label: str     # what it means, e.g. "3/4 cup (~150 g) of sugar"


def decode(transcript: str) -> list[Span]:
    """Where in her words each vague amount, time and 'ready when' cue is, and what it means."""
    low = transcript.lower()
    spans: list[Span] = []
    for key, amts in ingredient_amounts(transcript).items():
        kpos = low.find(key)
        for a in amts:
            if a.exact:
                continue
            hits = [m.start() for m in re.finditer(re.escape(a.phrase.lower()), low)]
            if not hits:
                continue
            start = min(hits, key=lambda h: abs(h - kpos))
            eng = FOODS[key].split(" (")[0]
            name = key if eng.lower() == key else f"{key} ({eng})"
            spans.append(Span(start, start + len(a.phrase), "amount", f"{_short(a.quantity)} of {name}"))
    for m in re.finditer(r"\b(dh[ie]e?m[ie]?|halki|tez|tej|medium|madhyam|full|slow|low|high)\s+(aa?n?ch|aanch|aaj|aanj|flame|gas)\b",
                         low):
        word = m.group(1)
        level = ("low" if re.match(r"dh|halki|slow|low", word) else "high" if re.match(r"tez|tej|full|high", word)
                 else "medium")
        spans.append(Span(m.start(), m.end(), "heat", f"{level} flame"))
    for m in _SPOKEN_TIME.finditer(transcript):
        if t := spoken_time(m.group(0)):
            spans.append(Span(m.start(), m.end(), "time", t))
    for pat, text in CUES:
        for m in re.finditer(pat, low):
            # stretch to whole words: "gehra" -> "gehra ho jaaye"
            end = m.end() + (len(re.match(r"\w*", low[m.end():]).group(0)))
            spans.append(Span(m.start(), end, "cue", text))
    spans.sort(key=lambda s: (s.start, -(s.end - s.start)))
    out: list[Span] = []
    for s in spans:
        if out and s.start == out[-1].start and s.end == out[-1].end and s.kind == out[-1].kind == "amount":
            q_prev, _, n_prev = out[-1].label.partition(" of ")
            q_new, _, n_new = s.label.partition(" of ")
            out[-1].label += f", {n_new}" if q_prev == q_new else f"; {s.label}"  # "ek mutthi" -> kaju, badam, kishmish
        elif not out or s.start >= out[-1].end:
            out.append(s)
    return out


# --- A draft without any AI: when the model isn't available (e.g. Bedrock not enabled yet) ---------

DRAFT_MODEL = "kitchen table only (AI model not available)"


_DONE = re.compile(r"\b(?:taiyaa?r|tayyar|ready)\s+(?:ho\s+)?(?:jaa?ye?ga|jaa?yegi|gaya|gayi|hai)\b", re.I)


def draft(transcript: str, output_language: str = "english") -> Recipe:
    """A recipe built only from her words and the kitchen table: no language model at all.

    Ingredients and amounts come from the kitchen table, steps are her own cooking sentences in her
    order, with the flame, time and 'ready when' read from her words. Rough, but nothing in it is made up.
    """
    from .schema import Step
    text, _ = focus(punctuate(transcript), 400)  # typed notes often have no full stops either
    sentences = [x.strip() for x in re.split(r"(?<=[.!?।])\s+|\n+", text) if x.strip()]
    # A garbled scrap ("Uske sath Big m.") belongs to the sentence after it: join, don't drop
    joined: list[str] = []
    for x in sentences:
        if joined and len(joined[-1].split()) <= 4 and not (food_keys(joined[-1]) or _COOKING_SIGNAL.search(joined[-1])):
            joined[-1] = joined[-1].rstrip(".!?। ") + " " + x
        else:
            joined.append(x)
    sentences = joined
    # A sentence with no action of hers ("Lal wali Delhi gajar, sardi mein hi milti hai", "Jab ghee kinare
    # chhodne lage, tab samajh le ban gaya") belongs to the step before it: its words, time and 'ready when'
    # go there, so every step is something to do and nothing she said is lost.
    units: list[list[str]] = []
    done: str | None = None
    for x in sentences:
        if _DONE.search(x) and units and x is sentences[-1]:  # "aapka cake taiyar ho jayega": the last step
            done = x[:1].upper() + x[1:]
            continue
        if not (food_keys(x) or _COOKING_SIGNAL.search(x) or _amount_spans(x) or _verbs(x)):
            continue  # "Ab isko moti wali side se kaddukas kar le" names no food, but is a step
        if re.match(r"\W*(?:ingredients?|you will need|you need|saamagri|samagri|saamagriyan|cheezein)\b", x, re.I) \
                or (len(_amount_spans(x)) >= 2 and not _COOKING_SIGNAL.search(x) and not _ENDS.search(x + " x")
                    and not re.search(r"\b(?:daa?l|mila|kar|add|mix|put|pour)", x, re.I)):
            continue  # her list of what she'll use: the ingredients come from the kitchen table instead
        if _verbs(x) or not units:
            units.append([x])
        else:
            units[-1].append(x)
    steps = [_draft_step(i + 1, u, output_language) for i, u in enumerate(units)]
    qty_of_step = _amounts_for_steps(transcript, units, steps, output_language)
    if any(qty_of_step):
        steps = [_draft_step(i + 1, u, output_language, q) for i, (u, q) in enumerate(zip(units, qty_of_step))]
    if done:
        steps.append(Step(number=len(steps) + 1,
                          instruction={"english": "It's ready.", "hindi": "तैयार है।"}.get(output_language, "Taiyaar hai."),
                          dadi_quote=done))
    if not keys_in(transcript, FOODS) and not any(food_keys(x) for x in sentences):
        from .schema import Question
        return Recipe(title="No recipe found", language_detected="Hinglish", servings="-", total_time="-",
                      winter_note="This recording doesn't seem to be about cooking.", ingredients=[], steps=[],
                      confidence="low",
                      questions_for_cook=[Question(question="Could you record the cook while they cook, saying what "
                                                            "goes in and how much (in their own words)?",
                                                   why="The app needs cooking talk: foods, amounts, steps.")])
    dish = dish_in(transcript)
    main = main_food(transcript)
    title = (" ".join(w if w in ("ka", "ki", "ke") else w.capitalize() for w in dish.split()) if dish
             else f"{main.title()} recipe" if main else "Home recipe")
    r = Recipe(title=title, language_detected="Hinglish", servings="ask her", total_time=_total_time(steps) or "ask her",
               winter_note="Written down from the cook's own words, with every amount measured.",
               ingredients=[], steps=steps, confidence="low")
    # the same check fills in every food she named with the kitchen-table amount, and the questions to ask her
    built = [s.instruction for s in r.steps]
    r = clean(r, transcript, output_language, strict=False)
    if len(r.steps) == len(built):  # draft steps are read from her words already: keep them as built
        for s, line in zip(r.steps, built):
            s.instruction = line
    if output_language == "hindi":  # Devanagari all the way: "Gajar" -> "गाजर"
        from .draft_lang import FOODS_HI
        for ing in r.ingredients:
            k = re.sub(r"\s*\(.*", "", ing.name).strip().lower()
            if k in FOODS_HI:
                ing.name, ing.local_name = FOODS_HI[k], None
        if not dish and main in FOODS_HI:
            r.title = f"{FOODS_HI[main]} की रेसिपी"
        elif not dish:
            r.title = "घर की रेसिपी"
    elif output_language == "hinglish" and not dish:
        r.title = f"{main.title()} ki recipe" if main else "Ghar ki recipe"
    # the same few questions in every language: what's missing from the steps first, then the vaguest amounts
    r.questions_for_cook = (_unused(r, units, output_language) + _questions(r, output_language))[:MAX_QUESTIONS]
    return r


MAX_QUESTIONS = 3
UNUSED_WHY = "It's in the list, but no step says when it goes in."


def _unused(r: Recipe, units: list[list[str]], output_language: str = "english") -> list:
    """'½ cup cooking oil' in her list but in no step: a first-time cook would be stuck. Ask her, first."""
    from .schema import Question
    from .translit import has_devanagari
    used = {FOODS[k].split(" (")[0] for u in units for k in _keys_named(" ".join(u))}
    out = []
    for ing in r.ingredients:
        keys = food_keys(f"{ing.name} {ing.local_name or ''}") or [k for k, v in _FOODS_HI_ITEMS() if v == ing.name]
        names = {FOODS[k].split(" (")[0] for k in keys}
        if names and not names & used and "water" not in names:
            q = re.sub(r"\s*\(~[^)]*\)", "", ing.quantity)
            name = _base_name(ing)
            q = _hindi_units(q) if has_devanagari(name) else q
            text = (f"{name} ({q}) कब डालना है?" if has_devanagari(name) else
                    f"{name} ({q}) kab daalna hai?" if output_language == "hinglish" else
                    f"When does the {name[:1].lower() + name[1:]} ({q}) go in?")
            out.append(Question(question=text, why=UNUSED_WHY))
    return out


def _FOODS_HI_ITEMS():
    from .draft_lang import FOODS_HI
    return [(k, v) for k, v in FOODS_HI.items() if k in FOODS]


def _amounts_for_steps(transcript: str, units: list[list[str]], steps: list, output_language: str) -> list[dict]:
    """Which amount goes in which step: the first step that works with a food gets its amount; a food
    added twice ("thoda sa ghee" now, "do teen bade chammach" later) gets one part in each step."""
    trial = Recipe(title="x", language_detected="Hinglish", servings="-", total_time="-", winter_note="-",
                   ingredients=[], steps=steps, confidence="low")
    ings = clean(trial, transcript, "english", strict=False).ingredients
    parts: dict[str, list[str]] = {}
    for ing in ings:
        if not _SANE_QTY.search(ing.quantity) or ing.quantity in ("to taste", "ask her"):
            continue
        about = {"english": "about ", "hindi": "लगभग "}.get(output_language, "lagbhag ") if ing.is_estimate else ""
        qs = [re.sub(r"\s*\(~[^)]*\)", "", p).removesuffix(" later").strip()
              for p in ing.quantity.removesuffix(" later").split(" + ")]
        if output_language == "hindi":
            qs = [_hindi_units(q) for q in qs]
        for k in food_keys(f"{ing.name} {ing.local_name or ''}"):
            parts.setdefault(FOODS[k].split(" (")[0], [about + q for q in qs])
    out = []
    for u in units:
        q = {}
        if _verbs(u[0]):
            for k in _keys_named(u[0]):
                name = FOODS[k].split(" (")[0]
                if parts.get(name):
                    q[name] = parts[name].pop(0)
        out.append(q)
    return out


_HI_UNITS = [("tbsp", "बड़े चम्मच"), ("tsp", "छोटे चम्मच"), ("cups", "कप"), ("cup", "कप"), ("kg", "किलो"),
             ("litre", "लीटर"), ("drops", "बूँद"), ("to", "से"), ("pinch", "चुटकी"), ("g", "ग्राम"), ("ml", "मिली")]


def _hindi_units(q: str) -> str:
    for en, hi in _HI_UNITS:
        q = re.sub(rf"\b{en}\b", hi, q)
    return q


_HI_STATE = {"fluffy": "फूला हुआ", "smooth": "चिकना", "soft": "नरम", "golden": "सुनहरा", "light": "हल्का"}


def _draft_step(number: int, unit: list[str], output_language: str, qty: dict[str, str] | None = None):
    """One step from one of her actions, plus the sentences about it that follow (her 'ready when', her tips)."""
    from .draft_lang import FOODS_HI, local_step, toothpick
    from .schema import Step
    from .translit import to_roman
    head, whole = unit[0], " ".join(unit)
    low = whole.lower()
    heat = ("low" if re.search(r"dhh?[ie]e?m|halki aa?n?ch|\blow\b", low) else
            "high" if re.search(r"\btez\b|\bhigh\b|full aa?n?ch", low) else
            "medium" if re.search(r"medium|madhyam", low) and HEAT_WORDS.search(low) else "none")
    cues = list(dict.fromkeys(t for p, t in CUES if re.search(p, low)))
    if output_language == "hindi":
        cues = [CUES_HI.get(c, c) for c in cues]
    elif output_language == "hinglish":
        cues = [to_roman(CUES_HI[c]) if c in CUES_HI else c for c in cues]
    cue = "; ".join(cues)
    time = spoken_time(head) or spoken_time(whole)
    said = whole[:1].upper() + whole[1:]
    if output_language == "english":
        line = _english_step(head, qty)
        if not line or len(line.split()) < 2:
            line = _english_fallback(head, line)  # every step reads in English; her words stay below it
    else:
        hlow = head.lower()
        verbs, keys = _verbs(head), _keys_named(head)
        hi = output_language == "hindi"
        what, extra, where = "", [], ""
        if re.search(r"dry ingredients", hlow):
            what = ("सूखी सामग्री को घोल में" if hi else "Dry ingredients ko batter mein") \
                if re.search(r"\bbatter\b", hlow) else ("सूखी सामग्री" if hi else "Dry ingredients")
        elif not keys and re.search(r"\bbatter\b", hlow):
            what = "घोल" if hi else "Batter"
        if re.search(r"cake tin|\btin\b", hlow) and "add" in verbs:
            where = (("बटर पेपर लगे " if hi else "Butter paper lage ") if "butter paper" in hlow else "") + \
                ("केक टिन में" if hi else "cake tin mein")
            where = where[:1].upper() + where[1:]
            what = what or ("घोल" if hi else "batter")
        if "grate" in verbs and re.search(r"mot[ie]\s+(?:wali|wale|waali)?\s*(?:side|taraf)", hlow):
            extra.append("मोटी तरफ़ से" if hi else "moti side se")
        if not keys and not what and re.search(r"\b(?:isko|isse|ise|usko|inko|unko)\b", hlow):
            what = "इसे" if hi else "Isko"
        if not keys and not what and "shape into balls" not in verbs and re.search(r"\bgol[ea]\b|\bgoliy", hlow):
            what = "गोले" if hi else "Gole"  # "dhire dhire gole dal denge"
        elif not keys and not what and re.search(r"chaa?shni\s+(?:me|men|mein)\b", hlow) and (d := dish_in(head)):
            what = "चाशनी में" if hi else f"{d.capitalize()} ko chashni mein"
        if re.search(r"thoda[ -]thoda|little by little", hlow):
            extra.append("थोड़ा-थोड़ा करके" if hi else "thoda thoda karke")
        if re.search(r"pre ?heated oven|pri ?h[ie]e?ted o", hlow):
            extra.append("पहले से गरम ओवन में" if hi else "pehle se garam oven mein")
        if temp := re.search(r"(\d{2,3})\s*°?\s*(?:c\b|degree|digri)", hlow):
            extra.append(f"{temp.group(1)}°C पर" if hi else f"{temp.group(1)}°C par")
        if m := re.search(r"\b(fluffy|smooth|soft|golden|light)\s+hone\s+tak\b", hlow):
            extra.append(f"{_HI_STATE[m.group(1)]} होने तक" if hi else f"{m.group(1)} hone tak")
        if _THICK_IF.search(hlow):
            extra.insert(0, "")  # placeholder keeps order simple; the condition goes in front below
            extra.pop(0)
        line = toothpick(head, output_language, time) or local_step(verbs, keys, output_language, heat=heat,
                          time=time if verbs and verbs[-1] in ("bake", "boil", "roast", "cook", "stir", "fry", "soak") else None,
                          again=bool(re.search(r"\bphir se\b(?!\s+patla)", hlow)),
                          hot=bool(re.search(r"garam[ -]garam", hlow)),
                          keep=bool(re.search(r"chalaa?te\s+(?:reh|raho|rahe|rahen|rahiye)|lagaa?taa?r", hlow)),
                          where=(("कड़ाही में" if output_language == "hindi" else "Kadhai mein")
                                 if re.search(r"\b(?:kadhai|kadai|kadhaai)\s+(?:mein|men|me)\b", hlow) else where),
                          what=what, extra=tuple(extra),
                          qty={k: qty[FOODS[k].split(" (")[0]] for k in keys if qty and FOODS[k].split(" (")[0] in qty})
        if line and (c := _THICK_IF.search(hlow)) and not toothpick(head, output_language, time):
            line = (f"अगर {'घोल' if c.group(1) in ('batter', 'ghol') else c.group(1)} गाढ़ा हो तो " if hi
                    else f"Agar {c.group(1)} thick ho to ") + line[:1].lower() + line[1:]
        if line and _FLOWY.search(hlow):
            line = line.rstrip("।.") + (", जब तक घोल आसानी से न बहने लगे।" if hi else ", jab tak batter aasani se na behne lage.")
        if not line and output_language == "hindi":
            foods = ", ".join(dict.fromkeys(FOODS_HI.get(k, k) for k in keys))
            line = (f"{foods}: जैसा नीचे बताया है।" if foods else "जैसा नीचे बताया है, वैसे करें।")
        elif not line:
            line = said  # Hinglish: her own words already are Hinglish
    return Step(number=number, instruction=line, dadi_quote=said if said != line else None,
                heat=heat, time_hint=time, sensory_cue=(cue[:1].upper() + cue[1:]) if cue else None)


# Imperative cooking verbs that end an instruction: "...garam karo", "...daal do", "...ubaalo".
_ENDS = re.compile(
    r"\b((?:daa?lo|daa?l\s+do|daa?l\s+de|daa?l\s+dijiye|karo|kar\s+lo|kar\s+do|kar\s+dijiye|kar\s+lijiye|"
    r"ubaa?lo|ubaal\s+lo|milao|mila\s+do|mila\s+lo|bhuno|bhoon\s+lo|bhun\s+lo|pakao|paka\s+lo|chalao|chala\s+do|"
    r"rakho|rakh\s+do|rakh\s+de|nikalo|nikaal\s+lo|chhaa?no|chhaan\s+lo|dhako|dhak\s+do|dhak\s+de|kaato|kaat\s+lo|"
    r"bhigo\s+do|bhigo\s+ke\s+rakho|ghisso|kaddukas\s+karo|pees\s+lo|bana\s+lo|bel\s+lo|tal\s+lo|sek\s+lo|"
    r"banao|bana\s+do|utaar\s+lo|utaaro|parosna|paroso|serve\s+karo|add\s+karo|stir\s+karo|"
    # the polite recipe-video forms: "daalen", "milaen", "bake karen"
    r"daa?len|daa?lein|karen|karein|kar\s+len|kar\s+lein|milaa?en|milaa?yen|chhaa?n\s+len|phent?en|"
    r"rakhen|rakh\s+den|nikaa?len|pakaa?en|bhunen|ubaa?len|chalaa?en|dhak\s+den|kaat\s+len|"
    # how grandmothers say it: "daal denge", "bana lenge", "garam karenge", "hone chahiye"
    r"[a-z]+\s+(?:denge|lenge|dijiye|lijiye)|karenge|rakhenge|talenge|pakayenge|milayenge|banayenge|daalenge|"
    r"chahiye|chahie))"
    r"(?=\s+(?!(?:aur|ya|tab|to|ki|ke|ka|hai|hain|na|tak)\b)(?!jab\s+tak\b)\w)", re.I)


# "...na aaye phir doodh daalo": 'phir' / 'uske baad' starts a new instruction ('phir se' = again).
_THEN = re.compile(r"(?<=\w)(?=\s+(?:phir|fir|uske\s+baa?d|iske\s+baa?d|ab(?!\s+tak))\b(?!\s+se\b))", re.I)


_FRACTIONS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3", "⅛": "1/8"}


def fractions(text: str) -> str:
    """Typed recipes use "1½ cup" and "½ tsp": written out as "1 1/2" and "1/2" so every amount is read right."""
    return re.sub(r"(\d)?\s*([½¼¾⅓⅔⅛])",
                  lambda m: (m.group(1) + " " if m.group(1) else " ") + _FRACTIONS[m.group(2)], text).replace("  ", " ")


def punctuate(text: str, min_words: int = 14) -> str:
    """Voice transcripts often come without full stops: one 60-word line for five steps.

    Long unpunctuated sentences get a full stop after each cooking instruction, so every action
    becomes its own step and amounts stay with the food in the same instruction. Her words are kept.
    """
    text = fractions(text)
    # Transcribe writes "½" as "11/2/2" and "1½" as "11/2": a recipe never means eleven halves
    text = re.sub(r"(?<![\d/])1([13]/[24])/[24](?![\d/])", r"\1", text)
    text = re.sub(r"(?<![\d/])([1-9])([13]/[234])(?![\d/])", r"\1 \2", text)
    out = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?।])\s+", line)
        fixed = []
        for p in parts:
            if len(p.split()) >= min_words:
                p = _ENDS.sub(r"\1.", p)
                p = _THEN.sub(".", p)
                p = re.sub(r"\.(\s+)(\w)", lambda m: "." + m.group(1) + m.group(2).upper(), p)
            fixed.append(p)
        new = " ".join(fixed)
        out.append(new[:1].upper() + new[1:] if new != line else line)
    return "\n".join(out)


# Her verbs -> the English action, for drafts written in English (no AI). Order = how she says them.
_VERBS_EN = [
    (r"chhaa?n|chhann?i|\bsift", "sift"), (r"phen?t|\bpha+t(?:en|o|ein)\b|whisk|\bbeat", "whisk"), (r"cut and fold|\bfold", "fold in"),
    (r"\bmila|milaa?e|milaa?o|milaa?y|\bmix", "mix"), (r"\bghol\b", "make a batter with"),
    (r"preheat(?!ed)", "preheat"), (r"\bbake\b|\bbek\b", "bake"), (r"ubaa?l|\bboil", "boil"),
    (r"bhoo?n|\bbhun|\broast", "roast"), (r"\btal\b|\btalo\b|\btaln[ae]\b|\btalenge|\bfry", "fry"), (r"\bsek|\bsenk", "toast"),
    (r"\bbel\b|\bbelo\b", "roll out"), (r"garam kar|\bheat", "heat"), (r"pakaa?o|pakaa?e|\bpaka\b|pakne de|\bcook\b", "cook"),
    (r"chalaa?o|chalaa?e|chalate|\bstir", "stir"), (r"\bkaat|\bkato\b|\bchop", "chop"), (r"\bdho\b|\bdho ke\b|\bdho lo\b|\bwash", "wash"),
    (r"\bchheel|\bpeel", "peel"), (r"\bpees\b|\bpees lo|\bpeeso\b|\bgrind|\bblend", "grind"),
    (r"kaddukas|\bgrate", "grate"), (r"bhigo|bhigne|\bsoak|chhod\s+(?:denge|do|de|dijiye|den)\b", "soak"),
    (r"\bgol[ea]i?\s+bana|\bgoliy[aā]n?\s+bana|\bladd?oo?\s+bana|\bpede?\s+bana", "shape into balls"), (r"dhak|\bcover", "cover"),
    (r"nikaa?l|\btake out", "take out"), (r"\btap\b", "tap"), (r"check kar|\bcheck\b", "check"),
    (r"paroso|parosna|\bserve|garam[ -]garam (?:khaa?na|khao|khilao|khaiye)", "serve"),
    (r"\bupar se\b(?!\s+dhak)|\bgarnish|\bsaja(?:o|en|ein|a do)?\b", "top with"), (r"\bdaa?l(?:o|en|ein|e|kar|akar|enge|\s+(?:do|de|dijiye|kar|ke|denge|dena|dein))\b|\bdaal\b(?!\s+(?:ka|ki|ke)\b)|\badd\b|\bput\b",
                                            "add"),
    (r"\ble\s+(?:lenge|lo|lijiye|len)\b|\blena\b", "take"),
]


def _english_fallback(sentence: str, short: str | None = None) -> str:
    """An English line for a step the verb table can't read, built only from what she named.
    Her own words are shown right under it, so nothing is lost and nothing is made up."""
    keys = [k for k in food_keys(sentence) if k not in negated(sentence)]
    foods = list(dict.fromkeys(FOODS[k].split(" (")[0] for k in keys))
    what = (", ".join(foods[:-1]) + " and " + foods[-1]) if len(foods) > 1 else (foods[0] if foods else "")
    if short:  # "Mix." -> "Mix, as she says below."
        return short.rstrip(".") + (f" the {what}" if what and what not in short else "") + ", as said below."
    if what and re.search(r"\b(?:uske|iske|is ke|us ke)\s+sath\b|\bbhi\b", sentence, re.I):
        return f"Add the {what} too, as said below."  # "uske sath vanilla bhi": with it, the vanilla too
    if what:
        return f"Work with the {what}, as said below."
    return "Carry on as said below."


_THICK_IF = re.compile(r"\bagar\s+(batter|ghol|mixture|dough|aata|atta)\s+(?:bahut\s+|zyada\s+)?"
                       r"(?:thik|thick|gaa?dha|gaa?rha|sakht)\s+(?:ho|hai|lage)\b")
_FLOWY = re.compile(r"\b(?:phloi|phlowi|flowy|flowi|flowing|behta|bahta)\s+batter\s+hone\s+tak\b")


def _verbs(sentence: str) -> list[str]:
    """Her actions in this sentence, as English verbs, in the order she does them."""
    low = sentence.lower()
    hits = []
    for pattern, verb in _VERBS_EN:
        if (m := re.search(pattern, low)) and verb not in [v for _, v in hits]:
            if verb == "add" and any(v in ("sift", "top with") for _, v in hits):
                continue  # "daal kar ... chhan len": the sifting is the step; "upar se kaju daal": top with
            hits.append((m.start(), verb))
    verbs = [v for _, v in sorted(hits)]
    if "fold in" in verbs and "mix" in verbs:  # "cut and fold method se milaen": folding is the mixing
        verbs = [v for v in verbs if v != "mix"]
    if "add" in verbs and len(verbs) > 1:  # "daal kar milaen": add, then mix
        verbs = ["add"] + [v for v in verbs if v != "add"]
    if not verbs and (keys := food_keys(sentence)) and (
            re.search(r"\b(?:uske|iske|is ke|us ke)\s+sath\b", low)
            or any(re.search(rf"\b{re.escape(k)}\s+(?:\w+\s+)?bhi\b", low) for k in keys)):
        verbs = ["add"]  # "uske sath vanilla bhi": the vanilla goes in too
    return verbs


def _keys_named(sentence: str) -> list[str]:
    """The foods this step works with (not "nahi daalna" ones; "full cream doodh" is milk)."""
    return [k for k in food_keys(sentence) if k not in negated(sentence)]


def _english_step(sentence: str, qty: dict[str, str] | None = None) -> str | None:
    """'Batter ko taip taip karen aur 180°C par preheated oven men 25 minute tak bek karen' ->
    'Tap and bake at 180°C for 25 min.'  Only words read from her sentence: her foods, actions, heat and time."""
    low = sentence.lower()
    verbs = _verbs(sentence)
    if not verbs:
        return None
    if "toothpick" in low and "check" not in verbs:  # "agar toothpick bina chipke nikle ... gila ho to 5 min aur"
        t = spoken_time(sentence)
        clean_ = re.search(r"bina chipke|saaf|clean|nikle|nikal", low)
        wet = re.search(r"\bg(?:ee|i|e)la\b|\bwet\b|chipk(?:a|e)\s+(?:ho|hua)", low.replace("bina chipke", ""))
        parts = (["If the toothpick comes out clean, it's done"] if clean_ else []) + \
                ([f"if it's wet, bake {t} more" if t else "if it's wet, bake a little more"] if wet else [])
        if parts:
            line = "; ".join(parts)
            return line[:1].upper() + line[1:] + "."
    keys = _keys_named(sentence)
    foods = [FOODS[k].split(" (")[0] for k in keys]
    foods = list(dict.fromkeys(foods))
    what = (", ".join(foods[:-1]) + " and " + foods[-1]) if len(foods) > 1 else (foods[0] if foods else "")
    if re.search(r"dry ingredients", low):
        what = "the dry ingredients" + (" into the batter" if re.search(r"\bbatter\b", low) else "")
    elif not what and re.search(r"\bbatter\b", low):
        what = "the batter"
    elif what and qty and any(f in qty for f in foods):
        # a first-time cook needs the amount right in the step: "Add 1/2 cup milk", not "Add the milk"
        items = [f"{qty[f]} {f}" if f in qty else f"the {f}" for f in foods]
        what = (", ".join(items[:-1]) + " and " + items[-1]) if len(items) > 1 else items[0]
    elif what:
        what = "the " + what
    elif re.search(r"\b(?:isko|isse|ise|usko|inko|unko)\b", low):
        what = "it"  # "ab isko kaddukas kar le": grate it
    if not what and verbs[0] != "shape into balls" and re.search(r"\bgol[ea]\b|\bgoliy", low):
        what = "the balls"  # "dhire dhire gole dal denge"
    elif not what and (d := dish_in(sentence)) and re.search(r"chaa?shni", low):
        what = "the " + d  # "sare gulab jamun chashni men dalakar": the gulab jamun
    acts = list(verbs[:2])
    if acts[0] == "stir" and re.search(r"chalaa?te\s+(?:reh|raho|rahe|rahen|rahiye)|lagaa?taa?r", low):
        acts[0] = "keep stirring"  # "chalate reh": don't stop
    if acts == ["fold in"]:
        acts = ["gently fold"]
    if acts == ["add"] and not what and re.search(r"cake tin|\btin\b|\bmould\b|\btray\b", low):
        acts, what = ["pour"], "the batter"  # "cake tin ... usme dalen": the batter goes in
    if acts == ["top with"] and not what:
        acts = ["top it"]
    if acts == ["mix"] and not what:
        what = "well" + (" by hand" if re.search(r"\bhaa?th\s+se\b", low) else "")
    if acts[:2] == ["add", "soak"] and what:  # "chashni men dalakar chhod denge"
        line = f"Add {what} to the syrup and let them soak" if re.search(r"chaa?shni", low) else \
            f"Add {what} and let them soak"
        return line + "."
    line = " and ".join(acts)
    line = line[:1].upper() + line[1:] + (f" {what}" if what else "")
    if "grate" in verbs and re.search(r"mot[ie]\s+(?:wali|wale|waali)?\s*(?:side|taraf)", low):
        line += " on the coarse side"
    if re.search(r"\bagar\s+(?:\w+\s+)?sukh", low):  # "agar sukha lage to doodh": only if it's dry
        line = "If the dough feels dry, " + line[:1].lower() + line[1:]
    if c := _THICK_IF.search(low):  # "agar batter thick ho to ... milk daalo": only if it's thick
        line = f"If the {c.group(1)} is too thick, " + line[:1].lower() + line[1:]
    if _FLOWY.search(low):
        line += ", until it flows smoothly off the spoon"
    if re.search(r"\bphir se\b", low) and not re.search(r"phir se\s+patla", low):
        line += " again"  # "phir se bhoon": roast again
    if verbs[-1] == "serve" and re.search(r"garam[ -]garam|\bgaram\b|\bhot\b", low):
        line += " hot"
    if re.search(r"\b(?:kadhai|kadai|kadhaai)\s+(?:mein|men|me)\b", low) and verbs[0] in ("add", "heat"):
        line += " to the kadhai"
    if re.search(r"\bmedium\s+aa?n?ch|madhyam", low):
        line += " on medium heat"
    elif re.search(r"dhh?[ie]e?m[ie]?\s+(?:aa?n?ch|gas|gais)|(?:gas|gais|aa?n?ch)\s+dhh?[ie]e?m|halki\s+aa?n?ch|"
                   r"\blow (?:flame|heat)", low):
        line += " on low heat"
    elif re.search(r"\btez\s+aa?n?ch|\bhigh (?:flame|heat)|full\s+aa?n?ch", low):
        line += " on high heat"
    if re.search(r"chaa?shni\s+(?:me|men|mein)\b", low) and verbs[0] in ("add", "soak"):
        line += " to the syrup"
    elif re.search(r"chaa?shni\s+banaa?n?e", low):
        line = "For the syrup, " + line[:1].lower() + line[1:]
    if re.search(r"\bchhote[ -]chhote\b", low) and "shape into balls" in verbs:
        line = line.replace("shape into balls", "shape into small balls")
    if re.search(r"\bbowl\b", low) and "sift" in verbs:
        line += " into a bowl"
    if re.search(r"cake tin|\btin\b", low) and "add" in verbs:
        line += " into the cake tin" + (" lined with butter paper" if "butter paper" in low else "")
    if re.search(r"pre ?heated oven|pri ?h[ie]e?ted o", low):
        line += " in a preheated oven"
    if re.search(r"thoda[ -]thoda|little by little|a little at a time", low):
        line += ", a little at a time"
    if temp := re.search(r"(\d{2,3})\s*°?\s*(?:c\b|degree|digri)", low):
        line += f" at {temp.group(1)}°C"
    if (t := spoken_time(sentence)) and "bake" in verbs or (t := spoken_time(sentence)) and verbs[-1] in (
            "boil", "roast", "cook", "stir", "fry", "soak"):
        line += f" for {t}"
    if re.search(r"toothpick", low) and "check" in verbs:
        line = "Check with a toothpick" + (": it should come out clean" if re.search(r"bina chipke|saaf|clean", low) else "")
        if "bake" in verbs and (t := spoken_time(sentence)):
            line += f". If it's wet, bake {t} more"
    if m := re.search(r"\b([a-z]+)\s+hone\s+tak\b", low):  # "fluffy hone tak": until fluffy
        if m.group(1) in ("fluffy", "smooth", "soft", "golden", "brown", "crisp", "thick", "light"):
            line += f", until {m.group(1)}"
            return line + "."
    for p, cue in CUES:
        if re.search(p, low) and verbs[-1] not in cue.lower():
            cue = cue[:1].lower() + cue[1:]
            if re.search(r"\bjab\b(?!\s+tak\b)", low):  # "jab rang gehra ho jaye tab cheeni daalo": when ..., add
                return f"When {cue.removeprefix('the ').removeprefix('it ')}, {line[:1].lower() + line[1:]}." \
                    if not cue.startswith(("the ", "it ")) else f"When {cue}, {line[:1].lower() + line[1:]}."
            line += f", until {cue}"
            break
    if re.search(r"neeche\s+lag|tale?\s+(?:mein|men|me)\s+lag|jal\s+jaa|chipak\s+jaa", low) and "stir" in verbs:
        line += ", so it doesn't stick to the bottom"
    return line + "."
