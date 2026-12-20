<p align="center"><img src="docs/images/andaaz-se-logo.png" width="360" alt="Andaaz Se: Boli se, Recipe tak"></p>

# Andaaz Se

[![tests](https://github.com/ajeetkartikay/andaaz-se/actions/workflows/tests.yml/badge.svg)](https://github.com/ajeetkartikay/andaaz-se/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![Strands Agents](https://img.shields.io/badge/agent-Strands%20Agents-ff9900)
![license](https://img.shields.io/badge/license-MIT-green)

**Boli se, Recipe tak.** Ghar ki rasoi ka andaaz, ab sabke liye: record anyone in the family cooking, and get a
recipe anyone can follow.

**🔗 Live demo: https://3.237.61.254.sslip.io** (open it on a phone: it's built like an app). It runs on
Amazon EC2 with HTTPS from Caddy, plus Transcribe, Polly, DynamoDB and S3, deployed with one CloudFormation template.

> **Honest status.** Amazon CloudFront and Amazon Bedrock are waiting on AWS's new-account verification
> (AWS Support case #179774245400862, which confirmed our setup is fine). Until that clears, the live site
> serves HTTPS straight from EC2, and when Bedrock refuses, the app makes a clearly labelled
> **kitchen-table draft** in seconds instead of an error. Bedrock switches on with **no code change** once the
> account is verified. Every AI feature also runs today in local mode (Strands Agents with Ollama), and the
> organisers score local and deployed builds with the same care.

### Idea and impact: winter is when the family's recipes come out

Winter is when Indian families gather: gajar ka halwa on the first cold night, gulab jamun and laddoos for
Lohri, Christmas and the wedding season, sarson ka saag with makki ki roti. It's also the one time of year
when the person who really knows these recipes is in the kitchen, cooking them the way they always have:
"thoda sa ghee", "ek mutthi kaju", "jab tak ghee kinare chhod de". None of it is written down. When a
grandchild in a hostel or a new city tries to make it on their first winter away from home, they can't.

**Andaaz Se is for that family.** Record anyone cooking this season (a mother, a nani, a dadi, a chacha), in
Hindi, Hinglish or English, and get a clear recipe that keeps the cook's voice: real quantities for their
"andaaz", the cues that tell you when it's ready, and the questions to ask before you start. Then share it on
WhatsApp with the whole family, so the recipe outlives the winter. **The numbers come from a kitchen table,
not from the AI.**

### Built on AWS

**Strands Agents** (AWS's open-source agent SDK) runs the recipe agent on **Amazon Bedrock**, with a tool
that looks up every vague amount. **Amazon Transcribe** hears Hindi and English in the same sentence,
**Amazon Polly** reads the steps aloud, **Amazon DynamoDB** keeps the family cookbook, **Amazon S3** holds
voice notes for 7 days, and **one CloudFormation template** deploys it all on **Amazon EC2**. It also runs fully
on a laptop (Whisper + Strands Agents with Ollama), which the judges score with the same care.

### Design and usability

It's built like a phone app: record or upload a WhatsApp voice note, tap **Listen**, fix any word, tap
**Make the recipe**. Then four tabs: **Ingredients**, **Steps** (with **Read all steps aloud**), **Ask** (up to 3
questions for the cook) and **Decoder**. English, Hinglish or हिंदी in one tap, dark mode for the kitchen at night.

### Execution

It works end to end, live on AWS, on real family recordings (an eggless cake from a teammate's mother, a
grandmother's gulab jamun), and 100 automated tests run on every push. See [the AI in action](#see-the-ai-in-action)
below.

Built for **AWS Winter Hacks 2026**.

![Andaaz Se on a phone: home, the Ingredients tab, the Steps tab with read-aloud, and dark mode](docs/images/app-screens.png)

<p align="center"><img src="docs/images/decoder.png" width="320" alt="The Decoder tab: the cook's words, with every vague amount, flame, time and ready-when cue underlined and numbered"></p>

## Try it in two minutes

| How | Needs | Command |
| --- | --- | --- |
| **Demo mode** | Python only | `pip install -r requirements.txt` · copy `.env.example` to `.env`, set `ANDAAZ_MOCK=1` · `streamlit run app.py` |
| **Local mode** | A laptop. No cloud account; voice never leaves the house | Whisper + Strands Agents with Ollama ([docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md)) |
| **AWS mode** | An AWS account | Transcribe + Strands Agents on Bedrock + Polly ([docs/AWS_SETUP.md](docs/AWS_SETUP.md), [docs/DEPLOY.md](docs/DEPLOY.md)) |

Paste any file from [`samples/`](samples) (gajar ka halwa, masala chai, til ke laddoo, sarson ka saag) into
the **Paste text** tab, or record your own.

## One voice note, start to finish

1. **Record, upload or type** a voice note (WhatsApp voice notes work, .opus included, from a phone too).
2. **Speech to text**: Amazon Transcribe (AWS mode) or Whisper on the laptop (local mode). Hindi written in
   Devanagari is converted to Roman Hinglish, the way families type it.
3. **Check what we heard**: fix any word the machine got wrong (Hinglish is hard, so you stay in control).
4. **The Andaaz Se agent** (Strands Agents) writes the recipe:
   - every vague amount is converted by a **tool** (`estimate_quantity`) backed by a kitchen table, not guessed
     by the model, and shown with an **estimate** badge next to what the cook actually said
   - steps with flame level, time, and **"Ready when"** cues in the cook's own words
5. **The kitchen check** (`andaaz/kitchen.py`) reads the cook's words again and checks the recipe against them
   (see the design rules below).
6. **🔍 Andaaz decoder**: the cook's own words, with every "thoda sa", flame, time and "jab tak…" underlined and
   numbered, with what each one means listed below, so you can see exactly where each number came from.
7. **Ask the cook**: up to 3 questions only the cook can answer ("ghee 'thoda sa' matlab kitna?"), the same
   in every language. Type the answers and the recipe updates, replacing estimates with real amounts.
8. **Ingredients tab and Steps tab**: every step on one page, each with its amount, and **🔊 Read all steps
   aloud** one after another (Amazon Polly's Kajal voice, or the browser's voice), with amounts spoken the way
   people say them ("lagbhag", "dedh"), so you never touch the phone with ghee-covered hands. The cook's own
   words under each step are one toggle away.
9. **English, Hinglish or हिंदी**, then a **PDF** recipe card, notes, or **share on WhatsApp**. And a
   **🌙 dark mode** for the kitchen at night.
10. **📚 Family cookbook**: save the recipe (once: saving again never makes a duplicate) and get a link the whole
    family can open and cook from. On AWS it lives in Amazon DynamoDB; on a laptop, in a local folder. Audio is never kept.

## See the AI in action

A real run, not a mock-up: the gajar ka halwa voice note in [`samples/`](samples) through the Strands agent on a
laptop (qwen3:1.7b with Ollama, the smallest model we support). The left column is the cook's own words, the
middle is what the model wrote, and the right is what Andaaz Se shows after the kitchen check. The model's
output is kept word for word in `tests/test_core.py` (`_sloppy_recipe`), so a test fails if the check ever lets
one of these slips through.

| The cook said | The model wrote | Andaaz Se shows |
| --- | --- | --- |
| "thoda sa ghee daal" … "do teen bade chammach" | Ghee, 1/2 cup | Ghee, **1-2 tbsp + 3 to 4½ tbsp later** *(estimate, the cook's words shown)* |
| "cheeni daal, andaaz se, main toh ek katori" | Cheeni (chickpea flour), 3/4 cup | Sugar, **3/4 cup (~150 g)**, from "ek katori" |
| "elaichi, chutki bhar pisi hui" | Elaichi (cumin), 1 tsp | Green cardamom, **1/8 tsp** |
| "do teen bade chammach" | Chamach (oil), 3 tbsp, as an ingredient | Removed: a spoon is not an ingredient |
| "ek mutthi kaju badam kishmish" | *(forgotten)* | Cashews, almonds, raisins, **1/4 cup each** |
| "medium aanch pe bhoon, das pandrah minute, jab tak kaccha pan na chala jaaye" | Medium heat, 20-25 min, "should be well combined", on every step | Medium, **10-15 min**, ready when **the raw smell is gone and it looks glossy** |
| "jab ghee kinare chhodne lage na, tab samajh le ban gaya" | *(missing)* | **The fat separates at the edges: it's done** |

On Amazon Bedrock the bigger model makes far fewer slips, and the same check still grounds every number.

## Design rules: the numbers aren't the AI's

An AI that invents "1/2 cup of ghee" is worse than no recipe. So the model writes the words, and code decides
the facts. Every rule below is enforced in code and covered by tests (`tests/test_core.py`):

1. **Amounts come from the kitchen table** (`andaaz/measures.py`): the cook's phrase × the ingredient type → an
   estimate, a metric value, a confidence and a note. "Thoda sa" is ⅛ tsp of elaichi but 1–2 tbsp of ghee.
   Counts multiply: "do katori" is 1½ cups.
2. **Amounts belong to the right food**, by Hindi word order: "ek katori, suji" (before the food) and
   "ghee daal, do bade chammach" (after it), including lists ("ek mutthi kaju badam kishmish").
3. **Every estimate is labelled**, with the cook's own words next to it.
4. **Exact stays exact**: "ek kilo gajar" is 1 kg, not an estimate.
5. **Spoons, bowls and kadhai are never ingredients**, and foods the cook never said are removed from the steps
   ("add a little salt" when the cook didn't say salt). "Bina tel ke" means *without* oil.
6. **The cook's heat, time and "ready when" words win** over the model's: "dheemi aanch" is low, "das pandrah minute"
   is 10–15 min, "jab tak ghee kinare chhod de" is the done cue.
7. **The title names the cook's dish**, never an example the model copied.
8. **Nothing is invented**: the check only corrects, grounds and trims.

In local mode, where the model is small, the check is stricter (step order, invented steps and tips too).
On Bedrock it keeps the big model's wording and order and enforces rules 1–7.

## Architecture

```mermaid
flowchart LR
    A[🎙️ Voice note<br/>record / upload] --> B[(Amazon S3)]
    B --> C[Amazon Transcribe<br/>hi-IN / en-IN auto-detect]
    A -. local mode .-> C2[Whisper on the laptop<br/>+ Devanagari → Hinglish]
    C --> D[Check & fix transcript<br/>human in the loop]
    C2 -.-> D
    D --> E[Strands Agent]
    E <--> F[Amazon Bedrock<br/>Claude Sonnet 4.6 → Nova 2 Lite]
    E -. local mode .-> F2[Ollama<br/>qwen3 on the laptop]
    E <--> G[[Tool: estimate_quantity<br/>kitchen table]]
    E --> K{{Kitchen check<br/>recipe vs the cook's words}}
    G -.-> K
    K --> H[Structured Recipe<br/>Pydantic]
    H --> I[Ask-the-cook loop] --> E
    H --> J[Ingredients · Steps · Andaaz decoder · PDF · WhatsApp]
    H --> M[(Amazon DynamoDB<br/>family cookbook + share link)]
    J --> L[Amazon Polly<br/>read all steps aloud]
```

| AWS piece | Why |
| --- | --- |
| **Amazon Transcribe** | Batch speech-to-text with **multi-language identification** (`hi-IN` + `en-IN` in the same sentence, i.e. Hinglish) and speaker labels (the cook vs. whoever is asking "kitna?"). |
| **Amazon S3** | Holds the voice note and Transcribe's output. |
| **Strands Agents** (open source) | The agent loop: model + tool use + structured output into a typed `Recipe`. |
| **Amazon Bedrock** | Runs the model. Tries Claude Sonnet 4.6 and falls back to Amazon Nova 2 Lite if an account hasn't enabled Claude yet. |
| **Amazon Polly** | Reads all the steps aloud (Kajal, neural, Indian English and Hindi), and generates a Hindi test voice note. |
| **CloudFormation, EC2** | One-click deploy; the server uses an IAM role (no keys). The live demo serves HTTPS from EC2 with Caddy; the template also sets up CloudFront, which our new account is still waiting on AWS to enable. |
| **S3 lifecycle** | Family voice notes are private and auto-deleted after 7 days. |
| **Amazon DynamoDB** | The family cookbook: each saved recipe (and the transcript, for the decoder) behind an unguessable share link. On-demand billing, encrypted, point-in-time recovery. The app's IAM role can only get, put and scan this one table. |

### The hard part: "thoda sa"

The organisers' brief named it: *lining up what she says with what she does, especially when "thoda sa"
comes with a gesture the microphone can't capture.* Our approach:

- **Don't let the model invent numbers.** `andaaz/measures.py` maps phrases (`thoda sa`, `chutki`, `ek mutthi`,
  `katori`, `swaad anusaar`, `do-teen`…) and ingredient types (spice, fat, sweetener, liquid, nuts…) to an
  estimate, a metric value, a confidence and a note. "Thoda sa" means ½ tsp of elaichi but 1–2 tbsp of ghee.
- **Always show it's an estimate**, next to the cook's original words.
- **Close the gap with the human who knows**: the agent asks the questions only the cook can answer, and the
  second pass replaces estimates with real amounts.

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
app.py                  Streamlit app, built like a phone app (voice note → check → recipe, cookbook, dark mode)
andaaz/transcribe.py    S3 upload + Amazon Transcribe job
andaaz/agent.py         Strands agent, estimate_quantity tool, Bedrock or Ollama model, refine loop
andaaz/measures.py      The "andaaz" table: vague phrase × ingredient type → estimate
andaaz/schema.py        Recipe / Ingredient / Step / Question (structured output)
andaaz/render.py        Recipe card HTML (header, ingredients, steps), Markdown + WhatsApp export
andaaz/speak.py         Amazon Polly read-aloud, with amounts spoken the way people say them
andaaz/audio.py         Reads any voice note (WhatsApp .opus, .m4a, .mp4…) and converts it for speech-to-text
andaaz/draft_lang.py    The no-AI draft in Hinglish (Roman) or Hindi (Devanagari)
andaaz/pdf.py           PDF recipe card with Hindi fonts
andaaz/share.py         WhatsApp and copy-link sharing
andaaz/app.css, dark.css  The phone-app look, and dark mode
andaaz/kitchen.py       The kitchen check: glossary, amounts by Hindi word order, recipe vs the cook's words, decoder
andaaz/cookbook.py      Family cookbook: DynamoDB (AWS) or a local folder, share links
andaaz/translit.py      Devanagari → Roman Hinglish for Whisper output
samples/                Four transcripts to try: gajar ka halwa, masala chai, til ke laddoo, sarson ka saag
andaaz/local_stt.py     Local mode: faster-whisper speech-to-text with a kitchen-word prompt
andaaz/browser_voice.py Local mode: read-aloud with the browser's speech engine
deploy/andaaz-se.yaml   CloudFormation: EC2 + IAM role + S3 + DynamoDB + CloudFront
scripts/make_sample_audio.py   Hindi test voice note with Amazon Polly
docs/                   AWS setup guide, demo script
```

## Tests

100 tests run on every push in about 6 seconds ([GitHub Actions](.github/workflows/tests.yml)). Many come from
real failures:
- the exact recipe a 1.7B model wrote for gajar ka halwa, and a real Whisper transcript with commas inside amounts;
- **a real family voice note** (an eggless cake, from a teammate's mother) as Amazon Transcribe heard it: an English
  ingredient list, the method in Hindi letters, and English kitchen words written in Hindi ("बेकिंग पाउडर", "ओवन");
- four dishes, an English-speaking cook, Devanagari speech, Bedrock's daily limit (the draft must come in seconds,
  not after minutes of retries), and the cookbook against a simulated DynamoDB (moto).

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

## Rough edges (honest)

- **Estimates are estimates.** The kitchen table is a careful starting point, not the cook's hand. That is why every
  estimate is labelled and the app asks her.
- **Small local models** (qwen3:1.7b on a 4 GB GPU) write plainer sentences and can't write Devanagari well;
  use English or Hinglish output there, or Bedrock.
- **Speech to text** still mishears some Hinglish words, so the transcript is always shown for checking first.
  Amazon Transcribe writes Hindi in Devanagari and English kitchen words in Hindi letters; we convert both to the
  Roman Hinglish a family types on WhatsApp ("चाय पत्ती" → "chai patti", "ओवन" → "oven", "11/2" → "1 1/2").
- **Without the AI** (Bedrock's daily limit on a new account), the kitchen-table draft keeps the cook's sentences as
  steps; in English mode each step gets a short English line built from the cook's own words, with them quoted below.
- **One cook per recording** works best. Someone asking "kitna?" is handled; a busy family kitchen isn't yet.
- No user accounts yet: a cookbook link is private only because it is unguessable. Anyone with the link can open it.

## What's next

- Line up video with the audio so a gesture ("itna") can be read from the frame.
- Family accounts (Amazon Cognito), so a cookbook is private to one family instead of link-based.
- Custom Transcribe vocabulary for kitchen words (kaddukas, tadka, mawa) to cut transcription errors further.
- Edit or delete a saved recipe, search and dish photos in the cookbook.
- Install to the home screen (PWA) and work offline in the kitchen.
- A proper domain behind CloudFront, plus usage limits and alerts so one busy day can't use up the Bedrock quota.

## License

MIT
