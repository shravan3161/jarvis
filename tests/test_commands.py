"""Small commands that Jarvis carries out by itself, the few words that it says at once, and the sounds that it keeps for them."""
from __future__ import annotations

import wave
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fake_elevenlabs import FakeElevenLabs
from jarvis import commands
from jarvis.commands import SITES, command_in, first_words, lines_to_keep, one_of, the_only_one, without_sir
from jarvis.lines import AT_ONCE, GLADLY, Line
from jarvis.voice.shelf import Shelf
from jarvis.voice.text import speakable
from running import Jarvis
from talking import CALL, Talker

APPS = ["Google Chrome", "Calculator", "Notepad", "Visual Studio Code", "Settings", "File Explorer", "Word", "Spotify"]
NOW = datetime(2026, 12, 26, 17, 5)


def find(name: str) -> str | None:
    return the_only_one(name, [app for app in APPS if set(name.split()) <= set(app.lower().split())])


def wants(text: str, now: datetime = NOW) -> tuple[str, dict[str, Any]] | str | None:
    """The tool and what it is given, or the English line when that is the whole answer."""
    command = command_in(text, find, now)
    return None if not command else (command.tool, command.given) if command.tool else command.line.en


# ---------------------------------------------------------------------------------------------------------------------
# What is a small command
# ---------------------------------------------------------------------------------------------------------------------

def site(name: str) -> tuple[str, dict[str, Any]]:
    return "open_website", {"url": SITES[name].address}


YOUTUBE, WHATSAPP = site("youtube, you tube, यूट्यूब, यू ट्यूब, यूटयूब"), ("open_website", {"url": "https://web.whatsapp.com/"})
ORDERS: dict[str, Any] = {
    "Open YouTube.": YOUTUBE, "Can you open YouTube for me?": YOUTUBE, "Hey Jarvis, please open YouTube": YOUTUBE, "youtube khol do": YOUTUBE, "यूट्यूब खोलो।": YOUTUBE,
    "zara youtube kholo": YOUTUBE, "I want you to open YouTube, please.": YOUTUBE, "Jarvis, open WhatsApp": WHATSAPP, "व्हाट्सएप खोल दो": WHATSAPP, "go to gmail": ("open_website", {"url": "https://mail.google.com/"}),
    "Open the calculator app please": ("open_app", {"name": "Calculator"}), "कैलकुलेटर खोलो।": ("open_app", {"name": "Calculator"}), "launch chrome": ("open_app", {"name": "Google Chrome"}),
    "open visual studio code": ("open_app", {"name": "Visual Studio Code"}), "open spotify": ("open_app", {"name": "Spotify"}),
    "close chrome": ("close_app", {"name": "Google Chrome"}), "notepad band karo": ("close_app", {"name": "Notepad"}), "नोटपैड बंद कर दो": ("close_app", {"name": "Notepad"}),
    "Volume up": ("volume", {"action": "up", "percent": 10}), "Turn the volume up": ("volume", {"action": "up", "percent": 10}), "awaaz badhao": ("volume", {"action": "up", "percent": 10}),
    "आवाज़ कम करो": ("volume", {"action": "down", "percent": 10}), "Set the volume to 50%": ("volume", {"action": "set", "percent": 50}), "volume 30 kar do": ("volume", {"action": "set", "percent": 30}),
    "वॉल्यूम पचास करो": ("volume", {"action": "set", "percent": 50}), "increase the volume by 20": ("volume", {"action": "up", "percent": 20}), "Set volume to max": ("volume", {"action": "set", "percent": 100}),
    "volume zero": ("volume", {"action": "set", "percent": 0}), "mute": ("volume", {"action": "mute"}), "unmute the laptop": ("volume", {"action": "unmute"}), "turn it up": ("volume", {"action": "up", "percent": 10}),
    "brightness badhao": ("brightness", {"action": "up", "percent": 10}), "set brightness to 70 percent": ("brightness", {"action": "set", "percent": 70}),
    "next song": ("media_key", {"action": "next"}), "agla gaana chalao": ("media_key", {"action": "next"}), "गाना बंद करो": ("media_key", {"action": "play_pause"}), "pause the music": ("media_key", {"action": "play_pause"}),
    "pichla gaana lagao": ("media_key", {"action": "previous"}), "Lock the laptop.": ("lock_screen", {}), "screen lock kar do": ("lock_screen", {}),
    "What time is it?": "It's 5:05 PM.", "time kya hua hai": "It's 5:05 PM.", "कितने बजे हैं?": "It's 5:05 PM.", "aaj kya din hai": "It's Saturday, 26 December.", "What's the date today?": "It's Saturday, 26 December.",
}  # fmt: skip
# With more in them, with another meaning, or about something that isn't there, they are for Claude.
NOT_ORDERS = [
    "open chrome and play music", "open my project", "start the washing machine", "make a website like zomato", "stop", "bijli band karo", "play", "word", "volume", "the volume", "volume 300",
    "don't open youtube", "youtube mat kholo", "what should I do", "Rahul ko message bhej do", "tell me a joke", "open the file from yesterday", "open", "close", "kholo", "close everything",
    "what time is it in London", "why is the volume up", "turn the lights up", "open youtube and search for cats", "is youtube open", "lock the door", "next week", "open note", "close studio 54",
    "how do I open youtube", "set the volume to something nice", "mute the meeting", "", "।", "?", "open " + "very " * 40 + "long",
]  # fmt: skip


@pytest.mark.parametrize("text", ORDERS)
def test_what_is_understood(text: str) -> None:
    assert wants(text) == ORDERS[text]


@pytest.mark.parametrize("text", NOT_ORDERS)
def test_what_is_for_claude(text: str) -> None:
    assert wants(text) is None


def test_an_app_that_is_installed_comes_before_its_page() -> None:
    command = command_in("open whatsapp", lambda name: "WhatsApp", NOW)
    assert command and (command.tool, command.given) == ("open_app", {"name": "WhatsApp"})
    # But "google" is the page, although Google Chrome is there.
    assert wants("open google") == ("open_website", {"url": "https://www.google.com/"})


def test_an_app_without_a_window_is_not_called_open() -> None:
    command = command_in("open spotify", lambda name: "Spotify", NOW)
    assert command
    for result, is_true in (("Opened Spotify and brought it to the front.", True), ("Spotify was already open \u2014 brought it to the front.", True),
                            ("Started Spotify, but its window hasn't appeared yet.", False)):
        assert result.startswith(command.only_if) is is_true


def test_the_time_in_words() -> None:
    for hour, minute, english, hindi in ((0, 0, "It's 12 AM.", "ठीक 12 बजे हैं।"), (12, 30, "It's 12:30 PM.", "12 बजकर 30 मिनट हुए हैं।"), (9, 5, "It's 9:05 AM.", "9 बजकर 5 मिनट हुए हैं।")):
        command = command_in("what time is it", find, NOW.replace(hour=hour, minute=minute))
        assert command and command.line == Line(english, hindi)


def test_the_battery(monkeypatch: pytest.MonkeyPatch) -> None:
    for level, says in (((82, True), "The battery is at 82 percent, and it's charging."), ((41, False), "The battery is at 41 percent."), (None, None)):
        monkeypatch.setattr("jarvis.commands.status.battery", lambda level=level: level)
        assert wants("how much battery do I have") == wants("battery kitni hai") == wants("बैटरी कितनी है?") == says


def test_every_site_can_be_opened_without_a_question() -> None:
    from jarvis.safety.levels import Level
    from jarvis.safety.urls import judge_url
    assert {name: judge_url(place.address)[0].level for name, place in SITES.items() if judge_url(place.address)[0].level != Level.ALLOW} == {}


# ---------------------------------------------------------------------------------------------------------------------
# What is said at once
# ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "lines"), [
    ("Open my last project and run it", AT_ONCE), ("play something quiet", AT_ONCE), ("gaana chala do", AT_ONCE), ("गाना चला दो", AT_ONCE), ("bijli band karo", AT_ONCE),
    ("make a website like Zomato", GLADLY), ("Can you send Rahul a message?", GLADLY), ("Rahul ko message bhej do", GLADLY), ("एक वेबसाइट बना दो", GLADLY), ("please edit this video", GLADLY),
])  # fmt: skip
def test_an_order_is_confirmed(text: str, lines: tuple[Line, ...]) -> None:
    said = [first_words(text, turn) for turn in range(6)]
    assert said == [*lines, *lines], "each one in turn"


@pytest.mark.parametrize("text", ["What's the capital of France?", "tell me a joke", "what should I do", "mujhe ek kahani sunao", "how do I open a file", "open", "karo", "don't open it", "yes", "thank you",
                                  "yeh mat karo", "I opened the file", "Who made you?", "मौसम कैसा है?", "do you know Hindi", "what can you do", "", "aap kya kar rahe ho"])
def test_a_question_is_only_answered(text: str) -> None:
    assert first_words(text, 0) is None


def test_without_sir() -> None:
    for line in (*AT_ONCE, *GLADLY):
        plain = without_sir(line)
        assert "sir" not in plain.en and "सर" not in plain.hi and plain.en[-1] == "." and plain.hi[-1] == "।" and speakable(plain.hi) and " ," not in plain.hi
    assert one_of(AT_ONCE, 0, says_sir=False) == Line("Right away.", "जी, अभी।")


@pytest.mark.parametrize(("facts", "says_sir"), [
    ([], True), (["The owner likes tea."], True), (["The owner wants to be called Sam."], False), (["Call them boss."], False), (["Don't call the owner sir."], False),
    (["The owner wants to be addressed as sir."], True), (["The owner's name is Sam."], True),
])  # fmt: skip
def test_how_the_owner_wants_to_be_called(jarvis_at_once: Jarvis, facts: list[str], says_sir: bool) -> None:
    for fact in facts:
        jarvis_at_once.app._memory.add(fact)
    assert jarvis_at_once.app._says_sir() is says_sir


# ---------------------------------------------------------------------------------------------------------------------
# In the app
# ---------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def jarvis_at_once(jarvis: Callable[..., Jarvis]) -> Jarvis:
    j = jarvis(at_once=True)
    j.events.until("state", 0, 30, state="idle")
    j.events.wait(lambda: j.app._apps.named("notepad"), 20, "the list of the apps")
    return j


def notes_of(body: dict[str, Any]) -> str:
    """What stands above the owner's last words."""
    last = [message for message in body["messages"] if message["role"] == "user"][-1]
    return last["content"][0]["text"]


def test_typed_it_is_done_without_claude(jarvis_at_once: Jarvis) -> None:
    j = jarvis_at_once
    turn = j.finish(j.send("open youtube"))
    assert j.calls == [] and turn.shown == ["YouTube is open."] and turn.steps == [("Opening a web page", "done")] and turn.problems == []
    assert j.speaker.said == ["YouTube is open."]
    turn = j.finish(j.send("what time is it"))
    assert j.calls == [] and turn.shown[0].startswith("It's ") and turn.steps == []
    # Claude hears of both with the owner's next words, and only once.
    j.finish(j.send("say Well."))
    j.finish(j.send("say And now."))
    first, second = j.bodies
    assert 'Done by the app itself since your last reply: the owner said "open youtube", and it did open_website (www.youtube.com).' in notes_of(first)
    assert 'Answered by the app itself since your last reply: the owner said "what time is it", and it said "It\'s ' in notes_of(first)
    assert "by the app itself" not in notes_of(second) and second["messages"][: len(first["messages"])] == first["messages"], "the history only grows"


def test_spoken_a_few_words_come_first(jarvis_at_once: Jarvis) -> None:
    j = jarvis_at_once
    turn = j.finish(j.send("open youtube", spoken=True))
    assert j.calls == [] and turn.shown == ["YouTube is open."] and j.speaker.said == ["Right away, sir."], "the line stands only on the screen"
    j.finish(j.send("make a cake", spoken=True))
    assert j.speaker.said[1] in [line.en for line in GLADLY] and "Said aloud already: " + j.speaker.said[1] in notes_of(j.bodies[-1])
    j.finish(j.send("say No such line.", spoken=True))
    assert j.speaker.said[-1] == "No such line." and "Said aloud" not in notes_of(j.bodies[-1])


def test_what_goes_wrong_is_for_claude(jarvis_at_once: Jarvis, monkeypatch: pytest.MonkeyPatch) -> None:
    j = jarvis_at_once
    turn = j.finish(j.send("close calculator", spoken=True))
    [body] = j.bodies
    assert "The app has already tried this request by itself with close_app (Calculator). What came of it: \"No open window matches" in notes_of(body)
    assert "Said aloud already: Right away, sir." in notes_of(body) and turn.steps == [("Closing an app", "failed")] and "Calculator is closed." not in turn.shown
    # An app that asks to save something stays open, and that is no success either.
    monkeypatch.setattr("jarvis.tools.apps.CLOSING_SECONDS", 0.2)
    monkeypatch.setattr(j.app._pc, "close_window", lambda handle: None)
    turn = j.finish(j.send("close notepad"))
    assert "Notepad is closed." not in turn.shown and "Asked Notepad to close, but it is still open." in notes_of(j.bodies[-1])


def test_words_that_were_only_heard_as_english(jarvis_at_once: Jarvis) -> None:
    """Whisper makes English words of Hindi ones. A whole command is hardly made by chance, but the beginning of one may be."""
    j = jarvis_at_once
    for text, said in (("make a cake", "You said: make a cake"), ("open youtube", "Right away, sir.")):
        j.events.quiet(0.02)
        mark = len(j.events)
        j.app.send_text(text, True, english_only=True)
        j.finish(mark)
        assert j.speaker.said[-1] == said
    assert len(j.speaker.said) == 2 and len(j.calls) == 1


def test_a_stop_in_the_middle(jarvis_at_once: Jarvis, monkeypatch: pytest.MonkeyPatch) -> None:
    j = jarvis_at_once
    from jarvis.tools.registry import ToolBox
    real = ToolBox.run

    def run(self: ToolBox, call: dict[str, Any], token: Any) -> Any:
        j.app.stop_everything()
        return real(self, call, token)

    monkeypatch.setattr(ToolBox, "run", run)
    turn = j.finish(j.send("open youtube"))
    assert turn.hints == ["Stopped."] and turn.shown == [] and j.calls == []


# ---------------------------------------------------------------------------------------------------------------------
# The shelf
# ---------------------------------------------------------------------------------------------------------------------

def test_the_shelf(tmp_path: Path) -> None:
    sound = np.concatenate([np.zeros(5000, np.int16), np.full(3000, 9000, np.int16)])
    shelf = Shelf(tmp_path / "lines", ["Right away, sir."])
    assert shelf.is_for("Right away, sir.") and not shelf.is_for("Your PIN is 1234.") and shelf.get("a", "Right away, sir.") is None
    shelf.put("a", "Right away, sir.", sound)
    kept = shelf.get("a", "Right away, sir.")
    assert kept is not None and 3000 <= len(kept) <= 3300, "without the silence in front"
    again = Shelf(tmp_path / "lines", ["Right away, sir."])
    assert np.array_equal(again.get("a", "Right away, sir."), kept) and again.get("another voice", "Right away, sir.") is None
    shelf.put("a", "Silence", np.zeros(4000, np.int16))
    assert shelf.get("a", "Silence") is None and len(list((tmp_path / "lines").iterdir())) == 1


@pytest.mark.parametrize("damage", ["empty", "cut", "other rate", "folder"])
def test_the_shelf_is_damaged(tmp_path: Path, damage: str) -> None:
    folder = tmp_path / "lines"
    if damage == "folder":
        folder.write_text("in the way")
    shelf = Shelf(folder, ["Done."])
    shelf.put("a", "Done.", np.full(3000, 9000, np.int16))
    assert shelf.get("a", "Done.") is not None, "it still knows it"
    if damage != "folder":
        [file] = folder.iterdir()
        if damage == "other rate":
            with wave.open(str(file), "wb") as sound:
                sound.setparams((1, 2, 8000, 0, "NONE", ""))
                sound.writeframes(b"\1\2" * 500)
        else:
            file.write_bytes(b"" if damage == "empty" else file.read_bytes()[:20])
    assert Shelf(folder, ["Done."]).get("a", "Done.") is None


def test_only_fixed_lines_are_kept() -> None:
    lines = lines_to_keep()
    assert {"Right away, sir.", "Right away.", "One moment.", "एक मिनट।", "जी सर, अभी।"} <= set(lines) and not [line for line in lines if "{" in line or len(line) > 120]


def test_a_kept_line_costs_nothing(talker: Callable[..., Talker], eleven: FakeElevenLabs) -> None:
    j = talker(at_once=True).ready()
    j.events.wait(lambda: j.app._apps.named("notepad"), 20, "the list of the apps")
    for times in range(1, 5):
        j.events.quiet()
        mark = len(j.events)
        eleven.hears("Volume up.")
        j.hear(20, CALL, j.speech(12), 20)
        j.events.until("reply_text", mark, 20, text="Done.")
        eleven.wait(lambda times=times: len(eleven.of("speak")) >= min(times, 3))
        j.wait_until_silent()
        j.app.stop_everything()
        j.events.wait(lambda: j.state == "idle", 10, "silence")
        assert len(eleven.of("speak")) == min(times, 3), "three lines in turn, and then the first again"
    assert {request["body"]["text"] for request in eleven.of("speak")} == {line.en for line in AT_ONCE} and all("previous_text" not in r["body"] for r in eleven.of("speak"))
    assert len(list((j.paths.data / "lines").iterdir())) == 3 and j.calls == []


def test_the_table_is_ready_early() -> None:
    commands.prepare()
    assert commands._table.cache_info().currsize == 1
