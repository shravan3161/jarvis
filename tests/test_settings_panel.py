"""The drawer with all settings: what it is told, and that each click reaches the part that has the setting. No window is opened."""
from __future__ import annotations

import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from helpers import wait_until
from jarvis.errors import ToolFailed
from jarvis.settingspanel import language_text, voice_state


def shown(j: Any, after: int = 0) -> dict[str, Any] | None:
    return next((e for e in reversed(j.events.all[after:]) if e["type"] == "settings"), None)


def until(j: Any, **values: Any) -> dict[str, Any]:
    wait_until(lambda: (now := shown(j)) is not None and all(now.get(name) == value for name, value in values.items()), 10)
    return shown(j)


def kept(j: Any) -> dict[str, Any]:
    return json.loads(j.paths.settings_file.read_text(encoding="utf-8"))


def opened(jarvis: Callable[..., Any], **options: Any) -> Any:
    j = jarvis(**options)
    j.app.open_settings()
    until(j, open=True, can_choose_model=True)
    return j


def test_it_shows_how_things_are_and_never_a_key(jarvis: Callable[..., Any]) -> None:
    j = opened(jarvis)
    now = until(j, elevenlabs="off")
    assert (now["claude"], now["whatsapp"], now["effort"], now["wake_threshold"]) == ("on", "unknown", "medium", 0.3)
    assert now["briefing"] and now["warnings"] and now["keep_talks"] and not now["starts_with_windows"] and now["facts"] == []
    assert not any(j.fake.key in json.dumps(event) for event in j.events.all)
    j.app.close_settings()
    assert shown(j) == {"type": "settings", "open": False}


def test_each_click_reaches_its_setting(jarvis: Callable[..., Any]) -> None:
    j = opened(jarvis)
    j.app.set_effort("high")
    j.app.set_briefing(False)
    j.app.set_warnings(False)
    j.app.set_wake_threshold(0.5)
    j.app.keep_talks(False)
    j.app.set_startup(True)
    until(j, effort="high", briefing=False, warnings=False, wake_threshold=0.5, keep_talks=False, starts_with_windows=True)
    wait_until(lambda: kept(j)["keep_talks"] is False, 5)
    assert [kept(j)[name] for name in ("effort", "morning_briefing", "warnings", "wake_threshold")] == ["high", False, False, 0.5]
    assert not j.app._herald.briefing and not j.app._herald.warnings and j.app._pc.starts_with_windows()


def test_the_effort_goes_to_claude_with_the_next_conversation(jarvis: Callable[..., Any]) -> None:
    j = jarvis()
    j.app.set_effort("low")
    j.ask("say hello")
    j.app.set_effort("max")
    j.ask("say hello")
    j.app.new_conversation()
    j.ask("say hello")
    assert [body["output_config"]["effort"] for body in j.bodies] == ["low", "low", "max"]


def test_a_fact_is_forgotten(jarvis: Callable[..., Any]) -> None:
    j = jarvis()
    fact = j.app._memory.add("The owner likes tea.")
    j.app.open_settings()
    until(j, facts=[{"id": fact.id, "text": "The owner likes tea."}])
    j.app.forget_fact(fact.id)
    until(j, facts=[])
    assert j.app._memory.facts() == []


def test_the_key_panel_can_be_left_only_with_a_key(jarvis: Callable[..., Any]) -> None:
    j = opened(jarvis)
    j.app.open_key_panel()
    assert j.events.all[j.events.until("key_panel", 0, open=True)]["can_close"] is True
    j.app.close_key_panel()
    j.events.until("key_panel", 0, open=False)
    assert shown(j)["open"], "the settings stay beneath it"

    without = jarvis("two", key=None)
    assert without.events.all[without.events.until("key_panel", 0, open=True)]["can_close"] is False
    without.app.close_key_panel()
    assert without.app._key_panel.is_open


def test_a_card_takes_the_settings_away(jarvis: Callable[..., Any]) -> None:
    j = opened(jarvis)
    j.app.open_key_panel()
    j.app._close_panels()
    assert not j.app._settings_panel.is_open and not j.app._key_panel.is_open


def test_whatsapp_is_only_connected_when_it_was_seen(jarvis: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:
    j = opened(jarvis)
    panel = j.app._settings_panel

    def not_scanned(token: Any) -> None:
        j.app.bus.emit({"type": "whatsapp", "signed_in": False})
        raise ToolFailed("Call this again.")

    monkeypatch.setattr(panel, "_sign_in", not_scanned)
    j.app.connect_whatsapp()
    now = until(j, whatsapp="off", message="WhatsApp isn't signed in yet. Press Connect again when you have your phone at hand.")
    assert "asked for your phone" in now["whatsapp_note"]
    monkeypatch.setattr(panel, "_sign_in", lambda token: j.app.bus.emit({"type": "whatsapp", "signed_in": True}))
    j.app.connect_whatsapp()
    until(j, whatsapp="on", message="")
    # A second click ends what the first one has begun.
    monkeypatch.setattr(panel, "_sign_in", lambda token: token.wait(30))
    j.app.connect_whatsapp()
    until(j, whatsapp="checking")
    j.app.connect_whatsapp()
    until(j, whatsapp="on")
    file = j.paths.data / "connections.json"
    wait_until(lambda: file.exists() and json.loads(file.read_text(encoding="utf-8"))["whatsapp"]["signed_in"] is True, 5)


@pytest.mark.parametrize("known, key, wanted, speaks, searches, state", [
    (False, False, True, False, False, "checking"), (True, False, True, False, False, "off"), (True, True, False, False, False, "idle"),
    (True, True, True, True, False, "on"), (True, True, True, False, True, "checking"), (True, True, True, False, False, "trouble"),
])
def test_the_states_of_elevenlabs(known: bool, key: bool, wanted: bool, speaks: bool, searches: bool, state: str) -> None:
    service: Any = SimpleNamespace(has_key=key, is_wanted=wanted, is_speaking_well=speaks, is_searching=searches)
    assert voice_state(service, known) == state


def test_the_languages_have_their_names() -> None:
    assert [language_text(choice) for choice in ("auto", "both", "hi", "en")] == [
        "Any language (Jarvis finds out)", "Hindi and English", "Hindi and English", "English only"]


GOOD = [("open_settings", ()), ("close_settings", ()), ("open_key_panel", ()), ("close_key_panel", ()), ("connect_whatsapp", ()), ("set_effort", ("xhigh",)),
        ("set_wake_threshold", (0.45,)), ("set_briefing", (True,)), ("set_warnings", (False,)), ("set_startup", (True,)), ("forget_fact", ("m1",))]
BAD = [("open_settings", (1,)), ("set_effort", ("huge",)), ("set_effort", (3,)), ("set_wake_threshold", (0.95,)), ("set_wake_threshold", (True,)),
       ("set_wake_threshold", (float("nan"),)), ("set_startup", (1,)), ("set_briefing", ("on",)), ("forget_fact", (None,)), ("forget_fact", ("x" * 65,))]


def test_the_page_may_call_these_and_nothing_else() -> None:
    from jarvis.ui.bridge import PageApi, make_post
    calls: list[tuple[Any, ...]] = []

    class Recorder:
        def __getattr__(self, name: str) -> Callable[..., None]:
            return lambda *given: calls.append((name, *given))

    page = PageApi(make_post(Recorder(), Recorder()))      # type: ignore[arg-type]
    for name, given in GOOD + BAD:
        getattr(page, name)(*given)
    assert calls == [(name, *given) for name, given in GOOD]
