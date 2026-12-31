"""Playing a song in the Spotify app: its own link opens the search, and one press on the right button does the rest."""

from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from jarvis import log
from jarvis.brain.tool import tool
from jarvis.cancel import Cancelled
from jarvis.errors import ToolFailed
from jarvis.matching import plain
from jarvis.pc.beside import OPENING_SECONDS, of_app, present_beside_jarvis
from jarvis.safety.untrusted import untrusted
from jarvis.tools.apps import share_of

if TYPE_CHECKING:
    from collections.abc import Iterable

    from jarvis.hands.link import Control
    from jarvis.hands.steps import Steps
    from jarvis.tools.registry import Services

APP = "Spotify"
LONGEST_NAME = 200
# How long the results may take. Spotify can lose the link while it starts, so it gets it once more after that.
RESULT_SECONDS = 6.0
STARTS_SECONDS = 5.0
LOOK_EVERY = 0.4

NOT_THERE = "Spotify isn't installed on this PC. Its web page is https://open.spotify.com/search."
NO_WINDOW = "Started Spotify with the search for it, but its window hasn't appeared yet."
NO_HANDS = "The search for it is open in Spotify, but Jarvis can't press anything there right now."
NOT_FOUND = (
    "The search for it is open in Spotify, but no play button there has just these names. Nothing was played. Go on from "
    "there with use_app, without opening Spotify again."
)
NOT_PRESSED = "The search for it is open in Spotify, but pressing play didn't work: {why}"
PLAYS = "Spotify is playing it now."
PLAYED_ALREADY = "Spotify was playing it already."
UNSURE = "Pressed play for it in Spotify, but Windows doesn't say that it is playing. It may have started all the same."
PLAYS_OTHER = "Pressed play for it in Spotify, but Windows says that this is playing, which can be an advertisement:"


def tools(s: Services) -> list[Any]:
    @tool
    def play_on_spotify(song: str, artist: str = "") -> str:
        """Play a certain song in the Spotify app. It opens Spotify by itself, searches, presses play and checks what is playing, all within seconds, so don't call open_app or use_app before it. To pause, go on or skip use media_key.

        Args:
            song: The title of the song only, with the spelling put right if you know it.
            artist: Who it is by. Leave it out only if nobody knows.
        """
        if not plain(song):
            raise ToolFailed("Which song? The title is missing.")
        if max(len(song), len(artist)) > LONGEST_NAME:
            raise ToolFailed("That is too long for the title of a song.")
        if not any(plain(app.name).startswith(plain(APP)) for app in s.apps.find(APP, s.pc)):
            raise ToolFailed(NOT_THERE)
        link = f"spotify:search:{quote(f'{song} {artist}'.strip(), safe='')}"
        s.token.check()
        share = share_of(s)
        s.pc.open_in_windows(link)
        s.apps.opened_at = time.monotonic()
        if present_beside_jarvis(s.pc, share, s.token, of_app(APP), OPENING_SECONDS).how == "missing":
            raise ToolFailed(NO_WINDOW)
        if s.worker is None:
            raise ToolFailed(NO_HANDS)

        def work(steps: Steps) -> str:
            steps.start()
            return _press_play(s, steps, link, song, artist)

        return s.worker.do(APP, f'Play "{song}"' + (f" by {artist}" if artist else ""), s, work)

    return [play_on_spotify]


def _press_play(s: Services, steps: Steps, link: str, song: str, artist: str) -> str:
    def wanted(controls: Iterable[Control]) -> Control | None:
        return button_for(controls, song, artist)

    button = steps.find(wanted, RESULT_SECONDS, LOOK_EVERY)
    if button is None:
        s.pc.open_in_windows(link)
        button = steps.find(wanted, RESULT_SECONDS, LOOK_EVERY)
    if button is None:
        raise ToolFailed(NOT_FOUND)
    if plain(button.name).startswith("pause"):
        return PLAYED_ALREADY
    call = {"id": f"play-{uuid.uuid4().hex}", "name": "press"}
    said, works = steps.run(call | {"input": {"number": button.number, "does": "open", "shows": []}})
    if not works:
        raise ToolFailed(NOT_PRESSED.format(why=said))
    return _what_plays(s, song)


def button_for(controls: Iterable[Control], song: str, artist: str) -> Control | None:
    """The one called "Play {song} by {artist}", or "Pause ..." if it is playing. Of several, the one that says least
    besides, because the others are remixes and live versions."""
    names = {*plain(song).split(), *plain(artist).split()}
    found = []
    for control in controls:
        does, *words = plain(control.name).split() or [""]
        if does in ("play", "pause") and names <= set(words) and "press" in control.can:
            found.append((len(words), control))
    return min(found, key=lambda each: each[0])[1] if found else None


def _what_plays(s: Services, song: str) -> str:
    """Asks Windows, until it names the song or the time is up."""
    if s.desk is None:
        return UNSURE
    until = time.monotonic() + STARTS_SECONDS
    names = set(plain(song).split())
    while True:
        s.token.check()
        try:
            now = s.desk.playing()
        except Cancelled:
            raise
        except Exception:
            # The song may be playing all the same.
            log.error("playing")
            return UNSURE
        if now["on"] and names <= set(plain(now["title"]).split()):
            return f"{PLAYS}\n{_told(now)}"
        if time.monotonic() >= until:
            return f"{PLAYS_OTHER}\n{_told(now)}" if now["on"] and now["title"] else UNSURE
        s.token.wait(LOOK_EVERY)


def _told(now: dict[str, Any]) -> str:
    by = f"\nBy: {now['artist']}" if now["artist"] else ""
    return untrusted("the app that plays it", f"Title: {now['title']}{by}")
