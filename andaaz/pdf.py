"""The recipe card as a real PDF file (the Print button), in English, Hinglish or Hindi."""

from __future__ import annotations

import re
from pathlib import Path

from fpdf import FPDF

from .schema import Recipe

FONTS = Path(__file__).with_name("fonts")
HEAT = {"low": "low flame", "medium": "medium flame", "high": "high flame", "off": "flame off"}
# emoji and pictographs: the PDF fonts don't have them, and a card reads better without
_EMOJI = re.compile("[\U00010000-\U0010FFFF\u2300-\u23FF\u2600-\u27BF\uFE0F\u200d]")
RED, BROWN, MUTED, GREEN = (184, 67, 47), (59, 42, 34), (138, 109, 93), (47, 90, 47)


def _t(text: str | None) -> str:
    return re.sub(r"\s{2,}", " ", _EMOJI.sub("", text or "")).strip()


class _Card(FPDF):
    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("noto", size=8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, "Written down with Andaaz Se", align="C")


def recipe_pdf(r: Recipe) -> bytes:
    pdf = _Card(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_font("noto", "", FONTS / "NotoSans-Regular.ttf")
    pdf.add_font("noto", "B", FONTS / "NotoSans-Bold.ttf")
    pdf.add_font("deva", "", FONTS / "NotoSansDevanagari-Regular.ttf")
    pdf.add_font("deva", "B", FONTS / "NotoSansDevanagari-Regular.ttf")
    pdf.set_fallback_fonts(["deva"], exact_match=False)
    try:  # joins Hindi letters properly when uharfbuzz is installed
        pdf.set_text_shaping(True)
    except Exception:  # noqa: BLE001 - still readable without it
        pass
    pdf.add_page()
    w = pdf.epw

    pdf.set_font("noto", "B", 22)
    pdf.set_text_color(*RED)
    pdf.multi_cell(w, 10, _t(r.title), new_x="LMARGIN", new_y="NEXT")
    if r.winter_note:
        pdf.set_font("noto", size=11)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(w, 6, _t(r.winter_note), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_font("noto", size=10)
    meta = [f"Serves {r.servings}" if r.servings not in ("ask her", "-", "") else "",
            r.total_time if r.total_time not in ("ask her", "-", "") else ""]
    if any(meta):
        pdf.multi_cell(w, 6, _t("  ·  ".join(x for x in meta if x)), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    def heading(text: str) -> None:
        pdf.ln(2)
        pdf.set_font("noto", "B", 14)
        pdf.set_text_color(*BROWN)
        pdf.cell(w, 8, text, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*RED)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + 30, pdf.get_y())
        pdf.ln(2)

    heading("Ingredients")
    for i in r.ingredients:
        name = _t(i.name) + (f" ({_t(i.local_name)})" if i.local_name and i.local_name.lower() not in i.name.lower() else "")
        y = pdf.get_y()
        pdf.set_font("noto", size=11)
        pdf.set_text_color(*BROWN)
        pdf.multi_cell(w * .62, 6, name, new_x="LMARGIN", new_y="NEXT")
        end = pdf.get_y()
        pdf.set_xy(pdf.l_margin + w * .62, y)
        pdf.set_font("noto", "B", 11)
        pdf.set_text_color(*RED)
        pdf.multi_cell(w * .38, 6, _t(i.quantity) + (" (estimate)" if i.is_estimate else ""), align="R")
        pdf.set_y(max(end, pdf.get_y()))
        if i.is_estimate and (i.original_phrase or i.estimate_note):
            pdf.set_font("noto", size=8.5)
            pdf.set_text_color(*MUTED)
            note = (f'She said "{_t(i.original_phrase)}". ' if i.original_phrase else "") + _t(i.estimate_note)
            pdf.multi_cell(w, 4.5, note.strip(), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.2)

    heading("Steps")
    for s in r.steps:
        meta = ", ".join(x for x in [HEAT.get(s.heat, ""), _t(s.time_hint)] if x)
        pdf.set_font("noto", "B", 11)
        pdf.set_text_color(*RED)
        pdf.cell(9, 6, f"{s.number}.")
        pdf.set_font("noto", size=11)
        pdf.set_text_color(*BROWN)
        pdf.multi_cell(w - 9, 6, _t(s.instruction) + (f"  ({meta})" if meta else ""), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(pdf.l_margin + 9)
        if s.sensory_cue:
            pdf.set_font("noto", size=9.5)
            pdf.set_text_color(*GREEN)
            pdf.multi_cell(w - 9, 5, "Ready when: " + _t(s.sensory_cue), new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(pdf.l_margin + 9)
        if s.dadi_quote:
            pdf.set_font("noto", size=9.5)
            pdf.set_text_color(*MUTED)
            pdf.multi_cell(w - 9, 5, f'Her words: "{_t(s.dadi_quote)}"', new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    if r.dadi_tips:
        heading("Dadi's secrets")
        pdf.set_font("noto", size=10.5)
        pdf.set_text_color(*BROWN)
        for tip in r.dadi_tips:
            pdf.multi_cell(w, 5.5, "- " + _t(tip), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
    return bytes(pdf.output())
