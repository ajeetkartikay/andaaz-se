"""Turn a Recipe into shareable text (Markdown file and a WhatsApp-friendly message)."""

from __future__ import annotations

import re

from .schema import Recipe

HEAT = {"low": "🔥 low", "medium": "🔥🔥 medium", "high": "🔥🔥🔥 high", "off": "flame off", "none": ""}


def to_markdown(r: Recipe) -> str:
    lines = [f"# {r.title}", ""]
    if r.cook_name:
        lines.append(f"_From {r.cook_name}'s voice note, written down with Andaaz Se._")
    lines += [f"> {r.winter_note}", "",
              " · ".join(x for x in (f"**Serves:** {r.servings}" if _serves(r) else "",
                                     f"**Time:** {r.total_time}" if _time_known(r) else "") if x), "",
              "## Ingredients", ""]
    for i in r.ingredients:
        name = f"{i.name} ({i.local_name})" if i.local_name and i.local_name.lower() not in i.name.lower() else i.name
        line = f"- **{i.quantity}** {name}"
        if i.is_estimate:
            said = f'said "{i.original_phrase}"; ' if i.original_phrase else ""
            line += f" _(estimate: {said}{i.estimate_note or 'adjust to taste'})_"
        lines.append(line)
    lines += ["", "## Steps", ""]
    for s in r.steps:
        meta = " · ".join(x for x in [HEAT.get(s.heat, ""), s.time_hint or ""] if x)
        lines.append(f"{s.number}. {s.instruction}" + (f"  \n   _{meta}_" if meta else ""))
        if s.sensory_cue:
            lines.append(f"   - 👀 **Ready when:** {s.sensory_cue}")
    if r.dadi_tips:
        lines += ["", "## Cook's tips", ""] + [f"- {t}" for t in r.dadi_tips]
    if r.questions_for_cook:
        lines += ["", "## Still to ask", ""] + [f"- {q.question}" for q in r.questions_for_cook]
    return "\n".join(lines) + "\n"


def to_whatsapp(r: Recipe) -> str:
    out = [f"*{r.title}* 🥕", f"_{r.winter_note}_", "", " · ".join(x for x in (f"Serves {r.servings}" if _serves(r) else "",
                                                                  r.total_time if _time_known(r) else "") if x), "", "*Ingredients*"]
    for i in r.ingredients:
        out.append(f"• {i.quantity} {i.name}" + (" (approx)" if i.is_estimate else ""))
    out += ["", "*Steps*"]
    for s in r.steps:
        out.append(f"{s.number}. {s.instruction}" + (f" ({s.sensory_cue})" if s.sensory_cue else ""))
    out += ["", "Made with Andaaz Se"]
    return "\n".join(out)


# ---------------- HTML recipe card (shown in the app and downloadable) ----------------
from html import escape as _e  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

CSS = (_Path(__file__).with_name("card.css")).read_text(encoding="utf-8")


def _local(i) -> str:
    return (f' <span class="said">({_e(i.local_name)})</span>'
            if i.local_name and i.local_name.lower() not in i.name.lower() else "")


# What each "Recipe in" choice gives, shown under the picker: Hinglish and Hindi are the same language,
# in English (Roman) letters vs Hindi (Devanagari) letters
LANG_HINT = {"english": 'English words. Example: "Add the milk."',
             "hinglish": 'Hindi words in English letters. Example: "Doodh daalo."',
             "hindi": 'Hindi words in Hindi letters. Example: "दूध डालें।"'}


def _qty_html(quantity: str) -> str:
    """'1-2 tbsp (~15-25 g) + 3 to 4 1/2 tbsp (~40-60 g)': one amount per line, grams small, so a phone
    shows it in two neat lines instead of one cramped wrap."""
    later = quantity.endswith(" later")
    parts = [p.strip() for p in quantity.removesuffix(" later").split(" + ")]
    out = []
    for n, p in enumerate(parts):
        m = re.match(r"^(.*?)\s*(\(~[^)]*\))$", p)
        if m:  # "4 1/2 tbsp" -> "4½ tbsp": shorter on a phone
            m = re.match(r"^(.*?)\s*(\(~[^)]*\))$", re.sub(r"(\d) (1/2|1/4|3/4)\b", lambda f: f.group(1) + _GLYPH[f.group(2)], p))
        body = f'{_e(m.group(1))} <span class="metric">{_e(m.group(2))}</span>' if m else _e(p)
        out.append(("+ " if n else "") + body + (" later" if later and n and n == len(parts) - 1 else ""))
    return "<br>".join(out)


_GLYPH = {"1/2": "½", "1/4": "¼", "3/4": "¾"}


def _needs_words(instruction: str) -> bool:
    """A step that says 'as said below' only makes sense with the cook's words under it."""
    return "said below" in instruction or "नीचे बताया" in instruction


def _serves(r: Recipe) -> str:
    return "" if r.servings.strip().lower() in ("ask her", "-", "", "unknown") else f"🍽 Serves {_e(r.servings)} &nbsp;·&nbsp; "


def _time_known(r: Recipe) -> bool:
    """No '⏱ ask her' on the card: if the cook didn't say how long, we just don't show a time."""
    return r.total_time.strip().lower() not in ("ask her", "ask the cook", "-", "", "unknown")


def header_html(r: Recipe) -> str:
    """Title, note and the one-line facts."""
    est = sum(i.is_estimate for i in r.ingredients)
    return (f'<div class="card"><h2 style="margin-top:0">{_e(r.title)}</h2>'
            f'<p class="winter">{_e(r.winter_note)}</p>'
            f'<p class="meta">{_serves(r)}' + (f'⏱ {_e(r.total_time)} &nbsp;·&nbsp; ' if _time_known(r) else '') +
            f'🗣 spoken in {_e(r.language_detected)} &nbsp;·&nbsp; {est} amounts estimated</p></div>')


def ingredients_html(r: Recipe) -> str:
    ings = "".join(
        f'<div class="ing"><div>{_e(i.name)}{_local(i)}'
        + (f'<br><span class="said">said "{_e(i.original_phrase)}"'
           + (f" · {_e(i.estimate_note)}" if i.estimate_note else "") + "</span>"
           if i.is_estimate and i.original_phrase else
           (f'<br><span class="said">{_e(i.estimate_note)}</span>' if i.is_estimate and i.estimate_note else ""))
        + f'</div><div class="q">{_qty_html(i.quantity)}'
        + ('<span class="badge">estimate</span>' if i.is_estimate else "") + "</div></div>"
        for i in r.ingredients)
    return f'<div class="card"><h3 style="margin-top:0">Ingredients</h3>{ings}</div>'


def steps_html(r: Recipe, quotes: bool = False) -> str:
    """All the steps together. The cook's own words under each step only when asked for (quotes=True):
    the steps alone read cleaner, and the Decoder tab has everything they said."""
    steps = "".join(
        f'<div class="step"><span class="n">{s.number}</span>{_e(s.instruction)}'
        + (f' <span class="meta">· {_e(HEAT[s.heat])}</span>' if HEAT.get(s.heat) else "")
        + (f' <span class="meta">· ⏱ {_e(s.time_hint)}</span>' if s.time_hint else "")
        + (f'<div class="cue">👀 <b>Ready when:</b> {_e(s.sensory_cue)}</div>' if s.sensory_cue else "")
        + (f'<div class="quote">🗣️ "{_e(s.dadi_quote)}"</div>' if s.dadi_quote and (quotes or _needs_words(s.instruction)) else "")
        + ('<div class="unclear">⚠️ This part wasn\'t clear in the recording. See the questions below.</div>' if s.unclear else "")
        + "</div>" for s in r.steps)
    # a food in the list that no step uses: say so right under the steps, not only in the Ask tab
    unused = [q.question for q in r.questions_for_cook if q.why.startswith("It's in the list, but no step")]
    if unused:
        steps += ('<div class="unclear">⚠️ ' + "<br>⚠️ ".join(_e(q) for q in unused)
                  + " It wasn't said. Ask the cook before you start.</div>")
    tips = "".join(f"<p>💛 {_e(t)}</p>" for t in r.dadi_tips)
    return (f'<div class="card"><h3 style="margin-top:0">Steps</h3>{steps}</div>'
            + (f'<div class="card"><h3 style="margin-top:0">Cook\'s secrets</h3>{tips}</div>' if tips else ""))


def card_html(r: Recipe, quotes: bool = False) -> str:
    """The whole recipe card (shared page, printable page): header, ingredients, steps."""
    return header_html(r) + ingredients_html(r) + steps_html(r, quotes)


def _made_with() -> str:
    from .config import settings
    return ("Whisper + Strands Agents (AWS open source), running on a laptop" if settings.local
            else "Amazon Transcribe + Strands Agents on Amazon Bedrock")


def card_document(r: Recipe) -> str:
    """A standalone, printable HTML page of the recipe card."""
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{_e(r.title)}</title><style>body{{font-family:system-ui,sans-serif;max-width:720px;"
        "margin:2rem auto;padding:0 1rem;background:#fff8ef;color:#3b2a22}" + CSS + "</style></head><body>"
        + card_html(r)
        + f"<p class='meta' style='text-align:center'>Written down with Andaaz Se · {_e(_made_with())}</p>"
        "</body></html>"
    )


def decoder_html(transcript: str) -> str:
    """Her words with every vague amount, time and 'ready when' cue marked, and a quiet list of what each means."""
    from .kitchen import decode
    spans = decode(transcript)
    kind_name = {"amount": "Amount", "heat": "Flame", "time": "Time", "cue": "Ready when"}
    parts, rows, pos = [], [], 0
    for n, s in enumerate(spans, 1):
        parts.append(_e(transcript[pos:s.start]))
        parts.append(f'<mark class="d{s.kind}">{_e(transcript[s.start:s.end])}<sup>{n}</sup></mark>')
        rows.append(f'<div class="drow"><span class="dn">{n}</span>'
                    f'<span class="dsaid">"{_e(transcript[s.start:s.end])}"</span>'
                    f'<span class="dmeans">{_e(s.label)}</span>'
                    f'<span class="dkind k{s.kind}">{kind_name[s.kind]}</span></div>')
        pos = s.end
    parts.append(_e(transcript[pos:]))
    c = {k: sum(s.kind == k for s in spans) for k in kind_name}
    summary = (f'{c["amount"]} amount{"s" * (c["amount"] != 1)} · {c["time"]} time{"s" * (c["time"] != 1)} · '
               f'{c["heat"]} flame setting{"s" * (c["heat"] != 1)} · {c["cue"]} ready-when cue{"s" * (c["cue"] != 1)}')
    return (
        f'<div class="card decoder"><p class="dsum">{_e(summary)}</p>'
        f'<p class="said-text">{"".join(parts)}</p>'
        + (f'<div class="dlist">{"".join(rows)}</div>' if rows else "") + "</div>"
    )
