"""Draft steps in Hinglish (Roman letters) and Hindi (Devanagari), read from her own words.

The English draft turns "Gajar dho ke chheel le" into "Wash and peel the carrots."  The same reading
(her actions and her foods) gives "Gajar dho lo aur chheel lo." in Hinglish and "गाजर धो लें और छील लें।"
in Hindi, so the three "Recipe in" choices really differ: English words, Hindi in Roman letters,
Hindi in Devanagari. Her exact words always stay under each step.
"""

from __future__ import annotations

# her word -> Devanagari. English kitchen words get the name Indian kitchens use.
FOODS_HI: dict[str, str] = {
    "gajar": "गाजर", "doodh": "दूध", "dudh": "दूध", "milk": "दूध", "ghee": "घी", "ghi": "घी",
    "cheeni": "चीनी", "chini": "चीनी", "shakkar": "शक्कर", "sugar": "चीनी", "gud": "गुड़", "gur": "गुड़",
    "elaichi": "इलायची", "ilaichi": "इलायची", "ilaychi": "इलायची", "elaychi": "इलायची", "kaju": "काजू",
    "badam": "बादाम", "kishmish": "किशमिश", "pista": "पिस्ता", "akhrot": "अखरोट", "makhane": "मखाने",
    "mawa": "मावा", "khoya": "खोया", "khoa": "खोया", "khowa": "खोया", "khova": "खोया", "paneer": "पनीर", "malai": "मलाई", "dahi": "दही",
    "curd": "दही", "yogurt": "दही", "makhan": "मक्खन", "butter": "मक्खन", "namak": "नमक", "salt": "नमक",
    "haldi": "हल्दी", "jeera": "जीरा", "mirch": "मिर्च", "lal mirch": "लाल मिर्च", "kali mirch": "काली मिर्च",
    "hari mirch": "हरी मिर्च", "dalchini": "दालचीनी", "laung": "लौंग", "kesar": "केसर", "jaiphal": "जायफल",
    "saunf": "सौंफ", "ajwain": "अजवाइन", "hing": "हींग", "adrak": "अदरक", "adarak": "अदरक", "lehsun": "लहसुन",
    "lahsun": "लहसुन", "pyaaz": "प्याज़", "pyaz": "प्याज़", "tamatar": "टमाटर", "aloo": "आलू", "matar": "मटर",
    "palak": "पालक", "sarson": "सरसों", "methi": "मेथी", "dhaniya": "धनिया", "dhaniya patti": "धनिया पत्ती",
    "til": "तिल", "gond": "गोंद", "atta": "आटा", "aata": "आटा", "maida": "मैदा", "meda": "मैदा", "maeda": "मैदा",
    "flour": "आटा", "all purpose flour": "मैदा", "besan": "बेसन", "sooji": "सूजी", "suji": "सूजी",
    "sooji ka": "सूजी", "makki": "मक्की का आटा", "makki ka aata": "मक्की का आटा", "chai patti": "चाय पत्ती",
    "paani": "पानी", "pani": "पानी", "water": "पानी", "tel": "तेल", "oil": "तेल", "cooking oil": "तेल",
    "sarson ka tel": "सरसों का तेल", "baking powder": "बेकिंग पाउडर", "baking soda": "बेकिंग सोडा",
    "meetha soda": "मीठा सोडा", "powdered sugar": "पिसी चीनी", "powder sugar": "पिसी चीनी",
    "icing sugar": "पिसी चीनी", "brown sugar": "ब्राउन शुगर", "milk powder": "मिल्क पाउडर",
    "condensed milk": "कंडेंस्ड मिल्क", "vanilla essence": "वनीला एसेंस", "vanilla": "वनीला एसेंस",
    "vanilla extract": "वनीला एक्सट्रैक्ट", "cocoa powder": "कोको पाउडर", "cream": "क्रीम", "egg": "अंडा",
    "eggs": "अंडे", "honey": "शहद", "shahad": "शहद", "corn flour": "कॉर्नफ्लोर", "cornflour": "कॉर्नफ्लोर",
    "chocolate": "चॉकलेट", "rice": "चावल", "chawal": "चावल", "gulab jal": "गुलाब जल", "rooh afza": "रूह अफ़ज़ा",
    "custard": "कस्टर्ड पाउडर", "moongphali": "मूँगफली", "nariyal": "नारियल", "bathua": "बथुआ",
    "tulsi": "तुलसी", "pudina": "पुदीना", "kadi patta": "कढ़ी पत्ता", "makki ki roti": "मक्की की रोटी",
    "imli": "इमली", "rai": "राई", "moong dal": "मूँग दाल", "masoor dal": "मसूर दाल", "toor dal": "तूर दाल",
    "arhar dal": "अरहर दाल", "chana dal": "चना दाल", "urad dal": "उड़द दाल", "chana": "चना", "rajma": "राजमा",
    "gobhi": "गोभी", "baingan": "बैंगन", "nimbu": "नींबू", "garam masala": "गरम मसाला",
}

# English action (from kitchen._VERBS_EN) -> Hinglish and Hindi, the way a family writes it on WhatsApp
VERBS: dict[str, tuple[str, str]] = {
    "sift": ("chhaan lo", "छान लें"), "whisk": ("phent lo", "फेंट लें"), "fold in": ("halke haath se milao", "हल्के हाथ से मिलाएँ"),
    "mix": ("milao", "मिलाएँ"), "make a batter with": ("ghol banao", "घोल बनाएँ"), "preheat": ("pehle se garam karo", "पहले से गरम करें"),
    "bake": ("bake karo", "बेक करें"), "boil": ("ubaalo", "उबालें"), "roast": ("bhuno", "भूनें"), "fry": ("talo", "तलें"),
    "toast": ("seko", "सेकें"), "roll out": ("belo", "बेलें"), "heat": ("garam karo", "गरम करें"), "cook": ("pakao", "पकाएँ"),
    "stir": ("chalate raho", "चलाते रहें"), "chop": ("kaato", "काटें"), "wash": ("dho lo", "धो लें"),
    "peel": ("chheel lo", "छील लें"), "grind": ("pees lo", "पीस लें"), "grate": ("kaddukas karo", "कद्दूकस करें"),
    "soak": ("bhigo do", "भिगो दें"), "shape into balls": ("gole bana lo", "गोले बना लें"), "take": ("lo", "लें"), "cover": ("dhak do", "ढक दें"), "take out": ("nikaal lo", "निकाल लें"),
    "tap": ("thapthapao", "थपथपाएँ"), "check": ("check karo", "जाँच लें"), "serve": ("paroso", "परोसें"),
    "add": ("daalo", "डालें"), "top with": ("upar se daalo", "ऊपर से डालें"),
}

HEAT = {"low": ("dheemi aanch par", "धीमी आँच पर"), "medium": ("medium aanch par", "मध्यम आँच पर"),
        "high": ("tez aanch par", "तेज़ आँच पर")}


def toothpick(sentence: str, language: str, t: str | None) -> str | None:
    """'Agar toothpick bina chipke nikle...' / '...gila ho to 5 minute aur': the cake test, in her language."""
    low = sentence.lower()
    if "toothpick" not in low:
        return None
    hindi = language == "hindi"
    import re
    clean = re.search(r"bina chipke|saaf|clean|nikle|nikal", low)
    wet = re.search(r"\bg(?:ee|i|e)la\b|\bwet\b|chipk(?:a|e)\s+(?:ho|hua)", low.replace("bina chipke", ""))
    check = re.search(r"check|jaa?nch|dekh", low)
    parts = []
    if check and not (clean or wet):
        return "टूथपिक डालकर जाँच लें।" if hindi else "Toothpick daal ke check karo."
    if clean:
        parts.append("टूथपिक साफ़ निकले तो केक तैयार है" if hindi else "Toothpick saaf nikle to cake ready hai")
    if wet:
        more = _time(t, hindi).replace(" तक ", "").replace(" tak ", "").strip() if t else ""
        parts.append((f"गीला हो तो {more or 'थोड़ा'} और बेक करें" if hindi else f"gila ho to {more or 'thoda'} aur bake karo"))
    if not parts:
        return None
    line = "; ".join(parts)
    return line[:1].upper() + line[1:] + ("।" if hindi else ".")


def _time(t: str | None, hindi: bool) -> str:
    if not t:
        return ""
    t = t.replace("min", "मिनट" if hindi else "minute").replace("hours", "घंटे" if hindi else "ghante") \
        .replace("hour", "घंटा" if hindi else "ghanta")
    return f"{t} तक " if hindi else f"{t} tak "


def local_step(verbs: list[str], keys: list[str], language: str, heat: str = "none", time: str | None = None,
               again: bool = False, hot: bool = False, keep: bool = False, where: str = "", what: str = "",
               extra: tuple[str, ...] = (), qty: dict[str, str] | None = None) -> str | None:
    """One draft step in Hinglish or Hindi, from the actions and foods read from her sentence."""
    if not verbs:
        return None
    hindi = language == "hindi"
    i = 1 if hindi else 0
    qty = qty or {}
    # "1 kg gajar dho lo": the amount right in the step, for someone cooking it the first time
    foods = [(qty[k] + " " if k in qty else "") + (FOODS_HI.get(k, k) if hindi else k) for k in dict.fromkeys(keys)]
    if what:
        pass  # "dry ingredients ko batter mein": read from her sentence by the caller
    elif hindi:
        what = (", ".join(foods[:-1]) + " और " + foods[-1]) if len(foods) > 1 else (foods[0] if foods else "")
    else:
        what = (", ".join(foods[:-1]) + " aur " + foods[-1]) if len(foods) > 1 else (foods[0] if foods else "")
    acts = list(dict.fromkeys(VERBS[v][i] for v in verbs[:2] if v in VERBS))
    if len(acts) == 2 and acts[1] in acts[0]:  # "halke haath se milao aur milao"
        acts = acts[:1]
    if not acts:
        return None
    if keep and verbs[0] == "stir":
        acts[0] = "लगातार चलाते रहें" if hindi else "lagataar chalate raho"
    if hot and verbs[-1] == "serve":
        acts[-1] = ("गरमागरम " if hindi else "garam garam ") + acts[-1]
    mods = list(extra)  # how and how long go with the last action: "gajar daalo aur medium aanch par 10 minute bhuno"
    if heat in HEAT:
        mods.append(HEAT[heat][i])
    if time:
        mods.append(_time(time, hindi).strip())
    if again:
        mods.append("फिर से" if hindi else "phir se")
    parts = ([where] if where else []) + ([what] if what else [])
    if len(acts) > 1:
        parts += [acts[0], "और" if hindi else "aur"]
    parts += mods + [acts[-1]]
    line = " ".join(p for p in parts if p)
    line = line[:1].upper() + line[1:]
    return line + ("।" if hindi else ".")
