"""The recipe agent, built with Strands Agents (AWS open source) on Amazon Bedrock.

The agent reads a messy kitchen transcript and returns a structured `Recipe`.
For every vague amount ("thoda sa", "ek mutthi") it calls the `estimate_quantity`
tool, so numbers come from a fixed kitchen table rather than being made up.
"""

from __future__ import annotations

import json
import logging
import os
import time

from botocore.config import Config as BotoConfig

from strands import Agent, tool
from strands.models import BedrockModel

from . import kitchen, measures
from .config import settings
from .schema import Recipe

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are "Andaaz Se", a patient kitchen helper. You turn a grandparent's spoken,
rambling cooking commentary (Hindi, Hinglish or Indian English, transcribed by machine, so it has
mistakes) into a recipe a first-time cook can follow this winter.

Rules:
1. Keep her voice. Keep sensory cues exactly as she meant them ("jab tak ghee kinare chhod de",
   "carrots should look glossy and darker"). Put them in `sensory_cue`, and a short original quote in
   `dadi_quote` (in her language).
2. Amounts: if she gives an exact amount, use it (is_estimate=false). Her vague amounts (thoda sa, ek mutthi,
   chutki, katori, glass, chammach...) are already looked up in the kitchen table in the AMOUNTS list below:
   copy those, set is_estimate=true, keep her phrase in `original_phrase`. Call the `estimate_quantity`
   tool ONLY for a vague amount that is not in the AMOUNTS list.
   If she gives no amount at all for something, estimate sensibly from the rest of the recipe and mark it.
3. Steps: short, ordered, one action each. Add heat level and time when said or clearly implied.
4. Transcription errors: fix obvious ones silently (e.g. "gazar" -> gajar). If you can't tell what she
   meant, mark the step `unclear` and add a question.
5. questions_for_cook: 2-5 short, friendly questions in Hinglish that a grandchild could ask her to fill
   the gaps that would actually make a first-timer fail. Don't ask about things that are already clear.
6. Never invent ingredients she didn't mention, except water/salt where clearly implied; say so in a note.
7. The transcript may be in Devanagari, Roman Hindi, English or a mix. It may have "Speaker 1:/Speaker 2:"
   turns: usually one is the cook and the other is someone asking questions. Answers to those questions
   count as the cook's instructions; the questioner's own words do not.
8. If the recording is not about cooking at all, return a recipe titled "No recipe found" with no
   ingredients or steps, and one question explaining what to record instead.
"""

# Small laptop models follow short, concrete rules better than long ones.
LOCAL_SYSTEM_PROMPT = """You write down a grandmother's spoken cooking (Hindi/Hinglish, machine-transcribed) as a
recipe a first-time cook can follow. Return only the JSON asked for.

Rules:
1. Ingredients are only FOODS she mentions. Spoons, bowls, katori, mutthi, chammach, kadhai are NOT ingredients.
2. Use the GLOSSARY for what her words mean. Never guess a translation (elaichi is cardamom, cheeni is sugar).
3. Use the AMOUNTS list exactly. If a food has two amounts (added twice), write both, e.g. "1-2 tbsp + 3 tbsp later".
   Exact amounts (1 kg, 1 litre): is_estimate=false. Everything else: is_estimate=true, original_phrase = her words.
4. Steps: one step for each thing she does, in the SAME ORDER she says them. Do not move steps around.
   Put things she adds together (e.g. ghee and elaichi) in one step.
5. heat and time_hint ONLY if she said them in that step, else heat="none" and time_hint=null.
6. sensory_cue = how she says you know it is ready, in simple words (e.g. "ghee separates at the edges").
   If she gave no cue for a step, leave it null. Never write "well combined" or "smooth".
7. dadi_quote = her exact words for that step, copied from the transcript.
8. questions_for_cook: 2-4 short Hinglish questions about what is really missing, without numbers.
9. Do not add foods she did not say.
"""

OUTPUT_LANGUAGES = {
    "english": "Write the recipe in simple English, with Hindi ingredient names in brackets where helpful.",
    "hinglish": "Write the recipe in friendly Hinglish (Hindi in Roman letters mixed with English), the way a family WhatsApp message reads.",
    "hindi": "Write the recipe in simple Hindi using Devanagari script. Keep measurements like tsp/tbsp/ml/g in English.",
}


@tool
def estimate_quantity(phrase: str, ingredient: str) -> str:
    """Convert a cook's vague amount into a measurable estimate.

    Args:
        phrase: The cook's own words for the amount, e.g. "thoda sa", "ek mutthi", "chutki bhar", "ek katori".
        ingredient: The ingredient it refers to, e.g. "elaichi", "ghee", "kaju badam".

    Returns:
        JSON with quantity, metric, confidence and a note on how to adjust.
    """
    return json.dumps(measures.estimate(phrase, ingredient).to_dict(), ensure_ascii=False)


def _is_access_problem(err: Exception) -> bool:
    text = f"{type(err).__name__} {err}".lower()
    return any(s in text for s in (
        "accessdenied", "access denied", "not authorized", "use case", "model identifier is invalid",
        "resourcenotfound", "don't have access", "do not have access", "validationexception: the provided model",
        "on-demand throughput isn", "inference profile", "operation not allowed", "not allowed for this account",
        "account verification",
    ))


# A throttled Bedrock call must fail in about a second, not after the SDK's default 6 tries with
# 4-64 s pauses (~2 min per model): the family (or a judge) gets the kitchen-table draft at once instead.
_FAST_FAIL = BotoConfig(retries={"max_attempts": 1, "mode": "standard"}, connect_timeout=5, read_timeout=90)
LIMIT_PAUSE = int(os.getenv("ANDAAZ_LIMIT_PAUSE", "900"))  # seconds to skip a model after "too many tokens"
_LIMITED: dict[str, float] = {}


def _agent(model) -> Agent:
    kwargs = dict(model=model, system_prompt=SYSTEM_PROMPT, tools=[estimate_quantity], callback_handler=None)
    try:
        from strands.agent.agent import ModelRetryStrategy  # no SDK-level retry loop on throttling
        return Agent(**kwargs, retry_strategy=ModelRetryStrategy(max_attempts=1))
    except (ImportError, TypeError):
        try:
            return Agent(**kwargs, retry_strategy=None)
        except TypeError:  # older SDK without retry strategies
            return Agent(**kwargs)


def _is_limit(err: Exception) -> bool:
    """New AWS accounts start with a small daily Bedrock token quota: 'Too many tokens per day'."""
    text = f"{type(err).__name__} {err}".lower()
    return any(s in text for s in ("throttling", "too many tokens", "too many requests", "rate exceeded",
                                   "servicequotaexceeded", "quota"))


def _with_language(prompt: str, output_language: str) -> str:
    return prompt + "\n\n" + OUTPUT_LANGUAGES.get(output_language, OUTPUT_LANGUAGES["english"])


def _local_model():
    """A model that needs no AWS account (Strands Agents is AWS open source and runs anywhere)."""
    if settings.local_llm == "litellm":
        from strands.models.litellm import LiteLLMModel
        return LiteLLMModel(model_id=settings.litellm_model, params={"temperature": 0.2}), settings.litellm_model
    import os
    from strands.models.ollama import OllamaModel
    model = OllamaModel(host=settings.ollama_host, model_id=settings.ollama_model, temperature=0.2,
                        max_tokens=int(os.getenv("ANDAAZ_MAX_TOKENS", "3000")),
                        options={"num_ctx": int(os.getenv("ANDAAZ_OLLAMA_CTX", "8192"))},
                        additional_args={"think": False}, keep_alive="30m")
    return model, f"ollama/{settings.ollama_model}"


def _hints(prompt: str) -> str:
    """For small local models: the meaning of her kitchen words and every amount she gave, already looked
    up in the kitchen table (the same table the estimate_quantity tool uses), so the model copies numbers
    instead of inventing them."""
    out = ""
    if gl := kitchen.glossary_for(prompt):
        out += "\n\nGLOSSARY (what her words mean):\n" + gl
    if am := kitchen.amounts_hint(prompt):
        out += "\n\nAMOUNTS (from the kitchen table, use these):\n" + am
    return out


def _run_local(prompt: str, transcript: str = "", output_language: str = "english",
               refine: bool = False) -> tuple[Recipe, str]:
    import os
    model, name = _local_model()
    prompt = prompt + _hints(transcript or prompt)
    recipe: Recipe | None = None
    try:
        if os.getenv("ANDAAZ_LOCAL_TOOLS") == "1":  # tool-calling loop: slower, only for bigger local models
            agent = Agent(model=model, system_prompt=LOCAL_SYSTEM_PROMPT, tools=[estimate_quantity],
                          callback_handler=None)
            recipe = agent(prompt, structured_output_model=Recipe).structured_output
        if recipe is None:
            # One call, JSON constrained to the Recipe schema: fast and reliable on small models.
            recipe = Agent(model=model, system_prompt=LOCAL_SYSTEM_PROMPT,
                           callback_handler=None).structured_output(Recipe, prompt)
    except Exception as err:  # noqa: BLE001
        if "connect" in str(err).lower() or "connection" in type(err).__name__.lower():
            raise RuntimeError(f"Can't reach Ollama at {settings.ollama_host}. Is the Ollama app running? "
                               f"Then run: ollama pull {settings.ollama_model}") from err
        raise
    # Check the small model's work against her actual words (names, amounts, order, heat, time).
    return kitchen.clean(recipe, transcript, output_language, refine=refine) if transcript else recipe, name


def _run(prompt: str, transcript: str = "", output_language: str = "english",
         refine: bool = False) -> tuple[Recipe, str]:
    """Try each configured Bedrock model until one works. Returns (recipe, model_id)."""
    if settings.local:
        return _run_local(prompt, transcript, output_language, refine)
    last_err: Exception | None = None
    for model_id in settings.model_ids:
        if time.time() < _LIMITED.get(model_id, 0):
            log.warning("Model %s hit its limit recently; skipping it for now.", model_id)
            last_err = last_err or RuntimeError(f"{model_id} is over its daily limit")
            continue
        try:
            model = BedrockModel(model_id=model_id, region_name=settings.region, temperature=0.2,
                                 boto_client_config=_FAST_FAIL)
            agent = _agent(model)
            result = agent(prompt + _hints(prompt), structured_output_model=Recipe)
            recipe = result.structured_output
            # Same promise in both modes: the numbers come from the kitchen table, not the model.
            if transcript and recipe is not None:
                recipe = kitchen.clean(recipe, transcript, output_language, refine=refine, strict=False)
            return recipe, model_id
        except Exception as err:  # noqa: BLE001 - we want to fall back on model access errors
            if _is_limit(err):  # don't ask this model again for a while: every judge would wait for it
                _LIMITED[model_id] = time.time() + LIMIT_PAUSE
            if _is_access_problem(err) or _is_limit(err):
                log.warning("Model %s not available (%s); trying next.", model_id, err)
                last_err = err
                continue
            raise
    if transcript and os.getenv("ANDAAZ_DRAFT_FALLBACK", "1") == "1":
        # Bedrock not enabled for this account yet (new accounts wait for AWS verification):
        # still give the family something true to cook from, clearly labelled.
        log.warning("No Bedrock model available (%s); returning a kitchen-table draft.", last_err)
        return kitchen.draft(transcript, output_language), kitchen.DRAFT_MODEL
    raise RuntimeError(
        "None of the Bedrock models are enabled on this AWS account yet. "
        "See docs/AWS_SETUP.md step 5. Last error: " + str(last_err)
    )


def _for_model(transcript: str, max_words: int = 600) -> str:
    """Small laptop models have a small memory: give them the cooking sentences of a long note.
    (Bedrock models read everything.)"""
    if not settings.local:
        return transcript
    text, trimmed = kitchen.focus(transcript, max_words)
    return text + ("\n(Only the sentences about cooking from a long voice note are shown.)" if trimmed else "")


def make_recipe(transcript: str, output_language: str = "english") -> tuple[Recipe, str]:
    prompt = ("Here is the transcript of the voice note. Turn it into a recipe.\n\n"
              f"<transcript>\n{_for_model(transcript)}\n</transcript>")
    return _run(_with_language(prompt, output_language), transcript, output_language)


def refine_recipe(transcript: str, recipe: Recipe, answers: dict[str, str],
                  output_language: str = "english") -> tuple[Recipe, str]:
    """Second pass after the family answers the agent's questions (the read-back-and-confirm loop)."""
    qa = "\n".join(f"Q: {q}\nA: {a}" for q, a in answers.items() if a.strip())
    prompt = (
        "You already made this recipe from the transcript. The family asked the cook your questions and "
        "got these answers. Update the recipe: replace estimates with real amounts where answered "
        "(is_estimate=false), fix unclear steps, and drop questions that are now answered. "
        "Keep everything else the same.\n\n"
        f"<transcript>\n{_for_model(transcript, 350)}\n</transcript>\n\n"
        f"<current_recipe>\n{recipe.model_dump_json(indent=1)}\n</current_recipe>\n\n"
        f"<answers>\n{qa}\n</answers>"
    )
    return _run(_with_language(prompt, output_language), transcript, output_language, refine=True)
