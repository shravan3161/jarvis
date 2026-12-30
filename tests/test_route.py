"""What a cheap model may answer when the owner has chosen "Auto", and that everything else stays with the chosen one."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from jarvis.brain.loop import _Request
from jarvis.brain.mind import quick_model
from jarvis.brain.route import LARGEST_TALK, is_small
from jarvis.modelchoice import ModelChoice
from jarvis.settings import Settings

OPUS = Settings().model


@pytest.mark.parametrize("text", [
    "hi", "Hello Jarvis!", "good morning, sir", "Hey Jarvis, how are you?", "thanks", "What's the capital of Peru?", "what is SGI?", "Who is the CEO of Infosys?",
    "how old is Sachin Tendulkar?", "Will it rain tomorrow?", "What time is it in Tokyo?", "India ki rajdhani kya hai?", "convert 50 dollars to rupees", "भारत की राजधानी क्या है?"])
def test_small(text: str) -> None:
    assert is_small(text)


@pytest.mark.parametrize("text", [
    "", "yes", "go ahead", "make me a website", "what is wrong with this code?", "What's the best laptop under 60000?", "who is Rahul and send him a message", "write an email",
    "What is the difference between TCP and UDP?", "research scooters", "what's on my screen?", "What is SGI? And make slides about it.", "why is the sky blue?", "open chrome",
    "what is the right dose of paracetamol?", "what is x\nwhat is y", "what is https://a.example/", "what is " + "x" * 200, "explain relativity"])
def test_not_small(text: str) -> None:
    assert not is_small(text)


def model_for(text: str, *, auto: bool = True, size: int = 0, asked: bool = False, works: bool = True, **request: Any) -> str:
    from jarvis.brain.loop import Brain
    brain = Brain.__new__(Brain)
    brain._choice, brain.main_model = ModelChoice(Settings(model_auto=auto), lambda changes: None), OPUS
    brain._may_be_quick, brain._answers_a_question = works, asked
    return brain._model_for(SimpleNamespace(size=size), _Request(text, False, False, **request))


def test_which_model_answers() -> None:
    assert model_for("what is SGI?") == quick_model() != OPUS
    assert model_for("what is SGI?", auto=False) == OPUS, "without Auto nothing changes"
    assert model_for("build me a website") == OPUS
    assert model_for("what is SGI?", size=LARGEST_TALK + 1) == OPUS
    assert model_for("what is SGI?", asked=True) == OPUS, "it may be the answer to a question about a bigger task"
    assert model_for("what is SGI?", attached=[object()]) == model_for("what is SGI?", goes_on=True) == model_for("what is SGI?", planned=object()) == OPUS
    assert model_for("what is SGI?", works=False) == OPUS
