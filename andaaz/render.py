"""Turn a Recipe into shareable text (Markdown file and a WhatsApp-friendly message)."""

from __future__ import annotations

from .schema import Recipe

HEAT = {"low": "🔥 low", "medium": "🔥🔥 medium", "high": "🔥🔥🔥 high", "off": "flame off", "none": ""}


def to_markdown(r: Recipe) -> str:
    lines = [f"# {r.title}", ""]
    if r.cook_name:
        lines.append(f"_From {r.cook_name}'s voice note, written down with Andaaz Se._")
    lines += [f"> {r.winter_note}", "",
              f"**Serves:** {r.servings} · **Time:** {r.total_time}", "", "## Ingredients", ""]
    for i in r.ingredients:
        name = f"{i.name} ({i.local_name})" if i.local_name and i.local_name.lower() not in i.name.lower() else i.name
        line = f"- **{i.quantity}** {name}"
        if i.is_estimate:
            said = f'she said "{i.original_phrase}"; ' if i.original_phrase else ""
            line += f" _(estimate: {said}{i.estimate_note or 'adjust to taste'})_"
        lines.append(line)
    lines += ["", "## Steps", ""]
    for s in r.steps:
        meta = " · ".join(x for x in [HEAT.get(s.heat, ""), s.time_hint or ""] if x)
        lines.append(f"{s.number}. {s.instruction}" + (f"  \n   _{meta}_" if meta else ""))
        if s.sensory_cue:
            lines.append(f"   - 👀 **Ready when:** {s.sensory_cue}")
        if s.dadi_quote:
            lines.append(f'   - 🗣️ "{s.dadi_quote}"')
    if r.dadi_tips:
        lines += ["", "## Dadi's tips", ""] + [f"- {t}" for t in r.dadi_tips]
    if r.questions_for_cook:
        lines += ["", "## Still to ask", ""] + [f"- {q.question}" for q in r.questions_for_cook]
    return "\n".join(lines) + "\n"


def to_whatsapp(r: Recipe) -> str:
    out = [f"*{r.title}* 🥕", f"_{r.winter_note}_", "", f"Serves {r.servings} · {r.total_time}", "", "*Ingredients*"]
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


def card_html(r: Recipe) -> str:
    est = sum(i.is_estimate for i in r.ingredients)
    ings = "".join(
        f'<div class="ing"><div>{_e(i.name)}{_local(i)}'
        + (f'<br><span class="said">she said "{_e(i.original_phrase)}"'
           + (f" · {_e(i.estimate_note)}" if i.estimate_note else "") + "</span>"
           if i.is_estimate and i.original_phrase else
           (f'<br><span class="said">{_e(i.estimate_note)}</span>' if i.is_estimate and i.estimate_note else ""))
        + f'</div><div class="q">{_e(i.quantity)}'
        + ('<span class="badge">estimate</span>' if i.is_estimate else "") + "</div></div>"
        for i in r.ingredients)
    steps = "".join(
        f'<div class="step"><span class="n">{s.number}</span>{_e(s.instruction)}'
        + (f' <span class="meta">· {_e(HEAT[s.heat])}</span>' if HEAT.get(s.heat) else "")
        + (f' <span class="meta">· ⏱ {_e(s.time_hint)}</span>' if s.time_hint else "")
        + (f'<div class="cue">👀 <b>Ready when:</b> {_e(s.sensory_cue)}</div>' if s.sensory_cue else "")
        + (f'<div class="quote">🗣️ "{_e(s.dadi_quote)}"</div>' if s.dadi_quote else "")
        + ('<div class="unclear">⚠️ This part wasn\'t clear in the recording. See the questions below.</div>' if s.unclear else "")
        + "</div>" for s in r.steps)
    tips = ("".join(f"<p>💛 {_e(t)}</p>" for t in r.dadi_tips))
    return (
        f'<div class="card"><h2 style="margin-top:0">{_e(r.title)}</h2>'
        f'<p class="winter">{_e(r.winter_note)}</p>'
        f'<p class="meta">🍽 Serves {_e(r.servings)} &nbsp;·&nbsp; ⏱ {_e(r.total_time)} &nbsp;·&nbsp; '
        f'🗣 {_e(r.language_detected)} &nbsp;·&nbsp; {est} amounts estimated</p></div>'
        f'<div class="card"><h3 style="margin-top:0">Ingredients</h3>{ings}</div>'
        f'<div class="card"><h3 style="margin-top:0">Steps</h3>{steps}</div>'
        + (f'<div class="card"><h3 style="margin-top:0">Dadi\'s secrets</h3>{tips}</div>' if tips else "")
    )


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
    """Her words with every vague amount, time and 'ready when' cue highlighted and explained."""
    from .kitchen import decode
    spans = decode(transcript)
    parts, pos = [], 0
    icon = {"amount": "📏", "heat": "🔥", "time": "⏱", "cue": "👀"}
    for s in spans:
        parts.append(_e(transcript[pos:s.start]))
        parts.append(f'<mark class="d{s.kind}">{_e(transcript[s.start:s.end])}'
                     f'<span class="dec">{icon[s.kind]} {_e(s.label)}</span></mark>')
        pos = s.end
    parts.append(_e(transcript[pos:]))
    n = {k: sum(s.kind == k for s in spans) for k in icon}
    return (
        '<div class="card decoder"><p class="meta" style="margin-top:0">'
        f'<mark class="damount">📏 {n["amount"]} amount{"s" * (n["amount"] != 1)}</mark> &nbsp; '
        f'<mark class="dtime">⏱ {n["time"]} time{"s" * (n["time"] != 1)}</mark>'
        f' &nbsp; <mark class="dheat">🔥 {n["heat"]} flame setting{"s" * (n["heat"] != 1)}</mark>'
        f' &nbsp; <mark class="dcue">👀 {n["cue"]} ready-when cue{"s" * (n["cue"] != 1)}</mark></p>'
        f'<p class="said-text">{"".join(parts)}</p></div>'
    )
