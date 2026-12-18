"""Read-aloud without AWS: the browser's own speech engine (Web Speech API), Indian voice if present."""

from __future__ import annotations

import json


def speak_button_html(text: str, label: str = "🔊 Read it aloud") -> str:
    # escape "<" so text like "</script>" cannot end the script tag
    payload = json.dumps(text).replace("<", "\\u003c")
    return f"""
<button id="b" style="width:100%;padding:.55rem;border-radius:.5rem;border:1px solid #e3cbb5;background:#fffdf9;
  color:#3b2a22;font:inherit;font-family:sans-serif;cursor:pointer">{label}</button>
<script>
const text = {payload};
document.getElementById('b').onclick = () => {{
  const s = window.speechSynthesis; s.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const v = s.getVoices();
  u.voice = v.find(x => x.lang === 'hi-IN') || v.find(x => x.lang === 'en-IN') || null;
  u.lang = u.voice ? u.voice.lang : 'en-IN'; u.rate = 0.95;
  s.speak(u);
}};
</script>"""
