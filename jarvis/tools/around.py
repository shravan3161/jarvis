"""What stands around the conversation in Jarvis's window, as far as Claude can look at it or change it."""

from __future__ import annotations

import time
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from jarvis.brain.tool import tool
from jarvis.desk.media import minutes_and_seconds
from jarvis.desk.notes import with_lines, with_other_words
from jarvis.desk.weather import in_words
from jarvis.desk.web import WebProblem
from jarvis.errors import ToolFailed
from jarvis.safety.untrusted import untrusted
from jarvis.tools.apps import open_page

if TYPE_CHECKING:
    from jarvis.desk.desk import Desk
    from jarvis.tools.registry import Services

MOST_TOLD = 10
NO_WINDOW = "Jarvis is running without its window, so this isn't there. Use the web instead."
OTHER_NEWS = "The window shows no headline with this number, or other ones than you know. Get them first, and see which one is meant."
NOTEPAD = "the notepad"
NOTHING_ON_IT = "There is nothing on the notepad."
NO_TEXT = "text is empty, so nothing was written down."
NO_OLD = "old has to say which words are to be changed. Nothing was changed."


def tools(s: Services) -> list[Any]:
    @tool
    def weather(place: str = "", stays: bool = False) -> str:
        """Get the weather now and for the next seven days. The owner's window shows it too.

        Args:
            place: A city by its present English name, with the country or state after a comma, such as "Kochi, India". Leave it out for the place that the window shows.
            stays: true only if the owner wants the window to show this place from now on.
        """
        try:
            report, others = _desk(s).weather_for(place, stays)
        except WebProblem as failed:
            raise ToolFailed(str(failed)) from failed
        told = in_words(report)
        if others:
            told += f"\nOther places with this name: {'; '.join(others)}"
        return f"{told}\nThe window shows this place from now on." if stays and place else told

    @tool
    def news(
        topic: Literal["same", "top", "world", "business", "tech", "sport", "films", "science", "health"] = "same",
        language: Literal["same", "en", "hi"] = "same",
        headline: int = 0,
    ) -> str:
        """Show the newest headlines in the owner's window and get them, or open one of them in the browser. There is no more to it than the headlines: to find out about one, search the web for it.

        Args:
            topic: same is what the window shows already.
            language: The language of the headlines, English or Hindi. same is what the window shows already.
            headline: Opens the headline with this number and leaves the window as it is. The numbers in the window are the ones you get. 0 opens none.
        """
        desk = _desk(s)
        if headline:
            page = desk.headline(headline)
            if not page:
                raise ToolFailed(OTHER_NEWS)
            _, end = open_page(s, page["url"])
            return f"Opened headline {headline} in the owner's browser{end}"
        try:
            found = desk.news_about(topic, language)
        except WebProblem as failed:
            raise ToolFailed(str(failed)) from failed
        lines = [f"{n}. {_headline(item)}" for n, item in enumerate(found["items"][:MOST_TOLD], 1)]
        about = f"The window shows the topic {found['topic']} in {'Hindi' if found['language'] == 'hi' else 'English'}"
        as_of = f"{datetime.fromtimestamp(found['as_of']):%H:%M}"
        if not lines:
            return f"{about}, but there are no headlines at the moment."
        return f"{about}, as of {as_of}:\n{untrusted('headlines from Google News', '\n'.join(lines))}"

    @tool
    def now_playing() -> str:
        """Find out which song or video is playing on the PC, in which app, and how far it is."""
        song = _desk(s).playing()
        if not song["title"]:
            return "Nothing is playing."
        parts = [f"Title: {song['title']}", f"By: {song['artist']}" if song["artist"] else "", f"In: {song['app']}"]
        if song["length"]:
            parts.append(f"At: {minutes_and_seconds(song['at'])} of {minutes_and_seconds(song['length'])}")
        state = "Playing" if song["on"] else "Paused"
        return f"{state}:\n{untrusted('the app that plays it', '\n'.join(filter(None, parts)))}"

    @tool
    def full_screen(on: bool) -> str:
        """Let Jarvis's own window fill the whole screen, or give it back its frame.

        Args:
            on: true for the whole screen, false for a window with a frame.
        """
        desk = _desk(s)
        s.token.check()
        now = desk.show_full_screen(on)
        return "Jarvis fills the whole screen." if now else "Jarvis is a window with a frame."

    @tool
    def colours(
        colour: Literal[
            "same", "next", "blue", "cyan", "orange", "green", "violet", "pink", "gold", "red", "ice", "lime", "indigo", "aurora"
        ] = "same",
        then: Literal["as_before", "stay", "change"] = "as_before",
    ) -> str:
        """Change the colours of Jarvis's own window. What the owner chooses lasts until Jarvis starts again, unless they want it to stay.

        Args:
            colour: next is any other one, same leaves it. For any other word take the closest: नीला is blue, आसमानी or turquoise cyan, नारंगी orange, हरा green, बैंगनी or purple violet, गुलाबी pink, सुनहरा, पीला or yellow gold, लाल red, सफ़ेद or white ice, धानी or light green lime, जामुनी or dark blue indigo, and रंग-बिरंगा or several at once aurora.
            then: stay keeps the colours from now on, change lets the next start have others again, as_before leaves that as it is.
        """
        desk = _desk(s)
        s.token.check()
        stays = None if then == "as_before" else then == "stay"
        look, stays = desk.change_look("" if colour == "same" else colour, stays)
        return f"The window is {look} now{' and stays like that.' if stays else ' until Jarvis starts again.'}"

    @tool
    def notepad(action: Literal["get", "add", "change", "clear"], text: str = "", old: str = "") -> str:
        """Read the notepad in Jarvis's window, or write on it. The owner types there, too. It is for whatever they want noted or written down without naming a file, such as a number or a shopping list.

        Args:
            action: get gives you what is on it. add puts text at the end, on a line of its own. change puts text in the place of old. clear empties it.
            text: The new words, as the owner would write them, in their language. With change, leave it out to delete old.
            old: For change: the words that are there now, exactly, such as a whole line. If you don't know them, get them first.
        """
        desk = _desk(s)
        if action == "get":
            now = desk.notes()
            return untrusted(NOTEPAD, now) if now.strip() else NOTHING_ON_IT
        s.token.check()
        new, old = text.strip("\n"), old.strip("\n")
        if action == "clear":
            before = desk.change_notes(lambda now: "")
            return f"The notepad is empty. This was on it:\n{untrusted(NOTEPAD, before)}" if before.strip() else NOTHING_ON_IT
        if action == "add":
            if not new.strip():
                raise ToolFailed(NO_TEXT)
            desk.change_notes(lambda now: with_lines(now, new))
            return "It is on the notepad."
        if not old.strip():
            raise ToolFailed(NO_OLD)
        desk.change_notes(lambda now: _changed(now, old, new))
        return "The notepad is changed." if new else "That is off the notepad."

    return [weather, news, now_playing, full_screen, colours, notepad]


def _desk(s: Services) -> Desk:
    if s.desk is None:
        raise ToolFailed(NO_WINDOW)
    return s.desk


def _changed(now: str, old: str, new: str) -> str:
    times = now.count(old)
    if times == 1:
        return with_other_words(now, old, new)
    if not now.strip():
        raise ToolFailed(NOTHING_ON_IT)
    why = f"old is there {times} times. Take in what stands before or behind the one that is meant." if times else "old isn't there."
    raise ToolFailed(f"Nothing was changed, because {why} This is on the notepad:\n{untrusted(NOTEPAD, now)}")


def _headline(item: dict[str, Any]) -> str:
    hours = (time.time() - item["at"]) / 3600
    age = "" if not item["at"] else f", {round(hours)} h ago" if hours >= 1 else ", less than an hour ago"
    return f"{item['title']} ({item['source'] or 'unknown'}{age})"
