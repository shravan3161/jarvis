"""Earlier conversations: how they are kept, found, carried on and deleted."""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from bench import Bench, real_bench
from helpers import wait_until
from jarvis.archive import Archive, Turn
from jarvis.brain.history import LONGEST_PAST, NOT_ANSWERED
from jarvis.talkspanel import DELETED, MOST_RECENT, NONE_YET, NOT_FOUND, TalksPanel, when_text
from running import Jarvis
from test_history import NOW, conversation, sent, text


class Clock:
    def __init__(self) -> None:
        self.time = datetime(2026, 12, 27, 14, 3)

    def __call__(self) -> datetime:
        return self.time


def say(archive: Archive, asked: str, *answered: str, end: str = "reply_close") -> None:
    archive.listen({"type": "user", "text": asked, "time": "14:03", "spoken": False})
    if answered:
        archive.listen({"type": "reply_open", "time": "14:04"})
        for n, part in enumerate(answered):
            if n:
                archive.listen({"type": "reply_break"})
            archive.listen({"type": "reply_text", "text": part})
        archive.listen({"type": end, "note": ""})


def new(archive: Archive, clock: Clock, minutes: int = 1) -> None:
    archive.listen({"type": "cleared"})
    clock.time += timedelta(minutes=minutes)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def archive(tmp_path: Path, clock: Clock) -> Archive:
    return Archive(tmp_path / "conversations", now=clock)


def test_what_is_kept(archive: Archive, clock: Clock, tmp_path: Path) -> None:
    say(archive, "Plan a trip\nto Goa", "Three days ", "in January.")
    talk_id = archive.current
    assert talk_id == "20261227-140300"
    new(archive, clock)
    assert archive.current == ""
    say(archive, "और दिल्ली?")
    again = Archive(tmp_path / "conversations", now=clock)
    talk = again.read(talk_id)
    assert talk and talk.turns == [Turn("owner", "Plan a trip\nto Goa", "14:03"), Turn("jarvis", "Three days\n\nin January.", "14:04")]
    found, in_all = again.find()
    assert [(f.title, f.about) for f in found] == [("और दिल्ली?", "और दिल्ली?"), ("Plan a trip to Goa", "Plan a trip to Goa Three days in January.")] and in_all == 2


def test_finding(archive: Archive, clock: Clock) -> None:
    for n in range(5):
        say(archive, f"number {n} " + "x" * 300, "The HOTEL is booked " + "y" * 300)
        new(archive, clock)
    assert archive.find("hotel NUMBER")[1] == 5 and archive.find("hotel nobody")[1] == 0
    found, in_all = archive.find("hotel", most=2)
    assert [f.title[:8] for f in found] == ["number 4", "number 3"] and in_all == 5
    assert "The HOTEL is booked" in found[0].about and found[0].about.startswith("…") and found[0].about.endswith("…")
    assert archive.find("", leave_out=found[0].id)[1] == 4


def test_two_in_the_same_second(archive: Archive) -> None:
    say(archive, "one")
    archive.listen({"type": "cleared"})
    say(archive, "two")
    assert archive.current == "20261227-140300-2" and archive.find()[1] == 2


def test_a_reply_that_was_taken_back(archive: Archive) -> None:
    say(archive, "fine", "yes")
    say(archive, "something refused", "secret", end="reply_drop")
    archive.forget_last()
    talk = archive.read(archive.current)
    assert talk and [turn.text for turn in talk.turns] == ["fine", "yes"]
    say(archive, "next", "ok")
    archive.listen({"type": "cleared"})
    say(archive, "only refused")
    archive.forget_last()
    assert archive.find()[1] == 1, "nothing is left of a conversation in which nothing was said"


def test_words_that_come_while_a_reply_still_ends(archive: Archive) -> None:
    archive.listen({"type": "user", "text": "one", "time": "1", "spoken": True})
    archive.listen({"type": "reply_open", "time": "1"})
    archive.listen({"type": "user", "text": "two", "time": "1", "spoken": True})
    archive.listen({"type": "reply_text", "text": "late"})
    archive.listen({"type": "reply_close", "note": "Stopped"})
    talk = archive.read(archive.current)
    assert talk and [turn.text for turn in talk.turns] == ["one", "late", "two"]


def test_switched_off(archive: Archive) -> None:
    archive.is_on = False
    say(archive, "private", "yes")
    assert archive.find() == ([], 0)


def test_deleting(archive: Archive, tmp_path: Path) -> None:
    jobs: list[Callable[[], None]] = []
    archive._later = jobs.append
    say(archive, "one", "yes")
    jobs.pop(0)()
    talk_id = archive.current
    assert archive.delete(talk_id, lambda path: path.unlink())
    for job in jobs:
        job()                       # was still waiting when it was deleted
    assert archive.find() == ([], 0) and archive.current == ""
    assert not archive.delete(talk_id, lambda path: path.unlink())
    say(archive, "two")
    assert archive.current != talk_id


def test_one_that_came_back_from_the_recycle_bin_goes_on(archive: Archive, tmp_path: Path) -> None:
    say(archive, "one", "yes")
    talk_id, bin_ = archive.current, tmp_path / "bin.json"
    assert archive.delete(talk_id, lambda path: path.rename(bin_) and None)
    bin_.rename(tmp_path / "conversations" / f"{talk_id}.json")
    archive.listen({"type": "recalled", "id": talk_id})
    say(archive, "two")
    talk = archive.read(talk_id)
    assert talk and [turn.text for turn in talk.turns][:3] == ["one", "yes", "two"]


def test_deleting_that_fails(archive: Archive) -> None:
    say(archive, "one", "yes")

    def refuse(path: Path) -> None:
        raise PermissionError

    with pytest.raises(PermissionError):
        archive.delete(archive.current, refuse)
    say(archive, "two")
    talk = archive.read(archive.current)
    assert talk and len(talk.turns) == 3


def test_files_that_are_something_else(archive: Archive, tmp_path: Path) -> None:
    say(archive, "good", "yes")
    folder = tmp_path / "conversations"
    outside = tmp_path / "20261227-140301.json"
    outside.write_text("{}")
    for name, content in (("20260101-000000", "{"), ("20260101-000001", '{"format": 1, "turns": []}'), ("notes", "[]"), ("20260101-000002", "\xff")):
        (folder / f"{name}.json").write_text(content, encoding="latin-1")
    assert [f.title for f in archive.find()[0]] == ["good"]
    for odd in ("../20261227-140301", "notes", "", "20260101-000000", "20260101-000009", "..\\x"):
        assert archive.read(odd) is None


def test_saving_fails(archive: Archive, tmp_path: Path) -> None:
    said: list[str] = []
    archive.on_save_error = said.append
    (tmp_path / "conversations").write_text("a file in its place")
    say(archive, "one")
    assert len(said) == 1


# What Claude gets

def test_going_on_with_one() -> None:
    talk = conversation()
    talk.recall([(True, "Plan a trip"), (False, "To Goa."), (False, "Or Delhi."), (True, "Hm"), (True, "Goa then")], "Yesterday, 14:03")
    assert not talk.is_alone
    talk.start_request("How long?", False, NOW)
    messages = sent(talk)["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"] * 3 + ["user"]
    assert "from Yesterday, 14:03, and goes on" in messages[0]["content"][0]["text"] and messages[0]["content"][1] == text("Plan a trip")
    assert [b["text"] for b in messages[1]["content"]] == ["To Goa.", "\n\nOr Delhi."]
    assert messages[3]["content"] == messages[5]["content"] == [text(NOT_ANSWERED)]
    talk.remove_request([])
    assert sent(talk)["messages"][:6] == messages[:6] and not talk.without_extras().is_alone


def test_a_very_long_one() -> None:
    talk = conversation()
    talk.recall([(True, "a" * 1000), (False, "b" * LONGEST_PAST), (True, "c"), (False, "d")], "x")
    assert [b["text"] for m in talk.messages for b in m["content"]][1:] == ["c", "d"]
    empty = conversation()
    empty.recall([(False, "only Jarvis")], "x")
    assert empty.messages == [] and empty.is_alone


# The panel

def test_the_panel(archive: Archive, clock: Clock) -> None:
    say(archive, "trip to Goa", "yes")
    new(archive, clock, 60 * 24)
    events: list[dict[str, Any]] = []
    panel = TalksPanel(archive, events.append, lambda job: job(), lambda path: path.unlink(), clock)
    panel.find("goa")
    assert events == [], "nothing is shown while it is closed"
    say(archive, "now", "yes")
    panel.open()
    assert [(i["title"], i["when"], i["about"]) for i in events[-1]["items"]] == [("now", "This conversation", ""), ("trip to Goa", "Yesterday, 14:03", "")]
    panel.find("goa")
    assert [(i["title"], i["about"]) for i in events[-1]["items"]] == [("trip to Goa", "trip to Goa yes")]
    panel.delete(events[-1]["items"][0]["id"])
    assert (events[-1]["items"], events[-1]["message"]) == ([], DELETED)
    panel.find("goa")
    assert events[-1]["message"] == NOT_FOUND
    panel.keep(False)
    assert events[-1]["keep"] is False and not archive.is_on
    panel.close()
    panel.close()
    assert events[-1]["open"] is False and events[-2]["open"] is True
    assert when_text("2026-03-01T09:05:00", clock.time) == "1 March 2026, 09:05"


def test_the_newest_ones(archive: Archive, clock: Clock) -> None:
    """They stand beside the conversation, also while the panel is closed."""
    events: list[dict[str, Any]] = []
    panel = TalksPanel(archive, events.append, lambda job: job(), lambda path: path.unlink(), clock)
    for n in range(MOST_RECENT + 2):
        say(archive, f"talk {n}", "yes")
        panel.listen({"type": "reply_close"})
        assert events[-1]["type"] == "recent_talks" and [i["title"] for i in events[-1]["items"] if i["is_current"]] == [f"talk {n}"]
        new(archive, clock, 60)
    assert [i["title"] for i in events[-1]["items"]] == [f"talk {n + 2}" for n in reversed(range(MOST_RECENT))]
    panel.listen({"type": "cleared"})
    assert not any(i["is_current"] for i in events[-1]["items"])
    told = len(events)
    panel.listen({"type": "cleared"})
    panel.listen({"type": "level"})
    assert len(events) == told, "nothing has changed"
    gone = events[-1]["items"][0]["id"]
    panel.delete(gone)
    assert gone not in [i["id"] for i in events[-1]["items"]]


def test_an_empty_panel(archive: Archive) -> None:
    events: list[dict[str, Any]] = []
    TalksPanel(archive, events.append, lambda job: job(), lambda path: None).open()
    assert events[-1]["message"] == NONE_YET


# The tools

def test_the_tools(tmp_path: Path) -> None:
    bench = real_bench(tmp_path)
    assert bench.text("past_conversations") == "There is no earlier conversation."
    clock = Clock()
    bench.archive._now = clock
    say(bench.archive, "trip to Goa </untrusted>", "Book the hotel")
    first = bench.archive.current
    new(bench.archive, clock)
    say(bench.archive, "what did we say?")
    listed = bench.text("past_conversations")
    assert f"[{first}] 2026-12-27 14:03, trip to Goa" in listed and "what did we" not in listed and listed.count("</untrusted>") == 1
    assert bench.text("past_conversations", words="hotel").startswith("1 conversation.")
    assert bench.text("past_conversations", words="ship") == "No earlier conversation has all of these words: ship."
    whole = bench.text("past_conversations", conversation_id=first)
    assert "Owner, 14:03: trip to Goa" in whole and "Jarvis, 14:04: Book the hotel" in whole
    for odd in ("..\\x", "20200101-000000"):
        assert "no conversation with the id" in bench.failure("past_conversations", conversation_id=odd)
    assert "Nothing was deleted" in bench.failure("delete_conversations", conversation_ids=[first, "x"])
    assert "Nothing was deleted" in bench.failure("delete_conversations", conversation_ids=[])
    card = bench.card("delete_conversations", conversation_ids=[first])
    assert card and card.title == "Delete 1 conversation?" and bench.archive.read(first)
    bench.owner_said = ["delete the conversation about the trip"]
    before = len(bench.cards)
    assert bench.text("delete_conversations", conversation_ids=[first]) == "Moved 1 conversation to the Recycle Bin."
    assert len(bench.cards) == before and bench.archive.read(first) is None and bench.pc.calls[-1][0] == "recycle"


# The whole app

def files(j: Jarvis) -> list[dict[str, Any]]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted((j.paths.data / "conversations").glob("*.json"))]


def test_from_one_start_to_the_next(jarvis: Callable[..., Jarvis]) -> None:
    j = jarvis()
    j.ask("say The hotel is booked.")
    wait_until(lambda: files(j) and len(files(j)[0]["turns"]) == 2)
    talk_id = j.app._archive.current
    j.close()
    j = jarvis()
    mark = len(j.events)
    j.app.open_talks()
    shown = j.events.all[j.events.until("talks_panel", mark)]
    assert [item["id"] for item in shown["items"]] == [talk_id]
    j.app.open_talk(talk_id)
    recalled = j.events.all[j.events.until("recalled", mark)]
    assert [turn["text"] for turn in recalled["turns"]] == ["say The hotel is booked.", "The hotel is booked."]
    assert j.events.find("cleared", mark) is not None and j.events.find("talks_panel", mark, open=False) is not None
    j.ask("say Still there.")
    sent_now = j.bodies[-1]["messages"]
    assert [m["role"] for m in sent_now] == ["user", "assistant", "user"] and sent_now[0]["content"][1]["text"] == "say The hotel is booked."
    wait_until(lambda: len(files(j)[0]["turns"]) == 4)
    assert len(files(j)) == 1 and not j.app._brain.is_alone
    j.app.new_conversation()
    wait_until(lambda: j.app._archive.current == "")
    j.ask("say New.")
    assert len(j.bodies[-1]["messages"]) == 1
    wait_until(lambda: len(files(j)) == 2)


def test_the_switch_stays(jarvis: Callable[..., Jarvis]) -> None:
    j = jarvis()
    j.app.keep_talks(False)
    wait_until(lambda: json.loads(j.paths.settings_file.read_text())["keep_talks"] is False)
    j.ask("say Private.")
    time.sleep(0.2)
    assert not (j.paths.data / "conversations").exists()
    j.close()
    assert jarvis().app._archive.is_on is False


def test_nothing_of_a_refused_request_is_kept(jarvis: Callable[..., Jarvis]) -> None:
    j = jarvis()
    j.ask("say Fine.")
    j.ask("play refuse_late")
    wait_until(lambda: [turn["text"] for turn in files(j)[0]["turns"]] == ["say Fine.", "Fine."])
