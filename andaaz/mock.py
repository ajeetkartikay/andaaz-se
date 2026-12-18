"""Canned results so the UI can be tried with ANDAAZ_MOCK=1 before AWS is set up.
Real runs never use this."""

from __future__ import annotations

from pathlib import Path

from . import measures
from .schema import Ingredient, Question, Recipe, Step

SAMPLE_TRANSCRIPT = (Path(__file__).resolve().parent.parent / "samples" / "gajar_halwa_transcript.txt").read_text(encoding="utf-8").strip()


def _est(phrase: str, ingredient: str, name: str, local: str) -> Ingredient:
    e = measures.estimate(phrase, ingredient)
    return Ingredient(name=name, local_name=local, quantity=e.quantity, original_phrase=phrase,
                      is_estimate=True, estimate_note=f"{e.metric}. {e.note}")


def mock_transcribe(*_a, **_k) -> dict:
    return {"text": SAMPLE_TRANSCRIPT, "language": "hi-IN", "job": "mock"}


def mock_recipe(*_a, answers: dict | None = None, **_k) -> tuple[Recipe, str]:
    sugar = (Ingredient(name="Sugar", local_name="cheeni", quantity="1 katori (~150 g)", original_phrase="andaaz se, ek katori",
                        is_estimate=False) if not answers else
             Ingredient(name="Sugar", local_name="cheeni", quantity="200 g", is_estimate=False))
    r = Recipe(
        title="Dadi ka Gajar ka Halwa",
        cook_name="Dadi",
        language_detected="Hinglish",
        servings="5-6 people",
        total_time="about 1 hr 15 min",
        winter_note="Red Delhi carrots only come in winter, and this is what dadi makes on the first cold night.",
        ingredients=[
            Ingredient(name="Red Delhi carrots", local_name="gajar", quantity="1 kg", is_estimate=False),
            Ingredient(name="Full cream milk", local_name="doodh", quantity="1 litre", is_estimate=False),
            sugar,
            _est("thoda sa", "ghee", "Ghee (to start)", "ghee"),
            Ingredient(name="Ghee (to finish)", local_name="ghee", quantity="2-3 tbsp", original_phrase="do teen bade chammach",
                       is_estimate=False),
            _est("chutki bhar", "elaichi", "Cardamom powder (or 4-5 pods, crushed)", "elaichi"),
            _est("ek mutthi", "kaju badam kishmish", "Cashews, almonds, raisins", "kaju badam kishmish"),
            _est("thoda sa", "mawa", "Khoya, optional", "mawa"),
        ],
        steps=[
            Step(number=1, instruction="Wash, peel and grate the carrots on the thick side of the grater.",
                 dadi_quote="moti wali side se kaddukas kar le"),
            Step(number=2, instruction="Heat a little ghee in a heavy kadhai. Add the carrots and sauté.", heat="medium",
                 time_hint="10-15 min", sensory_cue="Raw smell is gone, colour turns deeper and the carrots look glossy.",
                 dadi_quote="rang thoda gehra ho jaaye, chamakne lage"),
            Step(number=3, instruction="Pour in all the milk and keep stirring so it doesn't stick to the bottom.",
                 heat="medium", time_hint="30-40 min", sensory_cue="Milk has fully dried up.",
                 dadi_quote="chhodna nahi warna neeche lag jaayega"),
            Step(number=4, instruction="Add sugar. It will turn runny again; keep cooking until it dries.", heat="medium",
                 time_hint="10 min", sensory_cue="Mixture is thick again.", dadi_quote="ghabrana mat"),
            Step(number=5, instruction="Add the remaining ghee and the cardamom. Stir and roast.", heat="low",
                 time_hint="5-8 min", sensory_cue="Ghee starts leaving the sides of the kadhai.",
                 dadi_quote="jab ghee kinare chhodne lage, tab samajh le ban gaya"),
            Step(number=6, instruction="Mix in khoya if using, then top with the nuts and raisins. Serve hot.", heat="off",
                 unclear=not answers),
        ],
        dadi_tips=["Only red winter carrots give the real sweetness.", "Never leave it once the milk goes in.",
                   "Eat it hot, sitting in a razai on a cold night."],
        questions_for_cook=[] if answers else [
            Question(step_number=6, question="Dadi, mawa kitna daalna hai, aur kab? Ghee ke saath ya end mein?",
                     why="Khoya changes the texture; adding it at the wrong time can make it grainy."),
            Question(step_number=2, question="Dadi, kadhai kaunsi? Lohe ki ya non-stick?",
                     why="An iron kadhai darkens the halwa and needs more stirring."),
            Question(step_number=4, question="Ek katori cheeni se bahut meetha toh nahi hoga?",
                     why="Sweetness is the most common thing first-timers get wrong."),
        ],
        confidence="high" if answers else "medium",
    )
    return r, "mock (no AWS)"
