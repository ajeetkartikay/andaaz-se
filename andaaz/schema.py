"""The shape of a recipe. The Strands agent must return exactly this (structured output)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Ingredient(BaseModel):
    name: str = Field(description="Ingredient name in simple English, with her word in brackets if helpful")
    local_name: str | None = Field(default=None, description="What the cook called it, e.g. 'gajar'")
    quantity: str = Field(description="Amount a first-timer can measure, e.g. '1 kg', '1/2 tsp', '2-3 pods'")
    original_phrase: str | None = Field(default=None, description="The cook's own words for the amount, e.g. 'thoda sa', 'ek mutthi'")
    is_estimate: bool = Field(description="True if the cook did not give an exact amount and this is our estimate")
    estimate_note: str | None = Field(default=None, description="Short note on how the estimate was made / how to adjust")


class Step(BaseModel):
    number: int
    instruction: str = Field(description="Clear, short instruction a first-timer can follow")
    heat: Literal["low", "medium", "high", "off", "none"] = Field(default="none", description="Flame level, if relevant")
    time_hint: str | None = Field(default=None, description="Time for this step if she said it or it is clearly implied, else null")
    sensory_cue: str | None = Field(default=None, description="How to know it is done: look, smell, sound, texture. Keep dadi's cue.")
    dadi_quote: str | None = Field(default=None, description="The cook's original words for this step, short, in her language")
    unclear: bool = Field(default=False, description="True if this step was ambiguous in the recording")


class Question(BaseModel):
    step_number: int | None = Field(default=None, description="Which step it is about, if any")
    question: str = Field(description="A simple question to ask the cook, in Hinglish, e.g. 'Dadi, doodh kitna daala tha?'")
    why: str = Field(description="Why it matters for a first-timer")


class Recipe(BaseModel):
    title: str = Field(description="Name of the dish she is cooking in THIS transcript (not an example)")
    cook_name: str | None = Field(default=None, description="Who is cooking if mentioned (Dadi, Nani, Mummy...)")
    language_detected: str = Field(description="e.g. 'Hinglish', 'Hindi', 'English'")
    servings: str = Field(description="How many people it serves, estimated from her amounts")
    total_time: str = Field(description="Total time, added up from her steps")
    winter_note: str = Field(description="One warm line on why this dish belongs to winter / the festive season")
    ingredients: list[Ingredient]
    steps: list[Step]
    dadi_tips: list[str] = Field(default_factory=list, description="Secrets and tips she mentions, kept in her voice")
    questions_for_cook: list[Question] = Field(default_factory=list, description="Gaps a first-timer would get stuck on")
    confidence: Literal["high", "medium", "low"] = Field(description="Overall confidence the recipe is complete")
