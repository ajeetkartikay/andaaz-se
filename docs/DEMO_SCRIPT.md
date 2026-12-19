# Demo video script (target 2:50, hard limit 3:00)

Judges only see this video. Show **who it's for**, **that it works**, and **where AWS fits**.
Record the screen at 1080p with OBS or the Windows Game Bar (Win+G). Speak in English with a little Hindi; it's warm.

| Time | On screen | You say |
| --- | --- | --- |
| 0:00–0:20 | Real phone video: dadi/mummy at the stove, grating carrots. Her voice: "thoda sa ghee daal…" | "This is my dadi making gajar ka halwa, like every winter. Ask her how much ghee and she says *thoda sa*. Nothing is written down. When I'm in my hostel this winter, I can't make it." |
| 0:20–0:30 | Title card: **Andaaz Se** · "Her andaaz, now a recipe anyone can follow." | "So we built Andaaz Se." |
| 0:30–0:55 | App, step 1. Upload her WhatsApp voice note. Click *Listen*. Status shows "Uploading to Amazon S3… Amazon Transcribe is listening…" | "I upload her voice note. It goes to Amazon S3, and Amazon Transcribe writes it down. It figures out on its own that she's speaking Hindi mixed with English." |
| 0:55–1:10 | Step 2. Point at one wrong word, fix it. | "Hinglish is hard for any machine, so you check what it heard and fix it. You stay in control." |
| 1:10–1:50 | Click *Turn it into a recipe*. Recipe card appears. Point at an **estimate** badge and the line under it: 'she said "thoda sa" · 1–2 tbsp'. Scroll to a step with **Ready when: ghee leaves the sides**. | "Our agent, built with Strands Agents on Amazon Bedrock, writes the recipe. The hard part is *thoda sa*. We don't let the AI guess. It calls a tool that knows *thoda sa* elaichi is half a teaspoon, but *thoda sa* ghee is a tablespoon or two, and it always shows you it's an estimate, next to her own words. And it keeps her cues: it's ready when the ghee leaves the sides." |
| 1:50–2:00 | Click the **🔍 Andaaz decoder** tab: her words with "thoda sa", "ek katori", "dheemi aanch", "jab tak sunehra" highlighted and labelled. | "And you can see exactly where every number came from: each 'thoda sa' in her own words, decoded. The model writes the words; the numbers come from our kitchen table." |
| 2:00–2:20 | Scroll to **Ask dadi before you cook**. Cut to you on a phone call: "Dadi, mawa kab daalna hai?" Type her answer. Click *Update*. Estimate badge disappears, question gone, green "ready to cook". | "Some things only she knows. So the agent lists the questions a first-timer would get stuck on. I ask her, type her answer, and the recipe updates with her real amounts." |
| 2:20–2:35 | You in the kitchen, phone propped up in **Cook mode**. Tap *Read it aloud*: Polly says "Step 5... it's ready when the ghee leaves the sides." Then **📚 Save to the family cookbook** and paste the link into the family WhatsApp group. Flash the architecture diagram + the live https link. | "In the kitchen, Cook mode reads each step aloud with Amazon Polly, so my hands stay in the kadhai. It's live on AWS: S3, Transcribe, Strands Agents on Bedrock, Polly, behind CloudFront." |
| 2:35–2:50 | Back to the kitchen: you holding a bowl of halwa you made yourself. | "Every family has recipes that live only in someone's hands. This winter, write them down. Andaaz Se." |

## Tips

- Record dadi's real voice note **first** (tonight or Friday). Ask her to talk while she cooks; 2–4 minutes is plenty.
- Do one full run before recording and keep that result; if Bedrock is slow on camera, cut the wait in editing.
- Keep the browser zoomed to 110–125% so text is readable in the video.
- Add captions (English) for the Hindi parts. CapCut or Clipchamp auto-captions are fine.
- Don't spend more than 15 seconds on architecture; the story and the working app score more.

## If you're still in local mode when you record

Change the AWS line at 2:20–2:35 to: "The agent is built on Strands Agents, AWS's open-source agent SDK. It runs
entirely on my laptop with a local model, so dadi's voice never leaves the house. With one setting it moves to
Amazon Transcribe and Bedrock." Privacy is a real selling point for family recordings, so lean into it. Cut
the 1 to 3 minute local model wait in editing.
