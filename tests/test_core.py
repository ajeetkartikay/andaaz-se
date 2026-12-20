import json
import re

import pytest

from andaaz import measures, render
from andaaz.mock import mock_recipe
from andaaz.transcribe import media_format, parse_transcript


@pytest.mark.parametrize("phrase,ingredient,expected", [
    ("chutki bhar", "elaichi", "1/8 tsp"),
    ("thoda sa", "ghee", "1-2 tbsp"),
    ("thoda sa", "haldi", "1/2 tsp"),
    ("ek mutthi", "kaju badam kishmish", "1/4 cup"),
    ("ek katori", "doodh", "3/4 cup"),
    ("do teen", "elaichi", "2-3 pieces"),
    ("swaad anusaar", "namak", "start with 1/4 tsp"),
    ("bahut saara", "ghee", "1/2 cup"),
    ("ek glass", "paani", "1 cup"),
])
def test_estimates(phrase, ingredient, expected):
    assert measures.estimate(phrase, ingredient).quantity == expected


def test_category_prefers_longest_keyword():
    assert measures.categorize("kali mirch") == "spice"
    assert measures.categorize("gajar") == "produce"
    assert measures.categorize("something odd") == "other"


def test_unknown_phrase_is_low_confidence():
    e = measures.estimate("jitna mann kare utna", "xyz")
    assert e.confidence == "low"


def test_every_estimate_has_a_quantity():
    for _, key in measures.PHRASES:
        for cat in measures.CATEGORY_KEYWORDS:
            assert measures.estimate(key, cat).quantity  # no crash, something returned


def test_media_format():
    assert media_format("voice.opus") == "ogg"
    assert media_format("a.M4A") == "m4a"
    with pytest.raises(ValueError):
        media_format("a.txt")


def test_parse_transcript():
    data = {"results": {"transcripts": [{"transcript": "pehle gajar dho le"}]}}
    assert parse_transcript(data) == "pehle gajar dho le"


def test_render_mock_recipe():
    r, _ = mock_recipe()
    md = render.to_markdown(r)
    assert "# Gajar ka Halwa" in md and "estimate" in md and "Ready when" in md
    assert "Made with Andaaz Se" in render.to_whatsapp(r)
    r2, _ = mock_recipe(answers={"q": "a"})
    assert not r2.questions_for_cook


def test_agent_tool_and_model_fallback(monkeypatch):
    from andaaz import agent

    out = json.loads(agent.estimate_quantity("thoda sa", "ghee"))
    assert out["quantity"] == "1-2 tbsp"

    calls = []
    recipe, _ = mock_recipe()

    class FakeAgent:
        def __init__(self, model, **kw):
            self.model_id = model.config["model_id"]
            assert agent.estimate_quantity in kw["tools"]

        def __call__(self, prompt, structured_output_model):
            calls.append(self.model_id)
            if len(calls) == 1:
                raise Exception("AccessDeniedException: You don't have access to the model")

            class Res:
                structured_output = recipe
            return Res()

    monkeypatch.setattr(agent, "Agent", FakeAgent)
    monkeypatch.setattr(agent.settings, "model_ids", ["model-a", "model-b"])
    got, used = agent.make_recipe("pehle gajar dho le")
    assert used == "model-b" and calls == ["model-a", "model-b"] and got.title == recipe.title


def test_agent_does_not_swallow_real_errors(monkeypatch):
    from andaaz import agent

    class Boom:
        def __init__(self, *a, **k): ...
        def __call__(self, *a, **k): raise ValueError("bad transcript")

    monkeypatch.setattr(agent, "Agent", Boom)
    monkeypatch.setattr(agent.settings, "model_ids", ["m"])
    with pytest.raises(ValueError):
        agent.make_recipe("x")


def test_parse_transcript_with_two_speakers():
    data = {"results": {
        "transcripts": [{"transcript": "ghee daal kitna dadi thoda sa"}],
        "audio_segments": [
            {"transcript": "ghee daal", "speaker_label": "spk_0"},
            {"transcript": "kitna dadi?", "speaker_label": "spk_1"},
            {"transcript": "thoda sa,", "speaker_label": "spk_0"},
            {"transcript": "do chammach", "speaker_label": "spk_0"},
        ]}}
    assert parse_transcript(data) == "Speaker 1: ghee daal\nSpeaker 2: kitna dadi?\nSpeaker 1: thoda sa, do chammach"


def test_parse_transcript_single_speaker_is_plain():
    data = {"results": {"transcripts": [{"transcript": "ghee daal"}],
                        "audio_segments": [{"transcript": "ghee daal", "speaker_label": "spk_0"}]}}
    assert parse_transcript(data) == "ghee daal"


def test_card_document_is_escaped_html():
    r, _ = mock_recipe()
    r.title = "Halwa <script>"
    doc = render.card_document(r)
    assert doc.startswith("<!DOCTYPE html>") and "&lt;script&gt;" in doc and "<script>" not in doc


def test_output_language_reaches_prompt(monkeypatch):
    from andaaz import agent
    seen = {}
    monkeypatch.setattr(agent, "_run", lambda p, *a, **k: seen.setdefault("p", p) and (None, "m"))
    agent.make_recipe("x", output_language="hindi")
    assert "Devanagari" in seen["p"]


def test_step_script():
    from andaaz.speak import step_script
    assert step_script(2, "Add milk.", "Milk dries up") == "Step two. Add milk. It's ready when milk dries up."
    assert step_script(2, "Doodh daalo.", "doodh sookh jaaye", "hinglish") == "Step 2. Doodh daalo. Ready tab, jab: doodh sookh jaaye"


def test_english_recipes_are_read_in_english():
    """An English recipe read by a Hindi voice said "step ek": English text gets the English voice."""
    from andaaz.speak import step_script, voice_language
    assert voice_language("english") == "en-IN"
    assert voice_language("hinglish") == voice_language("hindi") == "hi-IN"
    assert step_script(1, "Sift the flour.", None).startswith("Step one.")
    assert step_script(25, "Serve.", None).startswith("Step 25.")
    from andaaz.browser_voice import speak_button_html
    assert '"en-IN"' in speak_button_html("Step one.", language="en-IN")


def test_find_phrases_and_hints():
    found = dict((k, p) for p, k in measures.find_phrases("do teen bade chammach ghee, thoda sa mawa"))
    assert found["bigspoon"] == "bade chammach" and found["little"] == "thoda sa" and found["few"] == "do teen"


def test_local_mode_uses_ollama_json_mode_and_checks_result(monkeypatch):
    from andaaz import agent
    recipe, _ = mock_recipe()
    monkeypatch.setattr(agent.settings, "mode", "local")
    monkeypatch.setattr(agent.settings, "local_llm", "ollama")
    monkeypatch.delenv("ANDAAZ_LOCAL_TOOLS", raising=False)
    prompts = []

    class FakeAgent:
        def __init__(self, model, **kw):
            assert type(model).__name__ == "OllamaModel"
            assert model.config["additional_args"] == {"think": False}
            assert kw.get("tools") is None  # small models: one JSON call, no tool loop

        def structured_output(self, model_cls, prompt):
            prompts.append(prompt)
            return recipe

    monkeypatch.setattr(agent, "Agent", FakeAgent)
    got, name = agent.make_recipe("Kadhai mein thoda sa ghee daal")
    assert got.ingredients and name.startswith("ollama/")
    assert "thoda sa" in prompts[0] and "1-2 tbsp" in prompts[0]  # kitchen amounts reached the model
    assert "ghee" in prompts[0] and "GLOSSARY" in prompts[0]


def test_local_mode_connection_error_is_friendly(monkeypatch):
    from andaaz import agent
    monkeypatch.setattr(agent.settings, "mode", "local")

    class Down:
        def __init__(self, *a, **k): ...
        def __call__(self, *a, **k): raise ConnectionError("Failed to connect to Ollama")
        def structured_output(self, *a, **k): raise ConnectionError("Failed to connect to Ollama")

    monkeypatch.setattr(agent, "Agent", Down)
    with pytest.raises(RuntimeError, match="Ollama"):
        agent.make_recipe("x")


def test_local_stt(monkeypatch):
    from andaaz import local_stt

    class Seg:
        def __init__(self, t): self.text = t

    class Info:
        language = "hi"

    class FakeWhisper:
        def transcribe(self, audio, **kw):
            assert kw["language"] == "hi" and "thoda sa" in kw["initial_prompt"]
            return iter([Seg(" pehle gajar "), Seg("dho le ")]), Info()

    monkeypatch.setattr(local_stt, "_model", lambda size, device="cpu": FakeWhisper())
    monkeypatch.setattr(local_stt, "decode_audio", lambda b: b)
    out = local_stt.transcribe_local(b"x", "a.ogg", "hindi")
    assert out["text"] == "pehle gajar dho le" and out["language"].startswith("hi")


def test_browser_voice_escapes_text():
    from andaaz.browser_voice import speak_button_html
    html_ = speak_button_html('Step 1. </script><b>"x"')
    assert html_.count("</script>") == 1 and "\\u003c/script>" in html_


# --- kitchen.py: checking a small local model's recipe against the transcript ---------------

from pathlib import Path  # noqa: E402

from andaaz import kitchen  # noqa: E402
from andaaz.schema import Ingredient, Question, Recipe, Step  # noqa: E402

TRANSCRIPT = (Path(__file__).parent.parent / "samples" / "gajar_halwa_transcript.txt").read_text()


def _sloppy_recipe() -> Recipe:
    """What qwen3:1.7b actually produced for the sample (trimmed): wrong names, a spoon as an
    ingredient, sugar before milk, made-up amounts and the same heat/time on every step."""
    I = Ingredient
    ings = [I(name="Gajar (red Delhi carrots)", quantity="1 kg", is_estimate=False),
            I(name="Ghee", quantity="1/2 cup", original_phrase="thoda sa ghee daal", is_estimate=True),
            I(name="Doodh (full cream)", quantity="1 litre", is_estimate=False),
            I(name="Cheeni", quantity="3/4 cup", original_phrase="andaaz se", is_estimate=True),
            I(name="Chamach", quantity="3 tbsp", original_phrase="bade chammach", is_estimate=True),
            I(name="Elaichi (cumin)", quantity="1 tsp", original_phrase="chutki bhar", is_estimate=True),
            I(name="Mawa (sweetener)", quantity="1/2 cup", original_phrase="thoda sa", is_estimate=True)]
    quotes = ["Kadhai mein thoda sa ghee daal, zyada nahi abhi.",
              "Gajar daal de aur medium aanch pe bhoon, das pandrah minute",
              "Phir cheeni daal, andaaz se, main toh ek katori daalti hoon.",
              "Ab bachha hua ghee daal, do teen bade chammach, aur elaichi, chutki bhar pisi hui, ya chaar paanch daane kut ke.",
              "Phir doodh daal, ek litre full cream doodh, poora."]
    texts = ["Add 1/2 cup of ghee.", "Add gajar and cook.", "Add 3/4 cup of cheeni (chickpea flour).",
             "Add 3 tbsp of chamach (oil) and 1 tsp of cumin (elaichi).", "Add milk."]
    steps = [Step(number=i + 1, instruction=t, heat="medium", time_hint="20-25 min",
                  sensory_cue="The mixture should be well combined.", dadi_quote=q)
             for i, (t, q) in enumerate(zip(texts, quotes))]
    return Recipe(title="Gajar ka Halwa", language_detected="Hinglish", servings="4", total_time="1 hr",
                  winter_note="Warm.", ingredients=ings, steps=steps, confidence="medium",
                  questions_for_cook=[Question(question="Dadi, 1/2 cup mawa kitna daala tha?", why="x")])


def test_amounts_come_from_her_words():
    am = kitchen.ingredient_amounts(TRANSCRIPT)
    assert am["cheeni"][0].phrase == "ek katori" and am["cheeni"][0].quantity.startswith("3/4 cup")
    assert am["elaichi"][0].quantity.startswith("1/8 tsp")
    assert [a.phrase for a in am["ghee"]] == ["thoda sa", "do teen bade chammach"]
    assert am["gajar"][0].exact and am["gajar"][0].quantity == "1 kg"


def test_clean_fixes_small_model_slips():
    r = kitchen.clean(_sloppy_recipe(), TRANSCRIPT, "english")
    names = [i.name.lower() for i in r.ingredients]
    assert not any("chamach" in n for n in names)                        # a spoon is not an ingredient
    assert any("cardamom" in n for n in names) and not any("cumin" in n for n in names)
    assert any("sugar" in n for n in names)
    sugar = next(i for i in r.ingredients if "sugar" in i.name.lower())
    assert sugar.quantity.startswith("3/4 cup") and sugar.original_phrase == "ek katori"
    ghee = next(i for i in r.ingredients if i.name.lower().startswith("ghee"))
    assert "+" in ghee.quantity                                          # added twice
    assert any("kaju" in (i.local_name or "") or "cashew" in i.name.lower() for i in r.ingredients)  # forgotten food added back
    quotes = [s.dadi_quote for s in r.steps]
    assert quotes.index("Phir doodh daal, ek litre full cream doodh, poora.") < quotes.index(
        "Phir cheeni daal, andaaz se, main toh ek katori daalti hoon.")  # milk before sugar, as she said
    assert r.steps[1].time_hint == "10-15 min" and r.steps[1].heat == "medium"   # she said both here
    assert r.steps[0].heat == "none" and r.steps[0].time_hint is None            # ...but not here
    assert not any("well combined" in (s.sensory_cue or "") for s in r.steps)    # generic cues dropped
    assert "darker" in (r.steps[1].sensory_cue or "")                            # her cue, from the next words
    txt = " ".join(s.instruction for s in r.steps)
    assert "chickpea" not in txt and "cumin" not in txt and "(oil)" not in txt
    assert "1-2 tbsp of ghee" in txt and "1/8 tsp" in txt
    assert "1/2 cup" not in r.questions_for_cook[0].question


def test_clean_keeps_answered_amounts_when_refining():
    r = _sloppy_recipe()
    r.ingredients[-1].quantity, r.ingredients[-1].is_estimate = "200 g", False   # dadi answered: 200 gram mawa
    out = kitchen.clean(r, TRANSCRIPT, "english", refine=True)
    mawa = next(i for i in out.ingredients if "mawa" in i.name.lower())
    assert mawa.quantity == "200 g" and not mawa.is_estimate


def test_spoken_time():
    assert kitchen.spoken_time("das pandrah minute") == "10-15 min"
    assert kitchen.spoken_time("aadha ghanta lagega") == "30 min"
    assert kitchen.spoken_time("chaar paanch daane kut ke") is None


def _second_run() -> Recipe:
    """qwen3:1.7b's second try (with the glossary): right order, but cues copied onto every step,
    English names, exact amounts marked as estimates, an invented step and meta tips."""
    I = Ingredient
    cue = "Ghee separates at the edges (kinare chhodne)."
    ings = [I(name="Carrots (red Delhi)", quantity="1 kg", is_estimate=True, estimate_note="Exact amount as per the transcript."),
            I(name="Ghee (clarified butter)", quantity="2 tbsp", original_phrase="thoda sa", is_estimate=True),
            I(name="Milk (full cream)", quantity="1 litre", is_estimate=True, estimate_note="Exact amount as per the transcript."),
            I(name="Cheeni (sugar)", quantity="1 cup", original_phrase="ek katori", is_estimate=True),
            I(name="Mawa (milk solids)", quantity="1/4 cup", original_phrase="thoda sa", is_estimate=True)]
    st = [("Peel and grate carrots (gajar) using kaddukas.", "Haan beta dekh, pehle gajar achhe se dho ke chheel le, ek kilo gajar le."),
          ("Add carrots (gajar) and roast them.", "Gajar daal de aur medium aanch pe bhoon, das pandrah minute, jab tak iska kaccha pan na chala jaaye aur rang thoda gehra ho jaaye, chamakne lage."),
          ("Add milk (doodh) and mix it well.", "Jab tak doodh sukh na jaaye, aadha ghanta lagega, kabhi zyada bhi."),
          ("Let the mixture rest for a few minutes.", None),
          ("Add cashews (kaju) and almonds (badam) and roast them.", "Jab ghee kinare chhodne lage na, tab samajh le ban gaya. Upar se ek mutthi kaju badam kishmish."),
          ("Add raisins (kishmish) and mix it well.", "Mawa ho toh thoda sa mawa bhi daal de, swaad aa jaata hai.")]
    steps = [Step(number=i + 1, instruction=t, sensory_cue=cue, dadi_quote=q) for i, (t, q) in enumerate(st)]
    return Recipe(title="Gajar ka Halwa", language_detected="Hinglish", servings="4", total_time="1 hr",
                  winter_note="Warm.", ingredients=ings, steps=steps, confidence="medium",
                  dadi_tips=["Use the exact amounts she mentioned for the ingredients.",
                             "Use lal wali Delhi gajar, sardi mein hi milti hai, wahi meethi hoti hai."],
                  questions_for_cook=[Question(question="Dadi, kya ghee ka quantity exact hai?", why="x")])


def test_clean_second_run():
    r = kitchen.clean(_second_run(), TRANSCRIPT, "hinglish")
    names = [i.name for i in r.ingredients]
    assert sum("arrot" in n or "Gajar" in n for n in names) == 1          # no duplicate carrots
    assert sum("ilk" in n and "solids" not in n or "Doodh" in n for n in names) == 1
    assert all(n.strip() and not n.startswith(" (") for n in names)
    carrots = next(i for i in r.ingredients if "arrot" in i.name)
    assert carrots.quantity == "1 kg" and not carrots.is_estimate and carrots.estimate_note is None
    assert not any("rest" in s.instruction for s in r.steps)                # invented step dropped
    cues = {s.dadi_quote[:12]: s.sensory_cue for s in r.steps}
    assert "kinare" not in (cues["Haan beta de"] or "") and cues["Haan beta de"] is None
    assert "raw smell" in cues["Gajar daal d"] and "darker" in cues["Gajar daal d"]
    assert "dried up" in cues["Jab tak dood"]
    assert "separates at the edges" in cues["Jab ghee kin"].lower()
    assert "mawa" in r.steps[-1].instruction.lower()                        # forgotten mawa mentioned
    assert r.dadi_tips == ["Use lal wali Delhi gajar, sardi mein hi milti hai, wahi meethi hoti hai."]
    assert r.questions_for_cook and "exact hai" not in r.questions_for_cook[0].question


# --- the checks are general, not tuned to gajar ka halwa -------------------------------------

def _sample(name: str) -> str:
    return (Path(__file__).parent.parent / "samples" / f"{name}_transcript.txt").read_text()


def _recipe(ings, steps) -> Recipe:
    return Recipe(title="x", language_detected="Hinglish", servings="2", total_time="10 min", winter_note="w",
                  ingredients=[Ingredient(**i) for i in ings],
                  steps=[Step(number=n + 1, **st) for n, st in enumerate(steps)], confidence="medium")


def test_general_masala_chai():
    t = _sample("masala_chai")
    sloppy = _recipe(
        [dict(name="Water", quantity="1 cup", is_estimate=True, original_phrase="cup"),
         dict(name="Chammach", quantity="2", is_estimate=True),
         dict(name="Sugar", quantity="to taste", is_estimate=True, original_phrase="swaad anusaar"),
         dict(name="Tea leaves", quantity="1 tsp", is_estimate=True)],
        [dict(instruction="Boil water.", heat="high", time_hint="5 min",
              dadi_quote="Patile mein do cup paani daal, tez aanch pe ubaal aane de."),
         dict(instruction="Add tea leaves and boil.", heat="medium", time_hint="5 min",
              dadi_quote="Do chammach chai patti daal aur do minute ubalne de, jab tak rang gehra na ho jaaye.")])
    r = kitchen.clean(sloppy, t, "english")
    q = {i.name.split(" (")[0].lower(): i for i in r.ingredients}
    assert q["water"].quantity.startswith("2 cups")                       # "do cup" is two cups
    assert q["sugar"].quantity.startswith("2 tbsp")                       # "main toh do chammach"
    assert not any("chammach" in n for n in q)
    assert {"milk", "green cardamom", "ginger"} <= set(q)                 # foods she said, added back
    assert r.steps[0].heat == "high" and r.steps[0].time_hint is None
    assert r.steps[1].heat == "none" and r.steps[1].time_hint == "2 min"
    assert "boil" in r.steps[0].sensory_cue and "darker" in r.steps[1].sensory_cue


def test_general_til_laddoo_negation_and_time():
    t = _sample("til_laddoo")
    assert "tel" in kitchen.negated(t)                                    # "bina tel ke" = without oil
    r = kitchen.clean(_recipe([dict(name="Til", quantity="500 g", is_estimate=False)],
                              [dict(instruction="Roast til.", dadi_quote="Kadhai mein bina tel ke dheemi aanch pe til bhoon, paanch saat minute, jab tak halka sunehra na ho jaaye aur khushboo na aane lage."),
                               dict(instruction="Make the jaggery syrup.", dadi_quote="Jab gud ki chaashni mein taar banne lage, tab til daal de aur ek mutthi moongphali bhi.")]),
                      t, "english")
    assert not any("oil" in i.name.lower() for i in r.ingredients)
    assert r.steps[0].heat == "low" and r.steps[0].time_hint == "5-7 min"
    assert "golden" in r.steps[0].sensory_cue and "fragrant" in r.steps[0].sensory_cue
    assert "thread" in r.steps[1].sensory_cue
    assert any("peanut" in i.name.lower() for i in r.ingredients)


def test_general_sarson_ka_saag():
    am = kitchen.ingredient_amounts(_sample("sarson_ka_saag"))
    assert am["hari mirch"][0].quantity == "2" and am["hari mirch"][0].exact
    assert am["makki ka aata"][0].quantity.startswith("2-3 tbsp")
    assert am["adrak"][0].phrase == am["lehsun"][0].phrase == "thoda sa"  # "adrak lehsun thoda sa"
    assert "makki ki roti" not in am
    assert kitchen.spoken_time("Teen chaar seeti aane de") == "3-4 whistles (pressure cooker)"


def test_general_english_cook():
    am = kitchen.ingredient_amounts("Add two cups of milk and a pinch of salt.")
    assert am["doodh"][0].quantity.startswith("2 cups") and am["namak"][0].quantity.startswith("1/8 tsp")


def test_scale_counts():
    assert measures.scale("3/4 cup", "~150 g", 2, 2) == ("1 1/2 cups", "~300 g")
    assert measures.count_of("do teen bade chammach") == (2, 3)


def test_repeated_steps_are_merged():
    """qwen3:1.7b's third try repeated part of a step as its own step (same words, shorter)."""
    q3 = "Gajar daal de aur medium aanch pe bhoon, das pandrah minute, jab tak iska kaccha pan na chala jaaye aur rang thoda gehra ho jaaye, chamakne lage."
    q9 = "Jab ghee kinare chhodne lage na, tab samajh le ban gaya. Upar se ek mutthi kaju badam kishmish. Mawa ho toh thoda sa mawa bhi daal de, swaad aa jaata hai."
    r = kitchen.clean(_recipe([], [
        dict(instruction="Add carrots and roast.", dadi_quote=q3),
        dict(instruction="Continue roasting until darker.", dadi_quote="Jab tak iska kaccha pan na chala jaaye aur rang thoda gehra ho jaaye, chamakne lage."),
        dict(instruction="Add cashews (kaju) and almonds (badam).", dadi_quote=q9),
        dict(instruction="Add mawa and let it dissolve.", dadi_quote="Mawa ho toh thoda sa mawa bhi daal de, swaad aa jaata hai.")]),
        TRANSCRIPT, "english")
    assert [s.dadi_quote for s in r.steps] == [q3, q9]
    assert "mawa" in r.steps[-1].instruction.lower()


def test_copied_example_values_are_replaced():
    """A small model copied the format's examples: a chai called 'Dadi ka Gajar ka Halwa', '1 hr 15 min'."""
    t = _sample("masala_chai")
    r = _recipe([], [dict(instruction="Boil water.", dadi_quote="Patile mein do cup paani daal, tez aanch pe ubaal aane de."),
                     dict(instruction="Add tea.", dadi_quote="Do chammach chai patti daal aur do minute ubalne de, jab tak rang gehra na ho jaaye.")])
    r.title, r.servings, r.total_time = "Dadi ka Gajar ka Halwa", "4-5 people", "1 hr 15 min"
    r.dadi_tips = ["Use a small pan for better control of heat.", "Use a glass for water, not an ingredient."]
    out = kitchen.clean(r, t, "english")
    assert out.title == "Chai" and "halwa" not in out.title.lower()
    assert out.total_time == "about 10 min" and "estimate" in out.servings
    assert out.dadi_tips == []
    assert kitchen._title_ok("Gajar ka Halwa", TRANSCRIPT)
    assert kitchen.clean(_sloppy_recipe(), TRANSCRIPT, "english").title in ("Gajar ka Halwa",)
    hindi = kitchen.clean(r, t, "hindi")
    assert "उबाल" in hindi.steps[0].sensory_cue


def test_step_amount_from_ingredient_list():
    t = _sample("masala_chai")
    r = _recipe([dict(name="Elaichi", quantity="2 tsp", is_estimate=True, original_phrase="do teen")],
                [dict(instruction="Add 2 tsp of green cardamom and 1 tsp of sugar to the pan.",
                      dadi_quote="Phir ek cup doodh daal.")])
    out = kitchen.clean(r, t, "english")
    assert "2-3 pieces of green cardamom" in out.steps[0].instruction
    assert "2 tbsp of sugar" in out.steps[0].instruction


def test_andaaz_decoder():
    spans = kitchen.decode(TRANSCRIPT)
    said = {TRANSCRIPT[s.start:s.end].lower(): s for s in spans}
    assert said["ek katori"].kind == "amount" and "sugar" in said["ek katori"].label
    assert said["das pandrah minute"].label == "10-15 min"
    assert said["ek mutthi"].label == "1/4 cup of kaju (cashews), badam (almonds), kishmish (raisins)"
    assert any(s.kind == "cue" for s in spans)
    html = render.decoder_html(TRANSCRIPT)
    assert "<mark" in html and 'class="dlist"' in html and "<sup>1</sup>" in html
    assert html.count('class="drow"') == len(spans)              # one quiet row per phrase she said
    assert "📏" not in html and "👀" not in html                    # no emoji confetti


def test_invented_foods_dropped_and_her_actions_kept():
    t = _sample("masala_chai")
    r = _recipe([], [dict(instruction="Add a little salt and cook until the milk reaches the desired consistency.",
                          dadi_quote="Ab dheemi aanch kar de aur ek do ubaal aane de, jab tak chai upar tak na aa jaaye."),
                     dict(instruction="Add a little ghee and cook until the mixture becomes fragrant.",
                          dadi_quote="Chhaan ke garam garam pila de, sardi mein isse achha kuch nahi."),
                     dict(instruction="Cook until the oil separates.", dadi_quote="Phir ek cup doodh daal.")])
    out = kitchen.clean(r, t, "english")
    by = {st.dadi_quote[:6]: st.instruction for st in out.steps}
    assert "salt" not in by["Ab dhe"].lower()
    assert by["Chhaan"] == "Strain it and serve hot."
    assert "oil separates" in by["Phir e"]                      # not an "add", so kept
    assert 'class="dcue"' in render.decoder_html(t)


def test_decode_audio_works_with_new_pyav():
    """PyAV 15+ broke faster-whisper's own decoder ('metadata_errors'); we decode ourselves."""
    pytest.importorskip("av")
    import io
    import wave

    import numpy as np
    from andaaz import local_stt
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes((np.sin(np.arange(48000) / 10) * 8000).astype("<i2").repeat(2).tobytes())
    audio = local_stt.decode_audio(buf.getvalue())
    assert audio.dtype == np.float32 and abs(len(audio) - 16000) < 400   # 1 s at 16 kHz, mono
    with pytest.raises(Exception):
        local_stt.decode_audio(b"not audio")


def test_whisper_cpu_default_and_gpu_fallback(monkeypatch):
    from andaaz import local_stt

    class Seg:
        def __init__(self, t): self.text = t

    class Info:
        language = "hi"

    used = []

    class Broken:  # what a GPU without CUDA 12 does: fails while reading the segments
        def transcribe(self, audio, **kw):
            def gen():
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
                yield
            return gen(), Info()

    class Ok:
        def transcribe(self, audio, **kw):
            return iter([Seg("thoda sa ghee")]), Info()

    def fake_model(size, device="cpu"):
        used.append(device)
        return Broken() if device == "cuda" else Ok()

    monkeypatch.setattr(local_stt, "_model", fake_model)
    monkeypatch.setattr(local_stt, "decode_audio", lambda b: b)
    monkeypatch.delenv("ANDAAZ_WHISPER_DEVICE", raising=False)
    assert local_stt.transcribe_local(b"x", "a.wav")["text"] == "thoda sa ghee" and used == ["cpu"]
    used.clear()
    monkeypatch.setenv("ANDAAZ_WHISPER_DEVICE", "cuda")
    assert local_stt.transcribe_local(b"x", "a.wav")["text"] == "thoda sa ghee" and used == ["cuda", "cpu"]


def test_devanagari_whisper_output_is_romanised_and_grounded():
    from andaaz.translit import has_devanagari, to_roman
    hi = "थोड़ा सा घी गरम करो, फिर एक कटोरी सूजी डालो, सुनहरा होने तक भूनो। चुटकी भर इलायची, दस पंद्रह मिनट।"
    roman = to_roman(hi)
    assert has_devanagari(hi) and not has_devanagari(roman)
    assert roman.startswith("thoda sa ghee garam karo") and "ek katori suji" in roman and "sunahra" in roman
    am = kitchen.ingredient_amounts(roman)
    assert am["ghee"][0].phrase == "thoda sa" and am["suji"][0].phrase == "ek katori"
    assert am["elaichi"][0].quantity.startswith("1/8 tsp")
    assert kitchen.spoken_time(roman) == "10-15 min"
    assert any(s.kind == "cue" and "golden" in s.label for s in kitchen.decode(roman))


WHISPER_SUJI = ("kadhai mein, thoda sa, ghee karam karu, feir ek katori, suji daalo aur dhimi aajpe bhoon ho, 10 min. "
                "jab tak sunahara na hozaay aur khusbu na na laghe. ab doo katori, paani aur aadhe katori, cheeni daalo, "
                "chelate raho jab tak gadha na hozaay, upa sa, chutki bhar, elaichi aur ek mutthi, kaju daalo.")


def test_real_whisper_output_with_commas_and_misspellings():
    """A real voice note through Whisper: commas inside amounts ('ek katori, suji') and spellings like
    'doo', 'aadhe', 'dhimi', 'sunahara', 'khusbu'."""
    am = {k: v[0] for k, v in kitchen.ingredient_amounts(WHISPER_SUJI).items()}
    assert am["ghee"].phrase == "thoda sa" and am["suji"].phrase == "ek katori"
    assert am["paani"].quantity.startswith("1 1/2 cups") and am["cheeni"].phrase == "aadhe katori"
    assert am["elaichi"].phrase == "chutki bhar" and am["kaju"].phrase == "ek mutthi"
    r = _recipe([dict(name="ghee", quantity="3/4 cup", is_estimate=True, original_phrase="ek katori"),
                 dict(name="Semolina (suji)", quantity="3/4 cup", is_estimate=True),
                 dict(name="Green cardamom (elaichi)", quantity="1/4 cup", is_estimate=True, original_phrase="ek mutthi")],
                [dict(instruction="Add suji.", dadi_quote="suji daalo aur dhimi aajpe bhoon ho"),
                 dict(instruction="Add 3/4 cup of water.", dadi_quote="paani aur aadhe katori, cheeni daalo")])
    r.title = "Kadhai Makhani"
    out = kitchen.clean(r, WHISPER_SUJI, "english")
    assert out.title == "Suji recipe"
    names = [i.name for i in out.ingredients]
    assert names[0] == "Ghee" and "Semolina" in names[1] and "(semolina)" not in names[1]
    assert names[-1].startswith("Water") or "Water" in names                      # her amount, so listed
    assert out.steps[0].heat == "low" and "golden" in out.steps[0].sensory_cue and "fragrant" in out.steps[0].sensory_cue
    assert "1 1/2 cups of water" in out.steps[1].instruction


def test_decoder_reads_her_words():
    w = ("Kadhai mein thoda sa ghee garam karo, phir ek katori suji daalo aur dheemi aanch pe bhoono, das minute, "
         "jab tak sunehra na ho jaaye. Ab do katori paani daalo, chlaate rao jab tak garah na ho jaaye.")
    said = {w[s.start:s.end].lower(): s for s in kitchen.decode(w)}
    assert said["thoda sa"].label == "1-2 tbsp of ghee"
    assert said["ek katori"].label == "3/4 cup of suji (semolina)"
    assert said["dheemi aanch"].kind == "heat" and said["dheemi aanch"].label == "low flame"
    assert said["garah"].label == "it thickens"


def test_bedrock_result_is_checked_too(monkeypatch):
    """AWS mode: the big model's recipe also gets amounts from the kitchen table (lighter check)."""
    from andaaz import agent
    monkeypatch.setattr(agent.settings, "mode", "aws")
    monkeypatch.setattr(agent.settings, "mock", False, raising=False)
    sloppy = _sloppy_recipe()

    class Result:
        structured_output = sloppy

    class FakeAgent:
        def __init__(self, *a, **k): ...
        def __call__(self, *a, **k): return Result()

    monkeypatch.setattr(agent, "BedrockModel", lambda **k: object())
    monkeypatch.setattr(agent, "Agent", FakeAgent)
    got, model_id = agent.make_recipe(TRANSCRIPT)
    sugar = next(i for i in got.ingredients if "sugar" in i.name.lower() or "cheeni" in i.name.lower())
    assert sugar.quantity.startswith("3/4 cup") and sugar.original_phrase == "ek katori"
    assert not any("chamach" in i.name.lower() for i in got.ingredients)
    assert [s.dadi_quote for s in got.steps][0] == sloppy.steps[0].dadi_quote   # big model's order kept


# --- family cookbook --------------------------------------------------------------------------

def test_cookbook_local_folder(tmp_path, monkeypatch):
    from andaaz import cookbook
    monkeypatch.setattr(cookbook, "LOCAL_DIR", tmp_path)
    monkeypatch.setattr(cookbook.settings, "table", "")
    r = _sloppy_recipe()
    rid = cookbook.save(r, TRANSCRIPT, "ollama/qwen3:1.7b")
    got = cookbook.get(rid)
    assert got.recipe.title == r.title and got.transcript == TRANSCRIPT and got.model == "ollama/qwen3:1.7b"
    assert cookbook.save(r, TRANSCRIPT, recipe_id=rid) == rid                  # update keeps the link
    assert [e.id for e in cookbook.recent()] == [rid]
    assert cookbook.get("../../etc/passwd") is None and cookbook.get("nope12") is None
    assert cookbook.share_url(rid, "https://x.cloudfront.net/") == f"https://x.cloudfront.net/?r={rid}"


def test_cookbook_dynamodb(monkeypatch):
    moto = pytest.importorskip("moto")
    import boto3
    from andaaz import cookbook
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with moto.mock_aws():
        boto3.client("dynamodb", region_name="us-east-1").create_table(
            TableName="cookbook", BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}])
        monkeypatch.setattr(cookbook.settings, "table", "cookbook")
        monkeypatch.setattr(cookbook.settings, "mode", "aws")
        monkeypatch.setattr(cookbook.settings, "region", "us-east-1")
        monkeypatch.setattr(cookbook.settings, "mock", False)
        assert cookbook.backend() == "dynamodb"
        a = cookbook.save(_sloppy_recipe(), TRANSCRIPT, "bedrock")
        b = cookbook.save(_recipe([], []), "chai", "bedrock")
        assert cookbook.get(a).recipe.ingredients and cookbook.get(b).transcript == "chai"
        assert {e.id for e in cookbook.recent()} == {a, b}
        assert cookbook.get(a).recipe.model_dump() == _sloppy_recipe().model_dump()


GULAB_JAMUN = (Path(__file__).parent / "data" / "gulab_jamun_whisper.txt")


def test_long_real_voice_note_gulab_jamun():
    """An 8-minute voice note through Whisper: amounts repeated in passing, comparisons ('chini se thoda kam'),
    quarter cups ('1 chawth hai cup'), teaspoons ('chhoti chammach'), and spellings like 'minuth', 'dhimi aaj'."""
    t = GULAB_JAMUN.read_text(encoding="utf-8")
    am = kitchen.ingredient_amounts(t)
    assert am["khoya"][0].quantity == "250 g" and am["khoya"][0].exact
    assert len(am["chini"]) <= 2 and am["chini"][0].quantity.startswith("3 cups")
    assert not any(a.phrase == "kam" for a in am["chini"])
    assert [a.quantity.split(" (")[0] for a in am["maida"]] == ["2 tbsp", "1/4 cup"]
    assert am["baking powder"][0].quantity.startswith("1 tsp")
    assert kitchen.spoken_time(t) == "10-12 min"
    assert any(s.kind == "heat" and s.label == "low flame" for s in kitchen.decode(t))


def test_whisper_hallucinations_dropped(monkeypatch):
    from andaaz import local_stt

    class Seg:
        def __init__(self, t, nsp=0.0, lp=-0.3, cr=1.2, end=0):
            self.text, self.no_speech_prob, self.avg_logprob, self.compression_ratio, self.end = t, nsp, lp, cr, end

    class Info:
        language = "hi"

    class W:
        def transcribe(self, audio, **kw):
            assert kw["condition_on_previous_text"] is False
            return iter([Seg("ek katori suji daalo"), Seg("ek katori suji daalo"),
                         Seg("Please subscribe and like and share"), Seg("haan haan haan haan", cr=3.1),
                         Seg("hmm", nsp=0.9, lp=-1.5), Seg("थोड़ा सा घी डालो")]), Info()

    monkeypatch.setattr(local_stt, "_model", lambda size, device="cpu": W())
    monkeypatch.setattr(local_stt, "decode_audio", lambda b: b)
    out = local_stt.transcribe_local(b"x", "a.mp3")["text"]
    assert out == "ek katori suji daalo thoda sa ghee daalo"


def test_long_note_is_focused_for_small_models():
    filler = "Aaj hum aapko ek bahut acchi cheez dikhane wale hain jo sabko pasand aati hai. " * 60
    t = filler + "Kadhai mein thoda sa ghee daal, phir ek katori suji daal aur dheemi aanch pe bhoon. " + filler
    out, trimmed = kitchen.focus(t, 600)
    assert trimmed and "ek katori suji" in out and len(out.split()) <= 600
    assert kitchen.focus("ek katori suji daalo.", 600) == ("ek katori suji daalo.", False)


def test_invented_recipe_is_rejected():
    """What a small model wrote when the transcript overflowed its memory: an oven recipe in English,
    'water: dog', the dish itself as an ingredient, and quotes she never said."""
    t = GULAB_JAMUN.read_text(encoding="utf-8")
    r = _recipe([dict(name="Water (paani)", quantity="dog", is_estimate=False),
                 dict(name="Gulab Jamun", quantity="4-6", is_estimate=True),
                 dict(name="Khoya", quantity="1/2 cup", is_estimate=True)],
                [dict(instruction="Place the balls on a baking sheet and bake at 350°F.",
                      dadi_quote="The balls are placed on a baking sheet and baked in the oven."),
                 dict(instruction="Add maida and mix.", dadi_quote="Hum isme daal denge 2 chammach maida.")])
    r.title = "Gulab Jamun Recipe"
    out = kitchen.clean(r, t, "english")
    names = [i.name.lower() for i in out.ingredients]
    assert not any("gulab jamun" in n for n in names)
    assert next(i for i in out.ingredients if "water" in i.name.lower()).quantity.startswith("2 cups")
    assert next(i for i in out.ingredients if "khoya" in i.name.lower()).quantity == "250 g"
    assert not any("bake" in s.instruction.lower() for s in out.steps)     # invented step gone
    assert out.steps[0].dadi_quote == "Hum isme daal denge 2 chammach maida."
    assert "lentils" not in " ".join(names)


def test_bedrock_not_enabled_gives_kitchen_table_draft(monkeypatch):
    """New AWS accounts can wait days for Bedrock: the live app still gives a true, labelled draft."""
    from andaaz import agent
    monkeypatch.setattr(agent.settings, "mode", "aws")
    monkeypatch.setattr(agent.settings, "mock", False, raising=False)

    class Blocked:
        def __init__(self, *a, **k): ...
        def __call__(self, *a, **k):
            raise RuntimeError("An error occurred (ValidationException) when calling the ConverseStream "
                               "operation: Operation not allowed")

    monkeypatch.setattr(agent, "BedrockModel", lambda **k: object())
    monkeypatch.setattr(agent, "Agent", Blocked)
    r, model = agent.make_recipe(_sample("masala_chai"))
    assert model == kitchen.DRAFT_MODEL and r.title == "Chai"
    water = next(i for i in r.ingredients if "water" in i.name.lower())
    assert water.quantity.startswith("2 cups")
    assert r.steps[0].heat == "high" and "boil" in r.steps[0].sensory_cue
    assert r.confidence == "low" and r.questions_for_cook


def test_dry_foods_in_grams_and_not_cooking():
    am = kitchen.ingredient_amounts("Do chammach cheeni aur ek cup maida daalo.")
    assert "g)" in am["cheeni"][0].quantity and "ml" not in am["cheeni"][0].quantity
    assert am["maida"][0].quantity.startswith("1 cup (~120 g)")
    r = kitchen.draft("Haan beta, kal cricket match dekhne chalenge, tum kab aa rahe ho?")
    assert r.title == "No recipe found" and not r.steps and r.questions_for_cook


def test_transcribe_devanagari_note_becomes_steps():
    """Amazon Transcribe (hi-IN) writes Hindi in Devanagari, with no commas: the real live-site note."""
    from andaaz.translit import to_roman
    t = ("पहले एक गिलास दूध गरम करो उसमें दो चम्मच चाय पत्ती डालो थोड़ा सा अदरक कूट के डालो "
         "जब रंग गहरा हो जाए तब चीनी डालो 5 मिनट उबालो।")
    text = kitchen.punctuate(to_roman(t))
    assert "chai patti" in text and "glass" in text and "।" not in text
    am = kitchen.ingredient_amounts(text)
    assert am["chai patti"][0].quantity.startswith("2 tsp") and len(am["doodh"]) == 1
    r = kitchen.draft(text)
    assert r.title == "Chai" and len(r.steps) == 5 and r.steps[-1].time_hint == "5 min"
    assert (r.steps[3].dadi_quote or r.steps[3].instruction).startswith("Jab rang")


def test_punctuate_only_long_cooking_lines():
    assert kitchen.punctuate("Ghee garam karo phir suji daalo.") == "Ghee garam karo phir suji daalo."
    chat = "Haan beta kal cricket match dekhne chalenge tum kab aa rahe ho ghar pe sab theek hai"
    assert kitchen.punctuate(chat) == chat
    out = kitchen.punctuate("Pehle kadhai mein do chammach ghee garam karo phir suji daalo aur dheemi aanch "
                            "pe bhuno jab tak khushboo na aaye phir doodh daalo aur chalate raho")
    assert out.count(".") == 2 and "bhuno jab tak khushboo na aaye." in out
    assert "phir se chalao" in kitchen.punctuate("thoda sa namak daalo aur phir se chalao jab tak gaadha na "
                                                 "ho jaye phir gas band kar do aur garam paroso")


def test_english_heavy_transcribe_note_eggless_cake():
    """A real family note (Amazon Transcribe en-IN + hi-IN): English ingredient list, Hindi method in Hindi letters,
    English kitchen words written in Hindi letters ("beking paudar", "owan", "tuthpik")."""
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_transcribe.txt").read_text(encoding="utf-8")
    text = kitchen.punctuate(to_roman(raw))
    assert "baking powder" in text and "oven" in text and "toothpick" in text and "thoda thoda" in text
    r = kitchen.draft(text)
    assert r.title == "Eggless Cake"
    q = {i.name: i.quantity for i in r.ingredients}
    assert q["Refined flour"] == "1 1/2 cup" and q["Baking soda"] == "1/4 tsp" and q["Milk"] == "1/2 cup"
    assert q["Milk powder"].startswith("1 cup") and q["Vanilla essence"] == "8 to 10 drops" and "Sugar" not in q
    assert not any(s.instruction.lower().startswith("ingredients") for s in r.steps)
    assert any("25 minute" in (s.dadi_quote or s.instruction) and s.time_hint == "25 min" for s in r.steps)
    assert len(r.steps) >= 7


def test_food_said_alone_and_inside_a_longer_name():
    assert kitchen.keys_in("1 cup milk powder aur 1/2 cup milk", kitchen.FOODS) == ["milk powder", "doodh"]
    assert kitchen.dish_in("cake tin mein dal kar bake karo, cake taiyar") == "cake"
    assert kitchen.dish_in("aaj arhar dal banayenge, dal ko dho lo") == "dal"


def test_throttled_bedrock_falls_back_fast(monkeypatch):
    """New accounts hit Bedrock's daily token limit: the draft must come in seconds, not after minutes of retries."""
    import time as _t
    from strands.models import BedrockModel
    from strands.types.exceptions import ModelThrottledException
    from andaaz import agent
    calls = []

    class Throttled(BedrockModel):
        async def stream(self, *a, **k):
            calls.append(1)
            raise ModelThrottledException("Too many tokens per day, please wait before trying again.")
            yield

    monkeypatch.setattr(agent, "BedrockModel", Throttled)
    monkeypatch.setattr(agent.settings, "mode", "aws")
    monkeypatch.setattr(agent, "_LIMITED", {})
    t = (Path(__file__).parent / "data" / "eggless_cake_transcribe.txt").read_text(encoding="utf-8")
    start = _t.time()
    recipe, model = agent._run("Recipe:\n" + t, t)
    assert model == kitchen.DRAFT_MODEL and recipe.title == "Eggless Cake"
    assert len(calls) == len(agent.settings.model_ids)  # one try per model, no retry loop
    assert _t.time() - start < 20
    agent._run("Recipe:\n" + t, t)
    assert len(calls) == len(agent.settings.model_ids)  # limited models are skipped for a while


def test_draft_is_fast():
    import time as _t
    t = (Path(__file__).parent / "data" / "gulab_jamun_whisper.txt").read_text(encoding="utf-8")
    start = _t.time()
    kitchen.draft(t)
    assert _t.time() - start < 1.5


def test_container_is_not_an_amount_and_powders_weigh():
    am = kitchen.ingredient_amounts("Ek katori suji daalo. Phir maida ek bowl men chhan len aur doodh katori mein nikaal lo.")
    assert [a.quantity for a in am["suji"]] == ["3/4 cup (~90 g)"]
    assert "maida" not in am and "doodh" not in am
    assert "g)" in kitchen.ingredient_amounts("ek chammach milk powder daalo")["milk powder"][0].quantity


def test_english_draft_steps_read_from_her_words():
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_transcribe.txt").read_text(encoding="utf-8")
    r = kitchen.draft(kitchen.punctuate(to_roman(raw)), "english")
    lines = [s.instruction for s in r.steps]
    assert lines[0] == "Sift 1 1/2 cup refined flour, 1/2 tsp baking powder and 1/4 tsp baking soda into a bowl."
    assert lines[1].startswith("Whisk about 1 cup powdered sugar, 1/2 cup milk") and "until fluffy" in lines[1]
    assert any("at 180°C for 25 min" in x and "preheated oven" in x for x in lines)
    assert any(x.startswith("If the toothpick comes out clean") and "5 min more" in x for x in lines)
    assert all(s.dadi_quote for s in r.steps if s.instruction != s.dadi_quote and s.instruction[:5] != "Phir ")
    assert {i.name for i in r.ingredients} >= {"Baking powder"} and "Butter" not in {i.name for i in r.ingredients}
    # she said "½ teaspoon"; Transcribe wrote "11/2/2"
    assert next(i.quantity for i in r.ingredients if i.name == "Baking powder") == "1/2 tsp"
    chai = kitchen.draft(kitchen.punctuate(to_roman("जब रंग गहरा हो जाए तब चीनी डालो।")), "english")
    assert chai.steps[0].instruction.startswith("When the colour turns")
    hinglish = kitchen.draft(kitchen.punctuate(to_roman(raw)), "hinglish")
    # Hinglish: a clean instruction in Roman letters, her own words kept right under it
    assert hinglish.steps[0].instruction == "1 1/2 cup maida, 1/2 tsp baking powder aur 1/4 tsp baking soda chhaan lo."
    assert hinglish.steps[0].dadi_quote.startswith("Pehle maida")


def test_every_english_draft_step_is_in_english():
    """In English mode no step should be left in Hinglish: her words go under the English line."""
    from andaaz.translit import to_roman
    hinglish = re.compile(r"\b(?:phir|daal(?:o|en|ein)?|karen|karo|milaen|men|mein|ko|aur|jab|tak|hai)\b", re.I)
    for name in ("eggless_cake_transcribe.txt", "gulab_jamun_whisper.txt"):
        raw = (Path(__file__).parent / "data" / name).read_text(encoding="utf-8")
        r = kitchen.draft(kitchen.punctuate(to_roman(raw)), "english")
        for s in r.steps:
            assert not hinglish.search(s.instruction), (name, s.instruction)
            assert s.dadi_quote, (name, s.instruction)
    for text in (TRANSCRIPT, _sample("masala_chai")):
        for s in kitchen.draft(text, "english").steps:
            assert not hinglish.search(s.instruction), s.instruction


def test_english_fallback_uses_only_what_she_named():
    assert kitchen._english_fallback("Phir thoda sa ghee aur gajar") == "Work with the ghee and carrots, as said below."
    assert kitchen._english_fallback("bas ho gaya") == "Carry on as said below."
    assert kitchen._english_fallback("bas", "Mix.") == "Mix, as said below."


def test_recipe_pdf_in_english_and_hindi():
    from andaaz.pdf import recipe_pdf
    r, _ = mock_recipe()
    pdf = recipe_pdf(r)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 5000
    r.title, r.steps[0].instruction = "गाजर का हलवा 🥕", "गाजर को धो कर कद्दूकस करें।"
    assert recipe_pdf(r)[:5] == b"%PDF-"                         # Hindi and emoji don't break it


def test_share_buttons_are_safe_and_one_tap():
    from andaaz.share import share_buttons_html, whatsapp_url
    html_ = share_buttons_html('Halwa </script><b>"x"', "https://example.org/?r=abc")
    assert "</script><b>" not in html_ and "Copy family link" in html_
    assert whatsapp_url("a b&c").startswith("https://wa.me/?text=a%20b%26c")
    assert "Copy recipe" in share_buttons_html("Halwa", None)


def test_typed_fractions_are_read_right():
    """"1½ cup" and "½ tsp" (typed or pasted) were read as 1 cup and 1 tsp."""
    assert kitchen.punctuate("1½ cup maida, ½ cup oil, ¼ tsp soda") == "1 1/2 cup maida, 1/2 cup oil, 1/4 tsp soda"
    assert kitchen.punctuate("11/2/2 teaspoon baking powder and 11/2 cup maida") == \
        "1/2 teaspoon baking powder and 1 1/2 cup maida"


def _cake(name):
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / name).read_text(encoding="utf-8")
    return kitchen.draft(kitchen.punctuate(to_roman(raw)), "english")


@pytest.mark.parametrize("name", ["eggless_cake_anu_said.txt", "eggless_cake_transcribe.txt"])
def test_no_sentence_of_hers_is_dropped(name):
    """What she said (Anu's own words for the recording) vs what the app made of it: every step is there."""
    r = _cake(name)
    q = {i.name: i.quantity for i in r.ingredients}
    assert q["Refined flour"] == "1 1/2 cup" and q["Cooking oil"] == "1/2 cup" and q["Baking powder"] == "1/2 tsp"
    lines = [s.instruction for s in r.steps]
    assert any("vanilla" in x.lower() for x in lines)                  # "uske sath vanilla essence bhi mila den"
    assert sum("toothpick comes out clean" in x for x in lines) == 1    # said once, shown once
    assert any("wet, bake 5 min more" in x for x in lines)
    assert any("preheated oven" in x and "180°C" in x for x in lines)
    assert lines[-1] == "It's ready."                                   # "aapka cake taiyar ho jayega"


# ---- v26: what the screen recording showed --------------------------------------------------
GAJAR = (Path(__file__).parent.parent / "samples" / "gajar_halwa_transcript.txt").read_text(encoding="utf-8")


def test_hinglish_and_hindi_really_differ():
    """Recipe in Hinglish = Hindi in English letters; हिंदी = Hindi in Hindi letters. Not her raw sentences."""
    from andaaz.translit import has_devanagari
    en, hg, hi = (kitchen.draft(GAJAR, x) for x in ("english", "hinglish", "hindi"))
    assert en.steps[0].instruction == "Wash and peel 1 kg carrots."
    assert hg.steps[0].instruction == "1 kg gajar dho lo aur chheel lo."
    assert hi.steps[0].instruction == "1 किलो गाजर धो लें और छील लें।"
    assert all(not has_devanagari(s.instruction) for s in hg.steps)
    assert all(not has_devanagari(s.sensory_cue or "x") for s in hg.steps)       # Hinglish 'ready when' too
    assert all(has_devanagari(s.instruction) for s in hi.steps)
    assert all(has_devanagari(i.name) for i in hi.ingredients) and "गाजर" in {i.name for i in hi.ingredients}
    assert has_devanagari(hi.title) and "Add" not in " ".join(s.instruction for s in hi.steps)
    assert all(s.dadi_quote for s in hg.steps[:-1])                               # her words stay under each step


def test_full_cream_doodh_is_milk_not_cream():
    for lang in ("english", "hinglish", "hindi"):
        r = kitchen.draft(GAJAR, lang)
        assert not any("cream" in i.name.lower() or "क्रीम" in i.name for i in r.ingredients)
        assert not any("cream" in s.instruction.lower() for s in r.steps)
    assert kitchen.food_keys("ek litre full cream doodh") == ["doodh"]
    assert "cream" in kitchen.food_keys("thodi si cream daal do")


def test_every_draft_step_is_something_to_do():
    """'Lal wali Delhi gajar, sardi mein hi milti hai' is a tip, not a step: it joins the step before it."""
    r = kitchen.draft(GAJAR, "english")
    lines = [s.instruction for s in r.steps]
    assert not any("as she says below" in x for x in lines), lines
    assert "Lal wali Delhi gajar" in r.steps[0].dadi_quote
    assert lines[1] == "Grate it on the coarse side."                              # no food named, still a step
    assert lines[3].startswith("Add and roast the carrots on medium heat for 10-15 min, until")   # "jab tak" = until
    stir = next(s for s in r.steps if s.instruction.startswith("Keep stirring"))
    assert "doesn't stick" in stir.instruction and stir.sensory_cue == "The liquid has dried up"
    assert "Roast again." in lines and "Top with about 1/4 cup cashews, about 1/4 cup almonds and about 1/4 cup raisins." in lines
    assert lines[-1] == "Serve hot."
    said = " ".join(s.dadi_quote or s.instruction for s in r.steps)
    for sentence in re.split(r"(?<=[.!?])\s+", GAJAR.strip()):                    # nothing she said is lost
        assert sentence[:25] in said, sentence


def test_card_hides_unknown_servings_and_stacks_amounts():
    from andaaz.render import LANG_HINT, card_html, to_whatsapp
    r = kitchen.draft(GAJAR, "english")
    html = card_html(r)
    assert "Serves ask her" not in html and "Serves ask her" not in to_whatsapp(r)
    assert "1-2 tbsp" in html and "<br>+ 3 to 4½ tbsp" in html                    # one amount per line
    assert "spoken in Hinglish" in html
    assert "English letters" in LANG_HINT["hinglish"] and "Hindi letters" in LANG_HINT["hindi"]


def test_typed_note_without_full_stops_and_ingredient_named_like_the_dish():
    t = ("Pehle ek glass doodh garam karo usme do chammach chai patti daalo thoda sa adrak kut ke daalo "
         "jab rang gahra ho jaye tab cheeni daalo 5 minute ubaalo")
    for lang in ("english", "hinglish"):
        r = kitchen.draft(t, lang)
        assert len(r.steps) == 5, lang
        assert any("chai patti" in (i.name + " " + (i.local_name or "")).lower() for i in r.ingredients), lang
    assert any("चाय" in i.name for i in kitchen.draft(t, "hindi").ingredients)


# ---- v27: her mom's WhatsApp note, and steps a first-time cook can follow --------------------
def _tone_wav(seconds=0.3):
    import io as _io
    import math
    import struct
    import wave
    buf = _io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 8))) for i in range(int(16000 * seconds))))
    return buf.getvalue()


def _encode(fmt: str, codec: str) -> bytes:
    import io as _io
    import av
    src = av.open(_io.BytesIO(_tone_wav()))
    out = _io.BytesIO()
    dst = av.open(out, mode="w", format=fmt)
    stream = dst.add_stream(codec, rate=16000 if codec != "aac" else 44100)
    for frame in src.decode(audio=0):
        frame.pts = None
        for p in stream.encode(frame):
            dst.mux(p)
    for p in stream.encode(None):
        dst.mux(p)
    dst.close()
    return out.getvalue()


def test_whatsapp_voice_notes_upload_from_a_phone():
    from andaaz.audio import prepare, sniff
    from andaaz.transcribe import media_format
    opus = _encode("ogg", "libopus")
    assert sniff(opus) == "ogg"
    data, name = prepare(opus, "PTT-20261220-WA0003.opus")             # WhatsApp's own name
    assert data == opus and media_format(name) == "ogg"
    assert prepare(opus, "voice note")[1].endswith(".ogg")              # saved from a share sheet, no extension
    aac = _encode("adts", "aac")                                        # forwarded audio, Transcribe can't read .aac
    assert sniff(aac) == "aac"
    data, name = prepare(aac, "audio.aac")
    assert name == "audio.wav" and data[:4] == b"RIFF"
    for bad in (b"", b"not audio at all, just text"):
        with pytest.raises(ValueError):
            prepare(bad, "x.txt")


def test_every_step_says_how_much_for_a_first_time_cook():
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_anu_said.txt").read_text(encoding="utf-8")
    cake = [s.instruction for s in kitchen.draft(kitchen.punctuate(to_roman(raw)), "english").steps]
    assert cake[0].startswith("Sift 1 1/2 cup refined flour, 1/2 tsp baking powder and 1/4 tsp baking soda")
    assert "1/2 cup milk" in cake[1]
    assert "Mix 8 to 10 drops vanilla essence." in cake
    gajar = [s.instruction for s in kitchen.draft(GAJAR, "english").steps]
    assert "Add about 1-2 tbsp ghee to the kadhai." in gajar                       # "thoda sa ghee" now...
    assert any(x.startswith("Add about 3 to 4 1/2 tbsp ghee") for x in gajar)    # ...the rest later
    assert "Add 1 litre milk." in gajar and "Add about 3/4 cup sugar." in gajar
    hi = [s.instruction for s in kitchen.draft(GAJAR, "hindi").steps]
    assert hi[0] == "1 किलो गाजर धो लें और छील लें।" and "लगभग 3/4 कप चीनी डालें।" in hi


def test_food_in_the_list_but_in_no_step_is_flagged():
    from andaaz.render import card_html
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_anu_said.txt").read_text(encoding="utf-8")
    r = kitchen.draft(kitchen.punctuate(to_roman(raw)), "english")
    assert r.questions_for_cook[0].question == "When does the cooking oil (1/2 cup) go in?"
    assert "⚠️ When does the cooking oil" in card_html(r)
    assert not any(q.why == kitchen.UNUSED_WHY for q in kitchen.draft(GAJAR, "english").questions_for_cook)


def test_english_step_says_what_her_words_say():
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_anu_said.txt").read_text(encoding="utf-8")
    lines = [s.instruction for s in kitchen.draft(kitchen.punctuate(to_roman(raw)), "english").steps]
    assert "If the batter is too thick, add and mix the milk, a little at a time." in lines   # "agar batter thik ho"
    assert "Gently fold the batter, until it flows smoothly off the spoon." in lines        # "phloi batter hone tak"
    assert "Pour the batter into the cake tin lined with butter paper." in lines


def test_real_grandmother_gulab_jamun_future_tense():
    """A real recording (Amazon Transcribe, checked against what she said): she speaks in the future tense
    ("daal denge", "bana lenge", "garam karenge"), says "khowa", "do-char elaichi", "agar sukha lage"."""
    t = (Path(__file__).parent / "data" / "gulab_jamun_transcribe.txt").read_text(encoding="utf-8")
    r = kitchen.draft(t, "english")
    names = {i.name: i.quantity for i in r.ingredients}
    assert "Khoya (milk solids)" in names and names["Green cardamom"] == "2-4"
    lines = [s.instruction for s in r.steps]
    assert len(lines) >= 9
    assert "If the dough feels dry, add about 1/4 cup milk." in lines
    assert any(x.startswith("Shape into") for x in lines)
    assert any("on low heat" in x for x in lines)
    assert any("reddish-brown" in x for x in lines)
    assert lines[-1] == "Add the gulab jamun to the syrup and let them soak."
    cues = {s.label for s in kitchen.decode(t)}
    assert "the liquid has dried up" not in cues  # "agar sukha lage" is a condition, not a ready-cue
    assert {"they turn reddish-brown", "the syrup is neither too thick nor too thin"} <= cues
    hi = kitchen.draft(t, "hinglish")
    assert hi.steps[-1].instruction.startswith("Gulab jamun ko chashni mein")


def test_cook_mode_can_read_each_step_by_itself():
    from andaaz.browser_voice import speak_button_html
    assert "if (true)" in speak_button_html("Step one.", autoplay=True)      # reads as soon as the step shows
    assert "if (false)" in speak_button_html("Step one.")                     # the button alone, as before
    app = (Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8")
    assert '"🔊 Read all steps aloud"' in app and "speak_all(scripts" in app and "autoplay=True" in app


def test_read_aloud_says_amounts_like_a_person():
    from andaaz.speak import step_script
    en = step_script(1, "Sift 1 1/2 cup refined flour, 1/2 tsp baking powder into a bowl. Bake at 180°C for 25 min.", None)
    assert "1 and a half cup" in en and "half a teaspoon" in en and "180 degrees" in en and "25 minutes" in en
    assert "/" not in en and "°" not in en
    hg = step_script(2, "1 1/2 cup maida aur 1/2 tsp baking powder, 1-2 tbsp ghee.", None, "hinglish")
    assert "dedh cup" in hg and "aadha chhota chammach" in hg and "1 se 2 bada chammach" in hg
    hi = step_script(3, "1 1/2 कप मैदा, 2 1/2 कप दूध, 180°C पर।", "पानी सूख जाए", "hindi")
    assert hi.startswith("स्टेप 3।") and "डेढ़ कप" in hi and "ढाई कप" in hi and "180 डिग्री" in hi
    assert "Taiyaar" not in hi and "तैयार तब, जब पानी सूख जाए" in hi                # all Devanagari for the Hindi voice


def test_her_words_only_when_asked_for():
    from andaaz.pdf import recipe_pdf
    from andaaz.render import card_html, to_markdown
    r = kitchen.draft(GAJAR, "english")
    said = r.steps[0].dadi_quote
    assert said and said not in card_html(r) and said in card_html(r, quotes=True)
    assert said not in to_markdown(r)
    assert recipe_pdf(r)[:4] == b"%PDF"
    app = (Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8")
    assert "Show the cook's own words" in app


def test_nobody_is_assumed_to_be_dadi():
    """Anyone can send a recipe: no 'Dadi' in titles, questions or labels the app writes itself."""
    from andaaz.render import card_html
    for lang in ("english", "hinglish", "hindi"):
        r = kitchen.draft(GAJAR, lang)
        text = r.title + " " + r.winter_note + " " + " ".join(q.question for q in r.questions_for_cook) + card_html(r)
        assert "dadi" not in text.lower() and "दादी" not in text and " she " not in text.lower(), lang
    assert kitchen.draft(GAJAR, "hindi").title == "गाजर की रेसिपी"
    llm = kitchen.draft(GAJAR, "english").model_copy(update={"title": "Dadi's Gajar ka Halwa"})
    assert kitchen.clean(llm, GAJAR, "english", strict=False).title == "Gajar ka Halwa"
    app = (Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8")
    assert "Dadi doesn't measure" not in app and "Ghar ki rasoi ka andaaz" in app and "Call dadi" not in app and "Try a sample" in app


def test_app_py_compiles():
    import ast
    ast.parse((Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8"))


def test_questions_name_the_food_plainly_in_the_recipe_language():
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_anu_said.txt").read_text(encoding="utf-8")
    q = {lang: [x.question for x in kitchen.draft(kitchen.punctuate(to_roman(raw)), lang).questions_for_cook]
         for lang in ("english", "hinglish", "hindi")}
    assert "Namak (1/8 tsp) kab daalna hai?" in q["hinglish"]                     # not "namak (salt) (1/8 tsp)"
    assert 'How much is "1 cup" of powdered sugar? In spoons or katoris?' in q["english"]
    assert "तेल (1/2 कप) कब डालना है?" in q["hindi"]
    assert any(x.startswith('पिसी चीनी "1 cup"') for x in q["hindi"])            # the whole name, not "पिसी"
    assert not any("matlab" in x for x in q["hindi"] + q["english"])


def test_devanagari_labels_have_room():
    css = (Path(__file__).parent.parent / "andaaz" / "app.css").read_text(encoding="utf-8")
    assert "line-height: 1.6 !important; overflow: visible !important" in css


def test_same_number_of_questions_in_every_language():
    from andaaz.translit import to_roman
    raw = (Path(__file__).parent / "data" / "eggless_cake_anu_said.txt").read_text(encoding="utf-8")
    for t in (kitchen.punctuate(to_roman(raw)), GAJAR):
        counts = {lang: len(kitchen.draft(t, lang).questions_for_cook) for lang in ("english", "hinglish", "hindi")}
        assert len(set(counts.values())) == 1 and max(counts.values()) <= kitchen.MAX_QUESTIONS, counts


def test_ingredients_and_steps_are_two_different_tabs():
    from andaaz.browser_voice import speak_button_html
    from andaaz.render import card_html, header_html, ingredients_html, steps_html
    r = kitchen.draft(GAJAR, "english")
    assert card_html(r) == header_html(r) + ingredients_html(r) + steps_html(r)
    assert "Wash and peel" not in ingredients_html(r) and "Ingredients" not in steps_html(r)
    page = speak_button_html(["Step one. Wash.", "Step two. Grate."], label="🔊 Read all steps aloud")
    assert "for (const text of texts)" in page and '"Step two. Grate."' in page        # read one after another
    app = (Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8")
    assert 'st.tabs(["Ingredients", "Steps",' in app and "Next step" not in app


def test_lagbhag_is_said_right():
    from andaaz.speak import step_script
    line = step_script(2, "Lagbhag 1 cup powder sugar aur ~30 g kaju.", None, "hinglish")
    assert "lagbhag" not in line.lower() and line.count("लगभग") == 2


def test_dark_mode_is_one_tap_in_the_bottom_bar():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    css = (root / "andaaz" / "dark.css").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")
    assert ".stApp" in css and "background" in css
    assert 'key="nav_dark"' in app and "DARK_CSS" in app and '"dark": False' in app


def test_cookbook_never_shows_the_same_recipe_twice(tmp_path, monkeypatch):
    import json as _json
    from andaaz import cookbook
    monkeypatch.setattr(cookbook, "LOCAL_DIR", tmp_path)
    monkeypatch.setattr(cookbook.settings, "table", "")
    r, _ = mock_recipe()
    a = cookbook.save(r, "same voice note")
    b = cookbook.save(r, "same voice note")          # Save again in a new visit: no second card
    assert a == b and len(list(tmp_path.glob("*.json"))) == 1
    # an old duplicate saved before this fix (different id, same title) shows once: the newest
    (tmp_path / "oldcopy1.json").write_text(_json.dumps({"id": "oldcopy1", "title": r.title.upper(), "created": 1}),
                                            encoding="utf-8")
    assert [e.id for e in cookbook.recent()] == [a]


def test_listening_is_one_quiet_spinner():
    from pathlib import Path
    app = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
    assert 'st.spinner("Listening to the voice note...")' in app
    assert "st.status(" not in app and "on_status=status.write" not in app


def test_logo_in_app_bar_and_browser_tab():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    app = (root / "app.py").read_text(encoding="utf-8")
    svg = (root / "andaaz" / "logo.svg").read_text(encoding="utf-8")
    assert "<text" not in svg and "<script" not in svg  # no words inside the icon: they sit beside it
    assert '<rect width="100" height="100" rx="24" fill="#b5400f"/>' in svg  # flat rust tile, the one Anu liked
    assert "polyline" in svg  # the recipe paper with its tick
    assert (root / "andaaz" / "logo.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert 'with_name("logo.png")' in app and "{LOGO_SVG}" in app
    assert '<div class="t">Andaaz Se</div><div class="s">Boli se, Recipe tak</div>' in app


def test_no_tech_footer_under_the_recipe():
    from pathlib import Path
    app = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
    assert "no AI model" not in app and 'class="made"' not in app


def test_save_turns_into_saved_without_a_corner_popup():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    app = (root / "app.py").read_text(encoding="utf-8")
    assert "on_click=_save" in app and "Saved to the family cookbook" not in app
    assert "stToastContainer" in (root / "andaaz" / "app.css").read_text(encoding="utf-8")


def test_unknown_time_is_not_shown_as_ask_her():
    from andaaz.render import header_html, to_markdown, to_whatsapp
    r, _ = mock_recipe()
    r.total_time = "ask her"
    for out in (header_html(r), to_markdown(r), to_whatsapp(r)):
        assert "ask her" not in out
    r.total_time = "about 40 min"
    assert "about 40 min" in header_html(r) and "about 40 min" in to_whatsapp(r)


def test_full_logo_in_readme_and_the_gradient_card_on_home():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    app = (root / "app.py").read_text(encoding="utf-8")
    assert "LOCKUP_SVG" not in app and '<div class="welcome">' in app  # the home card stays the warm gradient one
    assert "docs/images/andaaz-se-logo.png" in (root / "README.md").read_text(encoding="utf-8")
    assert (root / "docs" / "images" / "andaaz-se-logo.png").read_bytes()[:4] == b"\x89PNG"


def test_readme_is_up_to_date():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    md = (root / "README.md").read_text(encoding="utf-8")
    assert "Boli se, Recipe tak" in md and "Cook mode" not in md and "Ask dadi" not in md
    assert "docs/images/app-screens.png" in md and (root / "docs" / "images" / "app-screens.png").exists()


def test_powders_are_not_called_flour_and_maida_is_spelt_right():
    from andaaz import measures
    sugar = measures.estimate("1 cup", "Powdered sugar")
    milk = measures.estimate("1 cup", "Milk powder")
    assert "of powdered sugar" in sugar.note and "flour" not in sugar.note
    assert "of milk powder" in milk.note and "flour" not in milk.note
    assert "of flour" in measures.estimate("1 cup", "Refined flour (maida)").note
    raw = (Path(__file__).parent / "data" / "eggless_cake_transcribe.txt").read_text(encoding="utf-8")
    r = kitchen.draft(raw, "english")
    flour = next(i for i in r.ingredients if "flour" in i.name.lower())
    assert "meda" not in f"{flour.name} {flour.local_name or ''}".lower()
