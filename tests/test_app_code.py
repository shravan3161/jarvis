"""The web app has the rules of the PC version once more, in JavaScript. Here both get the same examples, and have to agree:
the language of a text, what is read aloud, numbers in Hindi, secrets, the history, sources, voices and prices.
"""
from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest

import test_hindi_words
import test_history
import test_language
import test_secrets
import test_sources
import test_text
from app_page import open_app
from app_server import FOLDER, AppServer
from devtools import HeadlessEdge, Tab
from fake_elevenlabs import the_voices
from jarvis.brain.claude.prices import cost_of
from jarvis.brain.history import Action, replayable
from jarvis.brain.sources import collect_sources
from jarvis.language import language_of
from jarvis.safety.secrets import COMMON, looks_secret
from jarvis.voice.choice import best_voices
from jarvis.voice.text import SpeechFeed, speakable, split_sentences

pytestmark = pytest.mark.window


def examples(*tests: Any) -> list[tuple[Any, ...]]:
    """What the tests of the PC version are run with."""
    found = []
    for test in tests:
        for mark in test.pytestmark:
            if mark.name == "parametrize":
                found += [a if isinstance(a, tuple) else (a,) for a in mark.args[1]]
    return found


def texts() -> list[str]:
    of_language = [e[0] for e in examples(test_language.test_k01_which_language)]
    of_speech = [e[0] for e in examples(test_text.test_e14_speakable, test_text.test_e14_signs_and_rupees, test_hindi_words.test_k04_what_the_voice_gets,
                                        test_hindi_words.test_k05_the_table, test_hindi_words.test_k05_in_other_company,
                                        test_hindi_words.test_k05_stars_amounts_and_codes, test_hindi_words.test_k05_stars_and_amounts_in_english,
                                        test_hindi_words.test_k05_less_than_nothing, test_hindi_words.test_k05_english_sentences_keep_their_digits)]
    of_numbers = [f"यहाँ {n} लोग हैं।" for n in [*range(101), 101, 999, 1000, 12_345, 99_999, 100_000, 1_234_567, 10_000_000, 123_456_789]]
    of_times = [f"Meeting {hour}:{minute:02} baje hai, theek hai?" for hour in range(25) for minute in (0, 15, 30, 45, 7)]
    return of_language + of_speech + of_numbers + of_times


@pytest.fixture(scope="module")
def page(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Tab]:
    edge = HeadlessEdge(tmp_path_factory.mktemp("edge"))
    try:
        with AppServer() as server:
            yield open_app(edge, server)
    finally:
        edge.close()


def ask(page: Tab, module: str, work: str, *given: Any) -> Any:
    """What a function of a module of the app makes of something."""
    return page.run(f"async (...given) => {{ const m = await import('{FOLDER}js/{module}.js'); return ({work})(m, ...given); }}", *given, 0)


def test_the_language_of_a_text(page: Tab) -> None:
    """The PC knows 51 languages, the app those of the keyboard that Hindi and English are typed on."""
    wanted = {text: language for text in texts() if (language := language_of(text)) in ("hi", "en", None)}
    given = list(wanted)
    found = dict(zip(given, ask(page, "language", "(m, all) => all.map(one => m.languageOf(one))", given), strict=True))
    assert len(given) > 300 and {text: language for text, language in found.items() if language != wanted[text]} == {}


def test_what_a_voice_gets(page: Tab) -> None:
    given = texts()
    found = ask(page, "speech", "(m, all) => all.map(one => m.speakable(one))", given)
    assert [" ".join(f.split()) for f in found] == [" ".join(speakable(t).split()) for t in given]


def test_sentences(page: Tab) -> None:
    given = [e[0] for e in examples(test_text.test_e14_split_sentences, test_text.test_e14_an_end_is_certain_only_when_more_has_come, test_hindi_words.test_k04_sentences)]
    for is_all in (True, False):
        expected = [[[s.strip() for s in found], rest.strip()] for found, rest in (split_sentences(t, final=is_all) for t in given)]
        found = ask(page, "speech", "(m, all, isAll) => all.map(text => m.splitSentences(text, isAll))", given, is_all)
        assert [[[s.strip() for s in f], rest.strip()] for f, rest in found] == expected


@pytest.mark.parametrize("size", [1, 7, 10_000])
def test_which_part_is_read_aloud(page: Tab, size: int) -> None:
    given = [e[0] for e in examples(test_text.test_e15_only_the_first_paragraph_is_spoken, test_hindi_words.test_k04_sentences) if isinstance(e[0], str)]
    expected = []
    for text in given:
        said: list[str] = []
        feed = SpeechFeed(lambda words, *_, said=said: said.append(words))
        feed.start_request()
        feed.begin()
        for at in range(0, len(text), size):
            feed.add(text[at:at + size])
        feed.end()
        expected.append(said)
    found = ask(page, "speech", """(m, all, size) => all.map(text => {
        const said = [];
        const feed = new m.SpeechFeed(words => said.push(words));
        feed.begin();
        for (let at = 0; at < text.length; at += size) feed.add(text.slice(at, at + size));
        feed.end();
        return said;
    })""", given, size)
    assert found == expected


def test_what_looks_secret(page: Tab) -> None:
    tests = [test for name, test in vars(test_secrets).items() if name.startswith("test_") and hasattr(test, "pytestmark")]
    given = [e[0] for e in examples(*tests) if isinstance(e[0], str)]
    assert len(given) > 20
    found = ask(page, "secrets", "(m, all) => all.map(one => m.looksSecret(one))", given)
    assert [t for t, mine in zip(given, found, strict=True) if mine != looks_secret(t)] == []
    assert ask(page, "secrets", "m => [...m.COMMON].sort()") == sorted(COMMON)


def test_what_goes_back_to_claude(page: Tab) -> None:
    given = copy.deepcopy(test_history.CHANGED)
    assert ask(page, "history", "(m, all) => all.map(one => m.replayable(one))", given) == [replayable(c) for c in given]


def test_closing_and_removing(page: Tab) -> None:
    """The same steps in both, with every form in which a request can break off."""
    text, call, search, found, result = (getattr(test_history, n) for n in ("text", "call", "search", "found", "result"))
    thinking = test_history.THINKING
    steps: list[list[Any]] = [
        [["reply", [thinking, call("a")]], ["results", [result("a")]]],
        [["reply", [thinking, text("Let me look."), search("s"), call("a"), call("b")]], ["results", [result("a"), result("b")]]],
        [["reply", [search("s1"), found("s1"), call("a")]], ["results", [result("a")]], ["reply", [search("s2"), call("b")]], ["results", [result("b")]]],
        [["reply", [thinking, search("s0")]], *[["reply", [found(f"s{n}"), thinking, search(f"s{n + 1}")]] for n in range(5)]],
        [["reply", [text("Odd, but over."), text("  ")]]],
    ]
    actions = [["a", "open_app (Word)", "done"], ["b", "volume (set)", "stopped, may not have finished"], ["z", "x (y)", "done"]]
    for way in ("close", "remove"):
        for one in steps:
            talk = test_history.started("Hello")
            opening = copy.deepcopy(talk.messages[-1]["content"])
            for kind, content in one:
                if kind == "reply":
                    talk.add_reply(test_history.reply(*copy.deepcopy(content)))
                else:
                    talk.add_results(copy.deepcopy(content))
            made = [Action(*a) for a in actions]
            if way == "close":
                talk.close_request("Stopped.", made)
            else:
                talk.remove_request(made)
            mine = ask(page, "history", """(m, opening, steps, actions, way) => {
                const talk = new m.History({model: "claude-opus-5-6", system: "x", tools: []});
                talk.startRequest(opening);
                for (const [kind, content] of steps) kind === "reply" ? talk.addReply({content, container: null}) : talk.addResults(content);
                const done = actions.map(([id, summary, outcome]) => ({id, summary, outcome}));
                if (way === "close") talk.closeRequest("Stopped.", done); else talk.removeRequest(done);
                return talk.messages;
            }""", opening, one, actions, way)
            assert mine == json.loads(json.dumps(talk.messages))


def test_a_conversation_that_was_cut_off_gets_an_end(page: Tab) -> None:
    """The app can be closed at any moment. What was kept then has to be something that Claude takes."""
    text, call, result = test_history.text, test_history.call, test_history.result
    user = {"role": "user", "content": [text("<context>x</context>"), text("Hello")]}
    whole = [user, {"role": "assistant", "content": [text("Hi.")]}]
    cases = [whole, [*whole, user], [user, {"role": "assistant", "content": [call("a"), call("b")]}],
             [user, {"role": "assistant", "content": [call("a")]}, {"role": "user", "content": [result("a")]}]]
    for messages in cases:
        after = ask(page, "history", "(m, messages) => m.History.from({model: 'x', system: 'x', tools: [], messages}).messages", messages)
        assert after[:len(messages)] == messages and after[-1]["role"] == "assistant"
        assert not [b for b in after[-1]["content"] if b["type"] == "tool_use"]
        assert [m["role"] for m in after] == ["user", "assistant"] * (len(after) // 2)
        asked = [b["id"] for m in after for b in m["content"] if b["type"] == "tool_use"]
        assert asked == [b["tool_use_id"] for m in after for b in m["content"] if b["type"] == "tool_result"]


def test_pages_under_a_reply(page: Tab) -> None:
    s = test_sources
    pages = [(f"P{n}", f"https://p{n}.example/") for n in range(12)]
    bad = [("J", "javascript:alert(1)"), ("F", "file:///C:/x"), ("D", "data:text/html,x"), ("E", "")]
    cases = [
        [s.reply(s.searched(s.C)), s.reply(s.fetched("https://f.example/"), s.cited(s.B, s.A), s.cited(s.B))],
        [s.reply(s.searched(s.A, s.B)), s.reply(s.fetched("https://f.example/x", "F")), s.reply(s.fetched("https://g.example/y"))],
        [s.reply(s.searched(*pages[:3])), s.reply(s.searched(*pages[3:]))], [s.reply(s.cited(*bad, *pages, *pages))],
        [s.reply(s.cited(*bad), s.searched(s.A))], [s.reply(s.cited((None, "https://www.a.example/x"), ("", "https://b.example/")))], [s.reply()],
        [s.reply(s.cited(("W", "https://www.acronymfinder.com/SGI.html"), s.A, s.B))],
    ]
    for replies in cases:
        found = ask(page, "sources", "(m, replies) => m.sourcesOf(replies)", [{"content": r.content} for r in replies])
        assert [(f["title"], f["url"]) for f in found] == [(one.title, one.url) for one in collect_sources(replies)]


@pytest.mark.parametrize("day", [date(2026, 12, 26), date(2027, 3, 1)])
def test_voices(page: Tab, day: date) -> None:
    now = (day - date(1970, 1, 1)).days * 86_400
    found = the_voices(now)
    found[5]["verified_languages"] = [{"language": "hi"}]
    found += [{"voice_id": "a b"}, {"voice_id": 4}, {"voice_id": "x" * 65}, {"voice_id": "odd", "name": None, "labels": None, "description": 5}]
    mine = ask(page, "voices", "(m, found, now) => m.bestVoices(found, now)", found, now * 1000)
    assert [(v["id"], v["name"]) for v in mine] == [(v.id, v.name) for v in best_voices(found, day, hindi=True)]


def test_prices(page: Tab) -> None:
    usages: list[dict[str, Any]] = [
        {"input_tokens": 1200, "output_tokens": 300},
        {"input_tokens": 3, "output_tokens": 900, "cache_read_input_tokens": 5000, "cache_creation_input_tokens": 700,
         "cache_creation": {"ephemeral_5m_input_tokens": 700, "ephemeral_1h_input_tokens": 0}, "server_tool_use": {"web_search_requests": 3}},
        {"input_tokens": 90_000, "output_tokens": 10, "cache_read_input_tokens": 20_000},
    ]
    for model in ("claude-opus-5-6", "claude-fable-5-2", "claude-sonnet-5-6", "claude-haiku-5-5"):
        for usage in usages:
            assert ask(page, "prices", "(m, model, usage) => m.costOf(model, usage)", model, usage) == pytest.approx(cost_of(model, usage))


def test_sound_at_another_rate(page: Tab) -> None:
    """A phone records 48,000 or 44,100 samples a second, and the recognition wants 16,000. What comes out is the same tone."""
    for rate, to, hertz in ((48_000, 16_000, 1000), (44_100, 16_000, 440), (22_050, 48_000, 2000)):
        error, count = ask(page, "sound", """(m, from, to, hertz) => {
            const change = new m.Resampler(from, to), out = [];
            for (let at = 0; at < from; at += 777) {
              out.push(...change.push(Float32Array.from({length: Math.min(777, from - at)}, (_, n) => .5 * Math.sin(2 * Math.PI * hertz * (at + n) / from))));
            }
            out.push(...change.flush());
            const wrong = out.slice(100, -100).map((x, n) => Math.abs(x - .5 * Math.sin(2 * Math.PI * hertz * (n + 100) / to)));
            return [Math.max(...wrong), out.length];
        }""", rate, to, hertz)
        assert error < .002 and abs(count - to) <= 2


def test_numbers_that_can_be_called(page: Tab) -> None:
    given = ["+91 98765 43210", "0091-98765-43210", "(022) 2345 6789", "112", "*#06#", "98765,43210", "abc", "+", "1" * 16]
    found = ask(page, "actions", "(m, all) => all.map(text => { try { return m.tidyNumber(text); } catch (error) { return error.message.slice(0, 5); } })", given)
    assert found == ["+919876543210", "+919876543210", "02223456789", "112", '"*#06', '"9876', '"abc"', '"+" i', '"1111']


def test_a_calendar_entry_is_one_that_every_calendar_reads(page: Tab) -> None:
    entry = {"title": "Doctor; Müller, 2nd floor " + "é" * 60, "start": 1_800_000_000_000, "end": 1_800_003_600_000, "isAllDay": False, "place": "Pune",
             "notes": "Line one\nLine two", "alarm": 30}
    file = ask(page, "calendar", "async (m, entry) => { const file = m.calendarFile(entry); return [await file.text(), file.type, m.googleAddress(entry)]; }", entry)
    content, kind, address = file
    lines = content.split("\r\n")
    assert kind == "text/calendar" and "\n" not in content.replace("\r\n", "") and all(len(line.encode()) <= 75 for line in lines)
    whole = content.replace("\r\n ", "")
    assert "SUMMARY:Doctor\\; Müller\\, 2nd floor " + "é" * 60 in whole and "DESCRIPTION:Line one\\nLine two" in whole
    assert "DTSTART:20270115T080000Z" in whole and "DTEND:20270115T090000Z" in whole and "TRIGGER:-PT30M" in whole
    assert "dates=20270115T080000Z%2F20270115T090000Z" in address and "location=Pune" in address
