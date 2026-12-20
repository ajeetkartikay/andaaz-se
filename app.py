"""Andaaz Se — turn a home cook's voice note into a recipe anyone can follow.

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

st.set_page_config(page_title="Andaaz Se · Ghar ka andaaz, ab recipe mein", page_icon="🥕", layout="centered",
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

from andaaz.speak import step_script, voice_language  # noqa: E402  (pure helpers, no AWS)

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
    '<div><div class="t">Andaaz Se</div><div class="s">Ghar ka andaaz, ab recipe mein</div></div>'
    f'<div class="chip">● {mode_chip}</div></div>',
    unsafe_allow_html=True)

if not settings.mock and not settings.local and not settings.bucket:
    st.error("Set ANDAAZ_BUCKET in your .env file first (see docs/AWS_SETUP.md).")
    st.stop()


def load_sample() -> None:
    from andaaz.mock import SAMPLE_TRANSCRIPT
    reset()
    ss.transcript, ss.lang, ss.view = SAMPLE_TRANSCRIPT, "typed", 2


# ================= Screen 1: voice note =================
if view == 1:
    st.markdown(
        '<div class="welcome"><div class="big-emoji">🍲</div>'
        "<h2>Ghar ki rasoi ka andaaz.<br>Ab sabke liye.</h2>"
        "<p>Record anyone in the family cooking. Get a recipe.</p></div>", unsafe_allow_html=True)
    st.button("🥕  Try a sample: gajar ka halwa  ›", key="tile_sample", on_click=load_sample, use_container_width=True)

    tab_rec, tab_up, tab_text = st.tabs(["🎙️ Record", "📁 Upload", "⌨️ Type"])
    audio, name = None, None
    with tab_rec:
        rec = st.audio_input("Record", label_visibility="collapsed")
        if rec:
            audio, name = rec.getvalue(), "recording.wav"
    with tab_up:
        # No file-type filter: phone pickers grey out WhatsApp's .opus notes when the page lists types.
        # andaaz.audio checks what the file really is, and converts what Transcribe can't read.
        up = st.file_uploader("Upload", label_visibility="collapsed")
        if up:
            from andaaz.audio import prepare
            try:
                audio, name = prepare(up.getvalue(), up.name)
            except ValueError as e:
                st.error(str(e))
    with tab_text:
        typed = st.text_area("Type", height=140, label_visibility="collapsed",
                             placeholder="Pehle gajar dho ke kaddukas kar le...")
        if st.button("Use this text ›", type="primary", disabled=not typed.strip(), use_container_width=True):
            reset()
            from andaaz import kitchen
            from andaaz.translit import has_devanagari, to_roman
            text = typed.strip()
            text = to_roman(text) if has_devanagari(text) else text
            ss.transcript, ss.lang = kitchen.punctuate(text), "typed"  # "1½ cup" -> "1 1/2 cup", long lines split
            ss.view = 2
            st.rerun()

    lang = st.segmented_control("Spoken in", ["auto", "hindi", "english"], default="auto", key="speaks",
                                format_func={"auto": "Hinglish", "hindi": "Hindi", "english": "English"}.get) or "auto"
    st.caption({"auto": "Hindi and English words mixed, like most of us.", "hindi": "Only Hindi.",
                "english": "Only English."}[lang] + " This only helps us hear it right.")
    if st.button("🎧 Listen", type="primary", disabled=audio is None and not settings.mock,
                 use_container_width=True, key="listen"):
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

# ================= Screen 2: read back and fix =================
elif view == 2:
    st.button("‹ Back", type="tertiary", on_click=go, args=(1,))
    st.markdown('<div class="screen-h">What we heard</div>'
                '<div class="screen-p">Tap to fix any wrong word.</div>', unsafe_allow_html=True)
    edited = st.text_area("Transcript", ss.transcript, height=260, label_visibility="collapsed")
    out_lang = st.segmented_control("Recipe in", ["english", "hinglish", "hindi"], default=ss.out_lang,
                                    key="out_lang_pick",
                                    format_func={"english": "English", "hinglish": "Hinglish", "hindi": "हिंदी"}.get
                                    ) or ss.out_lang
    st.caption(render.LANG_HINT[out_lang])
    if settings.local and len(ss.transcript.split()) > 600:
        st.caption("ℹ️ Long note: the laptop model reads only the cooking parts.")
    if out_lang == "hindi" and settings.local and any(x in settings.ollama_model for x in (":0.6b", ":1.7b", ":4b")):
        st.caption("ℹ️ Small laptop model: English or Hinglish reads better.")
    if st.button("✨ Make the recipe", type="primary", use_container_width=True):
        ss.transcript, ss.out_lang = edited, out_lang
        with st.spinner("Turning every 'thoda sa' into a real measure..."):
            try:
                ss.recipe, ss.model = make_recipe_fn(edited, output_language=out_lang)
                ss.cook_step, ss.have, ss.view = 0, set(), 3
                st.rerun()
            except Exception as e:
                st.error(str(e))

# ================= Screen 4: family cookbook =================
elif view == 4:
    st.markdown('<div class="screen-h">Family cookbook</div>', unsafe_allow_html=True)
    try:
        _book = cookbook.recent(20)
    except Exception:  # noqa: BLE001 - the cookbook is optional; the app works without it
        _book = []
    if not _book:
        st.markdown('<div class="empty">📚<br>No saved recipes yet.</div>', unsafe_allow_html=True)
    for e in _book:
        if st.button(f"🍲  {e.title}  ›", key=f"book_{e.id}", use_container_width=True):
            st.query_params["r"] = e.id
            st.rerun()

# ================= Screen 3: recipe =================
else:
    r: Recipe = ss.recipe
    st.button("‹ Edit what we heard", type="tertiary", on_click=go, args=(2,))
    n_q = len(r.questions_for_cook)
    if ss.model.startswith("kitchen table"):
        st.markdown("<span class='draft-note'>Draft · written from the cook's own words</span>", unsafe_allow_html=True)
    t_card, t_cook, t_ask, t_dec = st.tabs(["📖 Recipe", "👩‍🍳 Cook",
                                            f"🙋 Ask · {n_q}" if n_q else "🙋 Ask ✓", "🔍 Decoder"])

    with t_dec:
        st.markdown(render.decoder_html(ss.transcript), unsafe_allow_html=True)

    with t_card:
        slug = "".join(ch if ch.isalnum() else "-" for ch in r.title.lower()).strip("-") or "recipe"
        a1, a2, a3, a4 = st.columns(4)
        if a1.button("📚\nSave" if not ss.saved_id else "✅\nSaved", key="act_save", use_container_width=True):
            try:
                ss.saved_id = cookbook.save(r, ss.transcript, ss.model, recipe_id=ss.saved_id)
                st.query_params["r"] = ss.opened_id = ss.saved_id
                st.toast("Saved to the family cookbook 📚")
            except Exception as e:  # noqa: BLE001
                st.error(f"Couldn't save: {e}")
        with a2.popover("📤\nShare", use_container_width=True):
            import streamlit.components.v1 as components
            from andaaz.share import share_buttons_html
            link = cookbook.share_url(ss.saved_id, _base_url()) if ss.saved_id else None
            components.html(share_buttons_html(render.to_whatsapp(r), link), height=112)
            if not link:
                st.caption("Save it first to get a family link.")
        from andaaz.pdf import recipe_pdf
        a3.download_button("🖨️\nPDF", recipe_pdf(r), file_name=f"{slug}.pdf", key="act_print",
                           mime="application/pdf", use_container_width=True)
        a4.download_button("⬇️\nNotes", render.to_markdown(r), file_name=f"{slug}.md", key="act_notes",
                           use_container_width=True)
        show_words = st.toggle("🗣️ Show the cook's own words under each step", value=False, key="show_words")
        st.markdown(render.card_html(r, quotes=show_words), unsafe_allow_html=True)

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
                   if s.dadi_quote and render._needs_words(s.instruction) else "")
                + "</div>", unsafe_allow_html=True)
            # hands-free: each step is read out as soon as it shows (turn it off with the switch)
            auto = st.toggle("🔊 Read each step aloud", value=True, key="auto_read")
            script = step_script(s.number, s.instruction, s.sensory_cue, ss.out_lang)
            if speak_fn == "browser":
                import streamlit.components.v1 as components
                from andaaz.browser_voice import speak_button_html
                components.html(speak_button_html(script, language=voice_language(ss.out_lang), autoplay=auto),
                                height=48)
            elif auto and speak_fn is not None:
                try:
                    st.audio(speak_fn(script, voice_language(ss.out_lang)), format="audio/mp3", autoplay=True)
                except Exception as e:  # noqa: BLE001 - cooking goes on without the voice
                    st.caption(f"Couldn't read aloud: {e}")
            elif st.button("🔊 Read it aloud", use_container_width=True):
                if speak_fn is None:
                    st.toast("Read-aloud needs AWS (off in demo mode).")
                else:
                    try:
                        st.audio(speak_fn(script, voice_language(ss.out_lang)), format="audio/mp3", autoplay=True)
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
            st.markdown('<div class="screen-p">Call the cook, type their answers, the recipe updates.</div>',
                        unsafe_allow_html=True)
            with st.form("ask_dadi"):
                answers = {q.question: st.text_input(q.question, help=q.why, key=f"q{n}")
                           for n, q in enumerate(r.questions_for_cook)}
                if st.form_submit_button("Update recipe", type="primary", use_container_width=True):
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
            st.success("Ready to cook! 🎉")

    from andaaz.kitchen import DRAFT_MODEL
    heard = "Whisper" if settings.local else "Amazon Transcribe"
    if ss.model == DRAFT_MODEL:
        made = f"{heard} + Andaaz kitchen table (no AI model)"
    elif settings.local:
        made = f"Whisper + Strands Agents on this laptop · {ss.model}"
    else:
        made = f"Amazon Transcribe + Strands Agents on Amazon Bedrock · {ss.model}"
    st.markdown(f'<div class="made">{html.escape(made)}</div>', unsafe_allow_html=True)


# ---------------- bottom tab bar ----------------
def _new() -> None:
    reset()
    st.query_params.clear()
    ss.opened_id = None


nav_view = 3 if view == 2 and ss.recipe else view
with st.container(key="bottomnav"):
    n1, n2, n3 = st.columns(3)
    n1.button("➕\nNew", key="nav_new", type="tertiary", on_click=_new, use_container_width=True)
    n2.button("📖\nRecipe", key="nav_recipe", type="tertiary", on_click=go, args=(3,), disabled=not ss.recipe,
              use_container_width=True)
    n3.button("📚\nCookbook", key="nav_book", type="tertiary", on_click=go, args=(4,), use_container_width=True)
active = {1: "nav_new", 3: "nav_recipe", 4: "nav_book"}.get(nav_view)
if active:
    st.markdown(f"<style>.st-key-{active} button {{ color:#b8432f !important; }}"
                f".st-key-{active} button p {{ color:#b8432f !important; }}</style>", unsafe_allow_html=True)
