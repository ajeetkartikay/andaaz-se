"""Devanagari -> Roman Hinglish ("थोड़ा सा घी" -> "thoda sa ghi").

Whisper often writes Hindi speech in Devanagari. The family reads and fixes the transcript in Roman
Hinglish, and the kitchen glossary and table (kitchen.py, measures.py) match Roman words, so we
convert it. Simple rules, tuned for kitchen speech: the way people type Hindi on WhatsApp.
"""

from __future__ import annotations

import re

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
    "katori": "katori", "kadahi": "kadhai", "kadhai": "kadhai", "garm": "garam",
}


def _common(w: str) -> str:
    return COMMON.get(w, w)


def to_roman(text: str) -> str:
    """Convert the Devanagari words in text; leave English and Roman words as they are."""
    out = re.sub(r"[\u0900-\u0963\u0966-\u097f]+", lambda m: _common(_word(m.group(0))), text)
    out = out.replace("।", ".").replace("॥", ".")
    return re.sub(r"\s+([.,!?])", r"\1", out)
