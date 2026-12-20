"""Andaaz Se — turn dadi's voice note into a recipe anyone can follow.

Run:  streamlit run app.py
Try the UI without AWS:  ANDAAZ_MOCK=1 streamlit run app.py
"""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from andaaz import render
from andaaz.config import settings
from andaaz.schema import Recipe

st.set_page_config(page_title="Andaaz Se · Dadi ka andaaz, ab recipe mein", page_icon="🥕", layout="centered",
                   initial_sidebar_state="collapsed")
APP_CSS = Path(render.__file__).with_name("app.css").read_text(encoding="utf-8")  # phone-app look
st.markdown(f"<style>{render.CSS}{APP_CSS}</style>", unsafe_allow_html=True)

if settings.mock:
    from andaaz.mock import mock_recipe, mock_transcribe as transcribe_fn

    def make_recipe_fn(transcript, output_language="english"):
        return mock_recipe()

    def refine_fn(transcript, recipe, answers, output_language="english"):
        return mock_recipe(answers=answers)

    speak_fn = None
elif settings.local:
    from andaaz.agent import make_recipe as make_recipe_fn, refine_recipe as refine_fn
    from andaaz.local_stt import transcribe_local as transcribe_fn

    speak_fn = "browser"
else:
    from andaaz.agent import make_recipe as make_recipe_fn, refine_recipe as refine_fn
    from andaaz.speak import speak as speak_fn
    from andaaz.transcribe import transcribe_audio as transcribe_fn

from andaaz.speak import step_script  # noqa: E402  (pure helper, no AWS)

ss = st.session_state
for k, v in {"transcript": "", "recipe": None, "model": "", "lang": "", "out_lang": "english",
             "cook_step": 0, "have": set(), "saved_id": None, "opened_id": None, "view": 1}.items():
    ss.setdefault(k, v)


def reset() -> None:
    ss.transcript, ss.recipe, ss.model, ss.lang, ss.cook_step, ss.have = "", None, "", "", 0, set()
    ss.saved_id = None
    ss.view = 1


def go(view: int) -> None:
    ss.view = view


from andaaz import cookbook  # noqa: E402


def _base_url() -> str:
    url = getattr(st.context, "url", "") or ""
    return url.split("?")[0].rstrip("/")

# A shared link (?r=abc123) opens that recipe from the family cookbook
_rid = st.query_params.get("r")
if _rid and _rid != ss.opened_id:
    ss.opened_id = _rid
    try:
        entry = cookbook.get(_rid)
    except Exception as e:  # noqa: BLE001
        entry = None
        st.error(f"Couldn't open the cookbook: {e}")
    if entry and entry.recipe:
        reset()
        ss.recipe, ss.transcript, ss.model, ss.lang, ss.saved_id = (entry.recipe, entry.transcript, entry.model,
                                                                    "from the family cookbook", entry.id)
        ss.view = 3
    elif entry is None:
        st.warning("That recipe link doesn't exist (or was deleted).")


# Never show a screen whose data doesn't exist yet.
if ss.view == 3 and not ss.recipe:
    ss.view = 2
if ss.view == 2 and not ss.transcript:
    ss.view = 1
view = ss.view

# ---------------- app bar ----------------
mode_chip = "Demo" if settings.mock else "On this laptop" if settings.local else "Live on AWS"
st.markdown(
    '<div class="appbar"><div class="logo">🥕</div>'
    '<div><div class="t">Andaaz Se</div><div class="s">Dadi ka andaaz, ab recipe mein</div></div>'
    f'<div class="chip">● {mode_chip}</div></div>'
    '<div class="dots">' + "".join(
        f'<i class="{"on" if view == i else "done" if view > i else ""}"></i>' for i in (1, 2, 3)) + "</div>",
    unsafe_allow_html=True)

if not settings.mock and not settings.local and not settings.bucket:
    st.error("Set ANDAAZ_BUCKET in your .env file first (see docs/AWS_SETUP.md).")
    st.stop()

# ================= Screen 1: voice note =================
if view == 1:
    st.markdown(
        '<div class="welcome"><div class="big-emoji">👵🏽</div>'
        "<h2>Dadi doesn't measure.<br>She just knows.</h2>"
        "<p>Record her cooking. Get a recipe anyone can follow.</p></div>"
        '<div class="dishes"><span>🥕 Gajar ka halwa</span><span>🟤 Pinni</span><span>⚪ Til ke laddoo</span>'
        "<span>🥬 Sarson ka saag</span><span>🟡 Gond ke laddoo</span><span>☕ Masala chai</span></div>",
        unsafe_allow_html=True)

    tab_rec, tab_up, tab_text = st.tabs(["🎙️ Record", "📁 Upload", "⌨️ Type"])
    audio, name = None, None
    with tab_rec:
        rec = st.audio_input("Keep the phone near the stove and let her talk while she cooks")
        if rec:
            audio, name = rec.getvalue(), "recording.wav"
    with tab_up:
        up = st.file_uploader("WhatsApp voice notes work too (.opus, .ogg, .m4a, .mp3, .wav)",
                              type=["mp3", "m4a", "mp4", "wav", "flac", "ogg", "opus", "amr", "webm"])
        if up:
            audio, name = up.getvalue(), up.name
    with tab_text:
        typed = st.text_area("No audio? Type or paste what she said", height=140,
                             placeholder="Pehle gajar dho ke kaddukas kar le...")
        c1, c2 = st.columns(2)
        if c1.button("Use this text", type="primary", disabled=not typed.strip(), use_container_width=True):
            reset()
            from andaaz.translit import has_devanagari, to_roman
            text = typed.strip()
            ss.transcript, ss.lang = (to_roman(text), "typed") if has_devanagari(text) else (text, "typed")
            ss.view = 2
            st.rerun()
        if c2.button("Try dadi's sample", use_container_width=True):
            from andaaz.mock import SAMPLE_TRANSCRIPT
            reset()
            ss.transcript, ss.lang, ss.view = SAMPLE_TRANSCRIPT, "typed", 2
            st.rerun()

    lang = st.radio("She speaks in", ["auto", "hindi", "english"], horizontal=True,
                    format_func={"auto": "Hindi + English", "hindi": "Mostly Hindi", "english": "Mostly English"}.get)
    if st.button("🎧 Listen to her voice note", type="primary", disabled=audio is None and not settings.mock,
                 use_container_width=True):
        with st.status("Listening...", expanded=True) as status:
            try:
                res = transcribe_fn(audio or b"", name or "sample.wav", lang, on_status=status.write)
                reset()
                ss.transcript, ss.lang, ss.view = res["text"], res["language"], 2
                status.update(label="Got it!", state="complete")
                st.rerun()
            except Exception as e:  # show beginners a readable error
                status.update(label="Couldn't transcribe", state="error")
                st.error(str(e))

    try:
        _book = cookbook.recent(20)
    except Exception:  # noqa: BLE001 - the cookbook is optional; the app works without it
        _book = []
    if _book:
        with st.expander(f"📚 Family cookbook ({len(_book)})", expanded=False):
            st.caption("Every recipe the family has saved. Open one to cook it, ask dadi, or share it again.")
            for e in _book:
                if st.button(f"🍲 {e.title}", key=f"book_{e.id}", use_container_width=True):
                    st.query_params["r"] = e.id
                    st.rerun()

# ================= Screen 2: read back and fix =================
elif view == 2:
    st.button("‹ Back", type="tertiary", on_click=go, args=(1,))
    heard_by = ("You typed this" if ss.lang == "typed" else
                "Saved in the family cookbook" if ss.lang == "from the family cookbook" else
                f"Whisper heard ({ss.lang})" if settings.local else f"Amazon Transcribe heard ({ss.lang})")
    st.markdown('<div class="screen-h">Here\'s what we heard</div>'
                f'<div class="screen-p">{html.escape(heard_by)}. Hinglish is hard for machines: '
                "tap the text and fix any word it got wrong.</div>", unsafe_allow_html=True)
    edited = st.text_area("Transcript", ss.transcript, height=260, label_visibility="collapsed")
    out_lang = st.radio("Write the recipe in", ["english", "hinglish", "hindi"], horizontal=True,
                        index=["english", "hinglish", "hindi"].index(ss.out_lang),
                        format_func={"english": "English", "hinglish": "Hinglish", "hindi": "हिंदी"}.get)
    if settings.local and len(ss.transcript.split()) > 600:
        from andaaz.kitchen import focus
        _kept, _ = focus(ss.transcript)
        st.caption(f"ℹ️ Long voice note ({len(ss.transcript.split())} words). The laptop model reads the "
                   f"{len(_kept.split())} words about cooking; the decoder and the checks still use all of it. "
                   "For the best recipe, record one stage per voice note.")
    if out_lang == "hindi" and settings.local and any(x in settings.ollama_model for x in (":0.6b", ":1.7b", ":4b")):
        st.caption("ℹ️ Writing in Devanagari needs a bigger model. With a small laptop model, "
                   "English or Hinglish reads better (AWS mode handles Hindi well).")
    if st.button("✨ Turn it into a recipe", type="primary", use_container_width=True):
        ss.transcript, ss.out_lang = edited, out_lang
        with st.spinner("Writing it down, and turning every 'thoda sa' into something you can measure..."
                        + (" (a local model can take a few minutes)" if settings.local else "")):
            try:
                ss.recipe, ss.model = make_recipe_fn(edited, output_language=out_lang)
                ss.cook_step, ss.have, ss.view = 0, set(), 3
                st.rerun()
            except Exception as e:
                st.error(str(e))
    if ss.recipe:
        st.button("See the last recipe ›", type="tertiary", on_click=go, args=(3,))

# ================= Screen 3: recipe =================
else:
    r: Recipe = ss.recipe
    st.button("‹ Edit what we heard", type="tertiary", on_click=go, args=(2,))
    n_q = len(r.questions_for_cook)
    if ss.model.startswith("kitchen table"):
        st.info("🧂 **Kitchen-table draft.** The AI model isn't available right now (this new AWS account is still in verification, with a small daily AI limit), so this draft is "
                "built only from her own sentences and the kitchen table: every amount is real, nothing is made up. "
                "Try **Turn it into a recipe** again later for clearer steps.")
    t_card, t_cook, t_ask, t_dec = st.tabs(["📖 Recipe", "👩‍🍳 Cook",
                                            f"🙋 Ask · {n_q}" if n_q else "🙋 Ask ✓", "🔍 Decoder"])

    with t_dec:
        st.caption("Her own words, with every 'thoda sa', every time and every 'jab tak…' turned into something "
                   "a first-timer can measure. The numbers come from a fixed kitchen table, not from the AI.")
        st.markdown(render.decoder_html(ss.transcript), unsafe_allow_html=True)

    with t_card:
        st.markdown(render.card_html(r), unsafe_allow_html=True)
        slug = "".join(ch if ch.isalnum() else "-" for ch in r.title.lower()).strip("-") or "recipe"
        save_label = "📚 Save changes to the family cookbook" if ss.saved_id else "📚 Save to the family cookbook"
        if st.button(save_label, use_container_width=True, type="primary" if not ss.saved_id else "secondary"):
            try:
                ss.saved_id = cookbook.save(r, ss.transcript, ss.model, recipe_id=ss.saved_id)
                st.query_params["r"] = ss.opened_id = ss.saved_id
                st.toast("Saved to the family cookbook 📚")
            except Exception as e:  # noqa: BLE001
                st.error(f"Couldn't save: {e}")
        if ss.saved_id:
            st.caption("🔗 Family link: anyone with this link can open this recipe, cook it and ask dadi.")
            st.code(cookbook.share_url(ss.saved_id, _base_url()), language=None)
        with st.popover("📤 Share on WhatsApp", use_container_width=True):
            st.caption("Copy and paste into the family group")
            st.code(render.to_whatsapp(r) + (f"\n\n{cookbook.share_url(ss.saved_id, _base_url())}"
                                             if ss.saved_id else ""), language=None)
        c1, c2 = st.columns(2)
        c1.download_button("🖨️ Print card", render.card_document(r), file_name=f"{slug}.html",
                           mime="text/html", use_container_width=True, help="Open it and print, or save as PDF")
        c2.download_button("⬇️ Save notes", render.to_markdown(r), file_name=f"{slug}.md", use_container_width=True)

    with t_cook:
        if not r.steps:
            st.info("No steps yet.")
        else:
            idx = min(ss.cook_step, len(r.steps) - 1)
            s = r.steps[idx]
            pct = int(100 * (idx + 1) / len(r.steps))
            meta = " · ".join(x for x in [render.HEAT.get(s.heat, ""), f"⏱ {s.time_hint}" if s.time_hint else ""] if x)
            st.markdown(
                f'<div class="progress"><div style="width:{pct}%"></div></div>'
                f'<div class="cook"><div class="of">Step {s.number} of {len(r.steps)}'
                + (f" &nbsp;·&nbsp; {html.escape(meta)}" if meta else "") + "</div>"
                f'<div class="big">{html.escape(s.instruction)}</div>'
                + (f'<div class="cue" style="margin-left:0">👀 <b>Ready when:</b> {html.escape(s.sensory_cue)}</div>'
                   if s.sensory_cue else "")
                + (f'<div class="quote" style="margin-left:0">🗣️ "{html.escape(s.dadi_quote)}"</div>'
                   if s.dadi_quote else "")
                + "</div>", unsafe_allow_html=True)
            if speak_fn == "browser":
                import streamlit.components.v1 as components
                from andaaz.browser_voice import speak_button_html
                components.html(speak_button_html(step_script(s.number, s.instruction, s.sensory_cue)), height=48)
            elif st.button("🔊 Read it aloud", use_container_width=True):
                if speak_fn is None:
                    st.toast("Read-aloud uses Amazon Polly, so it needs AWS (off in demo mode).")
                else:
                    try:
                        st.audio(speak_fn(step_script(s.number, s.instruction, s.sensory_cue)),
                                 format="audio/mp3", autoplay=True)
                    except Exception as e:
                        st.error(f"Couldn't read aloud: {e}")
            b1, b3 = st.columns([1, 1.4])
            if b1.button("‹ Back", disabled=idx == 0, use_container_width=True):
                ss.cook_step = idx - 1
                st.rerun()
            if idx < len(r.steps) - 1:
                if b3.button("Next step ›", type="primary", use_container_width=True):
                    ss.cook_step = idx + 1
                    st.rerun()
            else:
                b3.button("🎉 Done!", type="primary", use_container_width=True, on_click=st.balloons)
            with st.expander(f"🧺 Get these ready ({len(r.ingredients)})"):
                for n, i in enumerate(r.ingredients):
                    st.checkbox(f"{i.quantity} · {i.name}" + (" (approx)" if i.is_estimate else ""), key=f"have{n}")

    with t_ask:
        if n_q:
            st.markdown('<div class="screen-p">A first-timer could get stuck here. Call her, type her answers, '
                        "and the recipe updates with her real amounts.</div>", unsafe_allow_html=True)
            with st.form("ask_dadi"):
                answers = {q.question: st.text_input(q.question, help=q.why, key=f"q{n}")
                           for n, q in enumerate(r.questions_for_cook)}
                if st.form_submit_button("Update the recipe with her answers", type="primary",
                                         use_container_width=True):
                    if any(a.strip() for a in answers.values()):
                        with st.spinner("Updating..."):
                            try:
                                ss.recipe, ss.model = refine_fn(ss.transcript, r, answers,
                                                                output_language=ss.out_lang)
                                st.rerun()
                            except Exception as e:
                                st.error(str(e))
                    else:
                        st.warning("Type at least one answer first.")
        else:
            st.success("No open questions. This recipe is ready to cook! 🎉")

    if st.button("＋ Start a new recipe", use_container_width=True):
        reset()
        st.query_params.clear()
        ss.opened_id = None
        st.rerun()

    from andaaz.kitchen import DRAFT_MODEL
    heard = "Whisper (on this laptop)" if settings.local else "Amazon Transcribe"
    if ss.model == DRAFT_MODEL:
        made = f"Made with {heard} + the Andaaz kitchen table (no AI model was used for this draft)"
    elif settings.local:
        made = f"Made with Whisper + Strands Agents (AWS open source), running locally · model: {ss.model}"
    else:
        made = f"Made with Amazon Transcribe + Strands Agents on Amazon Bedrock · model: {ss.model}"
    st.markdown(f'<div class="made">{html.escape(made)}</div>', unsafe_allow_html=True)
