"""Read a recipe step aloud with Amazon Polly, for hands-free cooking (Cook mode)."""

from __future__ import annotations

import functools

import boto3

from .config import settings


def voice_language(output_language: str) -> str:
    """English recipes are read in Indian English ("Step one"), Hindi and Hinglish ones in Hindi."""
    return "en-IN" if output_language == "english" else "hi-IN"


@functools.lru_cache(maxsize=128)
def speak(text: str, language: str = "hi-IN") -> bytes:
    """MP3 bytes of `text` in Kajal/Aditi, Indian voices that speak both Hindi and Indian English."""
    polly = boto3.client("polly", region_name=settings.region)
    text = text[:2900]  # Polly's limit is 3000 characters
    try:
        out = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Kajal", Engine="neural",
                                      LanguageCode=language)
    except Exception:  # neural voice not available -> standard bilingual voice
        out = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Aditi", LanguageCode=language)
    return out["AudioStream"].read()


def speak_all(texts: tuple[str, ...], language: str = "hi-IN") -> bytes:
    """Every step, one after another, as one MP3 (MP3 frames play back to back when joined)."""
    return b"".join(speak(t, language) for t in texts)


_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
          "seventeen eighteen nineteen twenty").split()


import re  # noqa: E402

# How a cook says an amount out loud. A voice reading "1 1/2 cup" says "one one slash two cup";
# a person says "one and a half cups", or "dedh cup" in Hindi.
_FRAC_EN = {"1/2": "half", "1/4": "a quarter", "3/4": "three quarters", "1/3": "a third", "2/3": "two thirds",
            "1/8": "an eighth"}
_FRAC_HG = {"1/2": "aadha", "1/4": "chauthai", "3/4": "paun", "1/3": "ek tihaai", "2/3": "do tihaai",
            "1/8": "aathwan hissa"}
_FRAC_HI = {"1/2": "आधा", "1/4": "चौथाई", "3/4": "पौन", "1/3": "एक तिहाई", "2/3": "दो तिहाई", "1/8": "आठवाँ हिस्सा"}
_UNITS_EN = [("tsp", "teaspoon"), ("tbsp", "tablespoon"), ("kg", "kilo"), ("g", "grams"), ("ml", "millilitres"),
             ("min", "minutes"), ("°C", " degrees"), ("°", " degrees")]
_UNITS_HG = [("tsp", "chhota chammach"), ("tbsp", "bada chammach"), ("kg", "kilo"), ("g", "gram"), ("ml", "ml"),
             ("min", "minute"), ("°C", " degree"), ("°", " degree")]
_UNITS_HI = [("tsp", "छोटा चम्मच"), ("tbsp", "बड़ा चम्मच"), ("kg", "किलो"), ("g", "ग्राम"), ("ml", "मिली"),
             ("min", "मिनट"), ("°C", " डिग्री"), ("°", " डिग्री")]


def spoken(text: str, output_language: str = "english") -> str:
    """Amounts, units and symbols the way a person says them, for the read-aloud voice."""
    lang = output_language if output_language in ("hindi", "hinglish") else "english"
    frac = {"english": _FRAC_EN, "hinglish": _FRAC_HG, "hindi": _FRAC_HI}[lang]
    units = {"english": _UNITS_EN, "hinglish": _UNITS_HG, "hindi": _UNITS_HI}[lang]
    to = {"english": " to ", "hinglish": " se ", "hindi": " से "}[lang]
    t = text.replace("~", "about " if lang == "english" else "लगभग ")
    if lang == "hinglish":  # the Hindi voice says Roman "lagbhag" as "lag-bhaag": give it the Hindi word
        t = re.sub(r"\blagbhag\b", "लगभग", t, flags=re.I)
    t = re.sub(r"(?<=\d)\s*-\s*(?=\d)", to, t)  # "1-2 tbsp": one to two

    def mixed(m: re.Match) -> str:  # "1 1/2" -> one and a half / dedh / डेढ़
        whole, part = int(m.group(1)), m.group(2)
        if lang == "english":
            return f"{whole} and {'a half' if part == '1/2' else frac[part]}"
        if part == "1/2":
            special = {1: ("dedh", "डेढ़"), 2: ("dhaai", "ढाई")}
            if whole in special:
                return special[whole][lang == "hindi"]
            return ("साढ़े " if lang == "hindi" else "saadhe ") + str(whole)
        if part == "1/4":
            return ("सवा " if lang == "hindi" else "sawa ") + str(whole)
        if part == "3/4":
            return ("पौने " if lang == "hindi" else "paune ") + str(whole + 1)
        return f"{whole} {frac[part]}"
    t = re.sub(r"\b(\d+) (1/2|1/4|3/4|1/3|2/3|1/8)\b", mixed, t)
    if lang == "english":  # "1/2 cup" -> half a cup
        t = re.sub(r"(?<![\d/])(1/2|1/4|3/4|1/3|2/3|1/8)\s+(cups?|teaspoons?|tsp|tablespoons?|tbsp|kg|litres?)\b",
                   lambda m: f"{frac[m.group(1)]}{' a' if m.group(1) in ('1/2',) else ' of a' if m.group(1) != '1/4' else ''} "
                             f"{m.group(2)}", t)
    t = re.sub(r"(?<![\d/])(1/2|1/4|3/4|1/3|2/3|1/8)(?![\d/])", lambda m: frac[m.group(1)], t)
    for short, word in units:
        t = re.sub(rf"(?<=[\d\s]){re.escape(short)}(?![\w])" if short[0] == "°" else rf"\b{re.escape(short)}\b",
                   word, t)
    return re.sub(r"\s{2,}", " ", t).replace(" .", ".")


def step_script(number: int, instruction: str, cue: str | None, output_language: str = "english") -> str:
    """What Cook mode reads aloud. In English the number is a word, so no voice says "step ek";
    in Hindi the whole line is in Devanagari, so the Hindi voice reads it as Hindi."""
    if output_language == "english":
        n = _WORDS[number] if 0 <= number < len(_WORDS) else str(number)
        line = f"Step {n}. {instruction}" + (f" It's ready when {cue[:1].lower() + cue[1:]}." if cue else "")
    elif output_language == "hindi":
        line = f"स्टेप {number}। {instruction}" + (f" तैयार तब, जब {cue}।" if cue else "")
    else:
        line = f"Step {number}. {instruction}" + (f" Ready tab, jab: {cue}" if cue else "")
    return spoken(line, output_language)
