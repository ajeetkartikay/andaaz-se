"""Read-aloud without AWS: the browser's own speech engine (Web Speech API), Indian voice if present."""

from __future__ import annotations

import json


def speak_button_html(text: str | list[str], label: str = "🔊 Read it aloud", language: str = "hi-IN",
                      autoplay: bool = False) -> str:
    """A read-aloud button; with autoplay the step is also read as soon as it appears (hands-free cooking)."""
    # escape "<" so text like "</script>" cannot end the script tag
    payload = json.dumps(text).replace("<", "\\u003c")
    return f"""
<button id="b" style="width:100%;padding:.55rem;border-radius:.5rem;border:1px solid #e3cbb5;background:#fffdf9;
  color:#3b2a22;font:inherit;font-family:sans-serif;cursor:pointer">{label}</button>
<script>
const texts = [].concat({payload}); const lang = {json.dumps(language)};
const say = () => {{
  const s = window.speechSynthesis; s.cancel();
  const v = s.getVoices();
  const other = lang === 'en-IN' ? 'hi-IN' : 'en-IN';
  const voice = v.find(x => x.lang === lang) || (lang === 'en-IN' && v.find(x => x.lang.startsWith('en')))
                || v.find(x => x.lang === other) || null;
  for (const text of texts) {{  // one after another: the browser queues them
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice; u.lang = voice ? voice.lang : lang; u.rate = 0.95;
    s.speak(u);
  }}
}};
document.getElementById('b').onclick = say;
if ({json.dumps(autoplay)}) {{
  // voices load late on some phones: speak once they are there
  if (window.speechSynthesis.getVoices().length) say(); else window.speechSynthesis.onvoiceschanged = () => say();
}}
</script>"""
