# Run Andaaz Se on your laptop (no AWS account needed)

Local mode runs everything on your own machine:

| Part | AWS mode | Local mode |
| --- | --- | --- |
| Speech to text | Amazon Transcribe | **faster-whisper** (OpenAI Whisper, runs on your CPU) |
| Recipe agent | **Strands Agents** + Amazon Bedrock | **Strands Agents** + **Ollama** (a free model on your laptop) |
| Read aloud | Amazon Polly | Your browser's built-in voice |

Strands Agents is AWS's open-source agent SDK, and the hackathon accepts AWS open-source tools running
locally. Switching back to AWS later means changing one line in `.env`.

Time: about 30 minutes, mostly downloads. Laptop needs **8 GB RAM minimum** (16 GB is better) and ~8 GB free disk.

## 1. Install the tools

- **Python 3.11 or 3.12**: <https://www.python.org/downloads/> (Windows: tick "Add Python to PATH").
- **Git**: <https://git-scm.com/downloads>
- **Ollama**: <https://ollama.com/download>. Install it and leave it running (it sits in the system tray).

## 2. Download the AI model (one time)

Open a terminal (Windows: PowerShell) and run **one** of these:

```bash
ollama pull qwen3:8b     # 16 GB RAM + 8 GB GPU: best Hindi understanding (5 GB download)
ollama pull qwen3:4b     # 16 GB RAM: lighter (2.5 GB download)
ollama pull qwen3:1.7b   # 8 GB RAM or a 4 GB GPU (e.g. GTX 1650): fast (1.4 GB download)
```

Pick the one that fits **entirely on your GPU**: while a recipe is being made, `ollama ps` should say
`100% GPU`. A model split between CPU and GPU can be 10x slower.

C: drive full? Models go to `C:\Users\<you>\.ollama` by default. To use another drive, set
`OLLAMA_MODELS` (e.g. `E:\ollama-models`) in your user environment variables, then quit Ollama from
the tray and start it again.

Check it works: `ollama run qwen3:8b "gajar ka halwa mein kya daalte hain?"` (type `/bye` to exit).

## 3. Get the code and install

```bash
cd andaaz-se                  # the unzipped folder, or your git clone
python -m venv .venv
# Windows:  .venv\Scripts\activate        Mac/Linux:  source .venv/bin/activate
pip install -r requirements-local.txt
```

## 4. Switch on local mode

Copy `.env.example` to `.env` (Windows: `copy .env.example .env`) and set:

```
ANDAAZ_MODE=local
ANDAAZ_OLLAMA_MODEL=qwen3:8b      # or qwen3:4b / qwen3:1.7b, whichever you pulled
ANDAAZ_OLLAMA_CTX=8192
ANDAAZ_WHISPER_MODEL=small
```

## 5. Run it

```bash
streamlit run app.py
```

It opens at <http://localhost:8501>. The mic works there because it's localhost.

- **First voice note** downloads the Whisper `small` model (~500 MB), once.
- A recipe takes **1 to 3 minutes** on a laptop CPU. The AWS version takes about 20 seconds. For the
  demo video, cut the wait in editing.
- No recording yet? Use the **Paste text** tab with `samples/gajar_halwa_transcript.txt`.

## How local mode stays accurate with a small model

Small laptop models slip on details (calling elaichi "cumin", listing a spoon as an ingredient,
shuffling steps). So in local mode `andaaz/kitchen.py`:

1. gives the model a glossary of her kitchen words and every amount she said, already looked up in the
   kitchen table, before it writes;
2. asks Strands Agents for one JSON answer constrained to the `Recipe` schema (fast on small models);
3. checks the answer against the transcript: correct names, amounts from the table, no utensils as
   ingredients, steps in the order she said them, and heat or time only where she said it.

## Tuning

| Problem | Fix |
| --- | --- |
| "Can't reach Ollama" | Open the Ollama app, then `ollama list` should show your model. |
| Transcript is poor Hindi | Set `ANDAAZ_WHISPER_MODEL=medium` (better, ~3x slower) and pick "Mostly Hindi" in the app. |
| Recipe misses amounts or is in the wrong format | Use `qwen3:8b` instead of `4b`. Edit the transcript in step 2 so it's cleaner. |
| Everything is very slow | Run `ollama ps`. If it isn't `100% GPU`, use a smaller model (`qwen3:1.7b`) or `ANDAAZ_OLLAMA_CTX=4096`. Close Chrome tabs; use Whisper `base`. |
| `cublas64_12.dll is not found` | Whisper tried your NVIDIA GPU. Set `ANDAAZ_WHISPER_DEVICE=cpu` in `.env` (the default). |
| `unexpected keyword argument 'metadata_errors'` | Fixed in the code: we decode audio ourselves, so any PyAV version works. |
| Transcript comes out in Devanagari | Local mode converts it to Roman Hinglish automatically so the kitchen table can read it. |
| Read aloud is silent | Your OS needs a Hindi or Indian English voice. Windows: Settings → Time & language → Speech → Add voices → Hindi. |

## When AWS credits arrive

Set `ANDAAZ_MODE=aws` in `.env` and follow [AWS_SETUP.md](AWS_SETUP.md) from step 3, then [DEPLOY.md](DEPLOY.md).
Nothing else changes.
