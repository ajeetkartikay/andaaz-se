"""Devanagari -> Roman Hinglish ("थोड़ा सा घी" -> "thoda sa ghi").

Whisper often writes Hindi speech in Devanagari. The family reads and fixes the transcript in Roman
Hinglish, and the kitchen glossary and table (kitchen.py, measures.py) match Roman words, so we
convert it. Simple rules, tuned for kitchen speech: the way people type Hindi on WhatsApp.
"""

from __future__ import annotations

import re
import unicodedata

_VOWELS = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "ai",
           "ओ": "o", "औ": "au", "ऑ": "o"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
           "ौ": "au", "ॉ": "o"}
_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
         "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh",
         "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "w",
         "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ळ": "l"}
_NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f"}
_OTHER = {"ं": "n", "ँ": "n", "ः": "h", "।": ".", "॥": ".", "ॐ": "om"}
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}
HALANT, NUKTA = "्", "़"


def has_devanagari(text: str, share: float = 0.3) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters) >= share


def _word(w: str) -> str:
    # split into syllables: (consonant or vowel, vowel sound) with None = inherent "a"
    units: list[list] = []  # [roman consonant, vowel or None, is_consonant]
    i = 0
    while i < len(w):
        c = w[i]
        if c in _CONS:
            r = _CONS[c]
            if i + 1 < len(w) and w[i + 1] == NUKTA:
                r = _NUKTA.get(c, r)
                i += 1
            units.append([r, None, True])
        elif c == NUKTA:
            pass
        elif c in _MATRAS and units and units[-1][2]:
            units[-1][1] = _MATRAS[c]
        elif c == HALANT and units and units[-1][2]:
            units[-1][1] = ""
        elif c in _VOWELS:
            units.append(["", _VOWELS[c], False])
        elif c in _OTHER:
            if units:
                units[-1].append(_OTHER[c])
            else:
                units.append([_OTHER[c], "", False])
        elif c in _DIGITS:
            units.append([_DIGITS[c], "", False])
        else:
            units.append([c, "", False])
        i += 1
    # schwa deletion: no "a" at the end of a word ("gajar"), nor in V-Ca-CV ("sunahra", "ilaychi")
    for n, u in enumerate(units):
        if not (u[2] and u[1] is None):
            continue
        if n == len(units) - 1:
            u[1] = "" if n > 0 else "a"
        elif (n > 0 and units[n - 1][1] not in ("", None) and units[n + 1][2]
              and units[n + 1][1] not in (None, "")):
            u[1] = ""
        else:
            u[1] = "a"
    return "".join(u[0] + (u[1] or "") + "".join(u[3:]) for u in units)


# Letter-by-letter spellings people don't type -> the WhatsApp Hinglish spelling the kitchen tables use.
COMMON = {
    "chay": "chai", "gilas": "glass", "minat": "minute", "minit": "minute", "minut": "minute",
    "pahle": "pehle", "dudh": "doodh", "adarak": "adrak", "chini": "cheeni", "ghi": "ghee", "pani": "paani",
    "jira": "jeera", "sunf": "saunf", "ilayachi": "elaichi", "ilaychi": "elaichi", "lahsun": "lehsun",
    "pyaj": "pyaaz", "pyaz": "pyaaz", "dhaniya": "dhaniya", "suji": "suji", "sooji": "suji",
    "dalo": "daalo", "dal do": "daal do", "ubalo": "ubaalo", "usmen": "usme", "jae": "jaye", "jaega": "jayega",
    "anch": "aanch", "dhimi": "dheemi", "tej": "tez", "chammch": "chammach", "chutaki": "chutki",
    "end": "and", "aind": "and", "katori": "katori", "kadahi": "kadhai", "kadhai": "kadhai", "garm": "garam",
}


# English kitchen words that Transcribe (hi-IN) writes in Hindi letters: "बेकिंग पाउडर" -> "beking paudar".
LOANWORDS = {
    "beking": "baking", "bekin": "baking", "paudar": "powder", "paudr": "powder", "shugar": "sugar",
    "sugr": "sugar", "kek": "cake", "kek tin": "cake tin", "owan": "oven", "ovan": "oven", "aven": "oven",
    "tuthpik": "toothpick", "tuthapik": "toothpick", "baitar": "batter", "betar": "batter", "batar": "batter",
    "likwid": "liquid", "likvid": "liquid", "drai": "dry", "ingridients": "ingredients",
    "ingrediyents": "ingredients", "ingridient": "ingredient", "vanila": "vanilla", "wanila": "vanilla",
    "esens": "essence", "essens": "essence", "minats": "minutes", "methad": "method",
    "phold": "fold", "phlaphi": "fluffy", "phlaffi": "fluffy", "prihited": "preheated", "prihit": "preheat",
    "chek": "check", "mikschar": "mixture", "miksar": "mixture", "miksi": "mixie", "graindar": "grinder",
    "mikrowev": "microwave", "maikrowev": "microwave", "tre": "tray",
    "kukar": "cooker", "prashar kukar": "pressure cooker", "presar kukar": "pressure cooker",
    "kream": "cream", "krim": "cream", "kastard": "custard", "chokalet": "chocolate", "chaklet": "chocolate",
    "koko": "cocoa", "chiz": "cheese", "batar milk": "buttermilk", "sos": "sauce", "ketchap": "ketchup", "bred": "bread", "mayonez": "mayonnaise", "yist": "yeast",
    "kat and fold": "cut and fold", "kat end fold": "cut and fold", "batter pepar": "butter paper",
    "baitar pepar": "butter paper", "batar pepar": "butter paper", "pepar": "paper", "bek": "bake", "bek karen": "bake karen",
    "taip": "tap", "prihit": "preheat", "bol men": "bowl men", "bol mein": "bowl mein", "temparechar": "temperature", "digri": "degree", "digris": "degrees", "midiyam": "medium",
}
_LOAN = re.compile(r"\b(?:" + "|".join(sorted((re.escape(k) for k in LOANWORDS), key=len, reverse=True))
                   + r")\b", re.I)


def _common(w: str) -> str:
    return COMMON.get(w, w)


def to_roman(text: str) -> str:
    """Convert the Devanagari words in text; leave English and Roman words as they are."""
    text = unicodedata.normalize("NFD", text)  # "ड़" as one letter -> "ड" + nukta, which _word knows
    out = re.sub(r"[\u0900-\u0963\u0966-\u097f]+", lambda m: _common(_word(m.group(0))), text)
    out = unicodedata.normalize("NFC", out)
    out = _LOAN.sub(lambda m: LOANWORDS[m.group(0).lower()], out)
    out = re.sub(r"\b([a-z]{4,})\1\b", r"\1 \1", out)  # "थोड़ाथोड़ा" said as one word -> "thoda thoda"
    out = out.replace("।", ".").replace("॥", ".")
    return re.sub(r"\s+([.,!?])", r"\1", out)
