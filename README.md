# 🥕 Andaaz Se

**Dadi doesn't measure. She just knows. Record her cooking, and get a recipe anyone can follow.**

Every winter, someone's grandmother makes gajar ka halwa the way she always has: "thoda sa ghee",
"ek mutthi kaju", "jab tak ghee kinare chhod de". None of it is written down. When a grandchild in a
hostel or a new city tries to make it on their first winter away from home, they can't.

Andaaz Se turns a voice note of her cooking, in Hindi, Hinglish or English, into a clear recipe that keeps
her voice: real quantities for her "andaaz", the sensory cues that tell you when it's ready, and a short
list of questions to ask her before you cook.

Built for **AWS Winter Hacks 2026** on **Strands Agents** (AWS's open-source agent SDK). It runs two ways:

- **Local mode**, no cloud account: Strands Agents + Ollama, Whisper speech-to-text, browser voice.
- **AWS mode**: Strands Agents on **Amazon Bedrock**, **Amazon Transcribe**, **Amazon S3**, **Amazon Polly**,
  deployed with **CloudFormation**, **EC2** and **CloudFront**.

One line in `.env` switches between them.

## What it does

1. **Record or upload** a voice note (WhatsApp voice notes work).
2. **Amazon Transcribe** writes down what she said, picking Hindi or Indian English automatically.
3. **Check what we heard**: fix any word the machine got wrong (Hinglish is hard, so you stay in control).
4. **The Andaaz Se agent** (Strands Agents + Bedrock) writes the recipe:
   - every vague amount is converted by a **tool** (`estimate_quantity`) backed by a kitchen table, not guessed
     by the model, and shown with an **estimate** badge and what she actually said
   - steps with flame level, time, and **"Ready when"** cues in her own words
   - **Dadi's secrets**: the tips she drops along the way
5. **Ask dadi before you cook**: the agent lists the gaps a first-timer would trip on ("Mawa kab daalna hai?").
   Type her answers and the recipe updates, replacing estimates with her real amounts.
6. **Cook mode**: one big step at a time with its "ready when" cue, an ingredient checklist, and
   **Read it aloud** (Amazon Polly, Indian voice) so you never touch the phone with ghee-covered hands.
7. **Write it in English, Hinglish or हिंदी**, so it works for the grandchild in Bengaluru *and* the chachi in Meerut.
8. **Save** a printable recipe card, Markdown, or **share on WhatsApp** to the family group.

## Architecture

```mermaid
flowchart LR
    A[🎙️ Voice note<br/>record / upload] --> B[(Amazon S3)]
    B --> C[Amazon Transcribe<br/>hi-IN / en-IN auto-detect]
    C --> D[Check & fix transcript<br/>human in the loop]
    D --> E[Strands Agent]
    E <--> F[Amazon Bedrock<br/>Claude Sonnet 4.6 → Nova Pro fallback]
    E <--> G[[Tool: estimate_quantity<br/>thoda sa → 1-2 tbsp]]
    E --> H[Structured Recipe<br/>Pydantic]
    H --> I[Ask-dadi loop] --> E
    H --> J[Recipe card · Cook mode · WhatsApp]
    J --> K[Amazon Polly<br/>read step aloud]
```

| AWS piece | Why |
| --- | --- |
| **Amazon Transcribe** | Batch speech-to-text with **multi-language identification** (`hi-IN` + `en-IN` in the same sentence, i.e. Hinglish) and speaker labels (dadi vs. the grandchild asking "kitna?"). |
| **Amazon S3** | Holds the voice note and Transcribe's output. |
| **Strands Agents** (open source) | The agent loop: model + tool use + structured output into a typed `Recipe`. |
| **Amazon Bedrock** | Runs the model. Tries Claude Sonnet 4.6 and falls back to Amazon Nova Pro if an account hasn't enabled Claude yet. |
| **Amazon Polly** | Reads steps aloud in Cook mode, and generates a Hindi test voice note. |
| **CloudFormation, EC2, CloudFront** | One-click deploy with an HTTPS link; the server uses an IAM role (no keys) and only CloudFront can reach it. |
| **S3 lifecycle** | Family voice notes are private and auto-deleted after 7 days. |

### The hard part: "thoda sa"

The organisers' brief named it: *lining up what she says with what she does, especially when "thoda sa"
comes with a gesture the microphone can't capture.* Our approach:

- **Don't let the model invent numbers.** `andaaz/measures.py` maps phrases (`thoda sa`, `chutki`, `ek mutthi`,
  `katori`, `swaad anusaar`, `do-teen`…) and ingredient types (spice, fat, sweetener, liquid, nuts…) to an
  estimate, a metric value, a confidence and a note. "Thoda sa" means ½ tsp of elaichi but 1–2 tbsp of ghee.
- **Always show it's an estimate**, next to her original words.
- **Close the gap with the human who knows**: the agent asks the questions only she can answer, and the
  second pass replaces estimates with her real amounts.

## Run it

**On your laptop, no AWS account** ([docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md)):

```bash
ollama pull qwen3:8b
pip install -r requirements-local.txt
cp .env.example .env            # ANDAAZ_MODE=local
streamlit run app.py
```

**On AWS** ([docs/AWS_SETUP.md](docs/AWS_SETUP.md)):

```bash
pip install -r requirements.txt
cp .env.example .env            # ANDAAZ_MODE=aws, set ANDAAZ_BUCKET
aws login --region us-east-1
streamlit run app.py
```

Try the UI with no AWS at all: set `ANDAAZ_MOCK=1` in `.env`.

Live on AWS with one CloudFormation template: **[docs/DEPLOY.md](docs/DEPLOY.md)**.

Tests: `pip install -r requirements-dev.txt && pytest`

## Project layout

```
app.py                  Streamlit app (3 steps: voice note → check → recipe)
andaaz/transcribe.py    S3 upload + Amazon Transcribe job
andaaz/agent.py         Strands agent, estimate_quantity tool, Bedrock or Ollama model, refine loop
andaaz/measures.py      The "andaaz" table: vague phrase × ingredient type → estimate
andaaz/schema.py        Recipe / Ingredient / Step / Question (structured output)
andaaz/render.py        Recipe card HTML, Markdown + WhatsApp export
andaaz/speak.py         Amazon Polly read-aloud for Cook mode
andaaz/kitchen.py       Local mode: glossary + checks a small model's recipe against her actual words
samples/                Four transcripts to try: gajar ka halwa, masala chai, til ke laddoo, sarson ka saag
andaaz/local_stt.py     Local mode: faster-whisper speech-to-text with a kitchen-word prompt
andaaz/browser_voice.py Local mode: read-aloud with the browser's speech engine
deploy/andaaz-se.yaml   CloudFormation: EC2 + IAM role + S3 + CloudFront
scripts/make_sample_audio.py   Hindi test voice note with Amazon Polly
docs/                   AWS setup guide, demo script
```

## What's next

- Line up video with the audio so a gesture ("itna") can be read from the frame.
- A family cookbook: save recipes to DynamoDB and share a link (Amplify).
- Custom Transcribe vocabulary for kitchen words (kaddukas, tadka, mawa) to cut transcription errors further.

## License

MIT
