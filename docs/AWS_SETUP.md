# AWS setup for Andaaz Se (for first-timers)

Total time: about 45 minutes. Do steps 1 to 5 **today**, because new accounts sometimes take a while
to activate, and the Claude model on Bedrock needs a one-time form.

Everything uses one region: **US East (N. Virginia), `us-east-1`**. It has every service we need.
Always check the region name in the top-right corner of the AWS console says *N. Virginia*.

---

## 0. Student verification (mandatory for the hackathon)

Go to AWS Builder Center from the Winter Hacks page and click **Verify you're a student**.
It's free, no card, two minutes. Your entry is checked against it, so don't skip it.

## 1. Create an AWS account

1. Go to <https://aws.amazon.com/free> and click **Create a free account**.
2. Choose the **Free plan**. New accounts get up to $200 in credits, which is far more than this project uses
   (a few voice notes and recipes cost a few rupees).
3. You'll need an email, a phone number, and a debit/credit card for verification.
4. Wait for the "account is ready" email (usually minutes, sometimes a few hours).

> Safety tip: in the console, search **Billing** → **Budgets** → **Create budget** → *Zero spend budget*.
> AWS will email you if anything starts costing money.

## 2. Install the tools on your laptop

- **Python 3.10 or newer**: <https://www.python.org/downloads/> (on Windows, tick "Add Python to PATH").
- **AWS CLI v2**: <https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html>
- **Git**: <https://git-scm.com/downloads>

Check: `python --version` and `aws --version` (needs 2.32 or newer for `aws login`).

## 3. Log in from your laptop

```bash
aws login --region us-east-1
```

A browser window opens; sign in with the same account you use for the console. That's it. The Python
code picks up these credentials automatically. (They refresh for up to 12 hours; run `aws login` again
next day.)

Check it worked:

```bash
aws sts get-caller-identity
```

You should see your account number.

<details><summary>If <code>aws login</code> doesn't work for you (older CLI, or you prefer keys)</summary>

1. Console → **IAM** → **Users** → **Create user** → name `andaaz-dev`.
2. **Attach policies directly**: `AmazonTranscribeFullAccess`, `AmazonBedrockFullAccess`,
   `AmazonS3FullAccess`, `AmazonPollyReadOnlyAccess`. (Fine for a hackathon dev user; don't reuse it for anything else.)
3. Open the user → **Security credentials** → **Create access key** → *Command Line Interface*.
4. Run `aws configure`, paste the key and secret, region `us-east-1`, output `json`.
5. Never commit these keys to GitHub. `.env` and `~/.aws` are not in the repo.
</details>

## 4. Make an S3 bucket (where the voice notes go)

Bucket names are global, so add your name:

```bash
aws s3 mb s3://andaaz-se-<yourname>-2026 --region us-east-1
```

Amazon Transcribe reads the audio from here and writes the transcript back here.

## 5. Turn on the AI model in Amazon Bedrock (do this early!)

The app tries **Claude Sonnet 4.6** first (best with Hinglish), and falls back to **Amazon Nova 2 Lite**
automatically, which needs no form at all.

1. Console → search **Amazon Bedrock** → make sure region is N. Virginia.
2. Left menu → **Model catalog** → search *Claude Sonnet 4.6* → open it in the **playground**.
3. The first time, it asks for **use case details** (Anthropic's first-time-use form). Fill it in:
   - Company name: your name or team name
   - Website: your GitHub profile or the project repo link
   - Use case: *"Student hackathon project: turning recorded Hindi cooking instructions into written recipes."*
4. Send "hello" in the playground. If it answers, you're done. If you get *Access denied*, wait a few
   minutes (sometimes it's pending and AWS emails you when ready). Meanwhile the app will use Nova.
5. Also open **Amazon Nova 2 Lite** in the playground once and send "hello", so it's enabled too.

## 6. Run the app

```bash
git clone https://github.com/<you>/andaaz-se.git
cd andaaz-se
python -m venv .venv
# Windows: .venv\Scripts\activate      Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

Open `.env` and set `ANDAAZ_BUCKET` to the bucket name from step 4. Then:

```bash
streamlit run app.py
```

It opens at <http://localhost:8501>.

**No AWS yet?** Set `ANDAAZ_MOCK=1` in `.env` to click through the whole app with a sample recipe.

## 7. Test with a sample voice note (no family needed yet)

```bash
python scripts/make_sample_audio.py
```

This uses **Amazon Polly** to read the sample Hinglish recipe aloud into `samples/gajar_halwa_sample.mp3`.
Upload it in the app. If you get a recipe back, your whole AWS setup works.

Then record the real thing: dadi, nani or mummy making gajar ka halwa, pinni, til ke laddoo or
sarson ka saag, talking while she cooks. A WhatsApp voice note is fine.

## Troubleshooting

| You see | Fix |
| --- | --- |
| `Unable to locate credentials` | Run `aws login` again (step 3). |
| `NoSuchBucket` / `AccessDenied` on S3 | Check `ANDAAZ_BUCKET` in `.env` matches step 4 exactly, and region is `us-east-1`. |
| `None of the Bedrock models are enabled` | Do step 5; wait 15 minutes after first use. |
| Transcript has wrong words | That's normal for Hinglish. Fix them in step 2 of the app before making the recipe. |

## Clean up after the hackathon

```bash
aws s3 rb s3://andaaz-se-<yourname>-2026 --force
```
