"""App-style share buttons: copy the family link, or send the recipe on WhatsApp in one tap."""

from __future__ import annotations

import json
from urllib.parse import quote


def whatsapp_url(text: str) -> str:
    return "https://wa.me/?text=" + quote(text, safe="")


def share_buttons_html(text: str, link: str | None = None) -> str:
    """Buttons for a small component iframe. Values go in as JSON, with "<" escaped, so no text can end the script."""
    data = json.dumps({"text": text, "link": link or "", "wa": whatsapp_url(text + (f"\n\n{link}" if link else ""))})
    data = data.replace("<", "\\u003c")
    copy_btn = ('<button id="c">🔗 Copy family link</button>' if link else '<button id="c">📋 Copy recipe</button>')
    return f"""
<style>
  body {{ margin:0; font-family:"Source Sans Pro",sans-serif; }}
  button, a {{ display:flex; align-items:center; justify-content:center; gap:.4rem; width:100%; box-sizing:border-box;
    height:46px; margin:0 0 8px; border-radius:14px; border:1px solid #ecd9c7; background:#fff; color:#5a3d30;
    font:700 15px "Source Sans Pro",sans-serif; cursor:pointer; text-decoration:none; }}
  a {{ background:#25d366; border-color:#25d366; color:#fff; }}
  button:active, a:active {{ transform:scale(.97); }}
</style>
<a id="w" target="_blank" rel="noopener">💬 Send on WhatsApp</a>
{copy_btn}
<script>
const d = {data};
document.getElementById('w').href = d.wa;
const b = document.getElementById('c');
b.onclick = async () => {{
  const value = d.link || d.text;
  try {{ await navigator.clipboard.writeText(value); }}
  catch (e) {{ const t = document.createElement('textarea'); t.value = value; document.body.appendChild(t);
               t.select(); document.execCommand('copy'); t.remove(); }}
  const old = b.textContent; b.textContent = '✅ Copied'; setTimeout(() => b.textContent = old, 1600);
}};
</script>"""
