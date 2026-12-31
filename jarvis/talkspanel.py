"""The panel with the earlier conversations: the owner can find one, go on with it, or delete it."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from jarvis.pc.base import PcProblem

if TYPE_CHECKING:
    from pathlib import Path

    from jarvis.archive import Archive
    from jarvis.events import Event

MOST_SHOWN = 100
MOST_RECENT = 8
LONGEST_WORDS = 200
NONE_YET = "There is no earlier conversation yet."
NOT_FOUND = "No conversation has these words in it."
MORE = "These are the newest {shown} of {all}. Type a few words to find an older one."
DELETED = "It is in the Recycle Bin now."


class TalksPanel:
    """The page shows what the last event says, and gives the owner's clicks to the methods below."""

    def __init__(
        self,
        archive: Archive,
        emit: Callable[[Event], None],
        later: Callable[[Callable[[], None]], None],
        recycle: Callable[[Path], None],
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._archive = archive
        self._emit = emit
        self._later = later
        self._recycle = recycle
        self._now = now
        self._lock = threading.Lock()
        self._is_open = False
        self._words = ""
        self._recent: Event | None = None

    def open(self) -> None:
        self._is_open, self._words = True, ""
        self._later(self._show)

    def close(self) -> None:
        with self._lock:
            if self._is_open:
                self._is_open = False
                self._emit(self._event([], ""))

    def find(self, words: str) -> None:
        self._words = words[:LONGEST_WORDS]
        self._later(self._show)

    def delete(self, talk_id: str) -> None:
        def do() -> None:
            try:
                message = DELETED if self._archive.delete(talk_id, self._recycle) else ""
            except PcProblem as problem:
                message = str(problem)
            self._show_recent()
            self._show(message)

        self._later(do)

    def keep(self, on: bool) -> None:
        self._archive.is_on = on
        self._later(self._show)

    def listen(self, event: Event) -> None:
        """The newest conversations stand beside the running one, so they are looked up when one begins, goes on or ends."""
        if event["type"] in ("reply_close", "cleared", "recalled"):
            self.show_recent()

    def show_recent(self) -> None:
        self._later(self._show_recent)

    def _show_recent(self) -> None:
        now, current = self._now(), self._archive.current
        items = [
            {"id": talk.id, "title": talk.title, "when": when_text(talk.changed, now), "is_current": talk.id == current}
            for talk in self._archive.find("", MOST_RECENT)[0]
        ]
        event: Event = {"type": "recent_talks", "items": items}
        if event != self._recent:
            self._recent = event
            self._emit(event)

    def _show(self, message: str = "") -> None:
        if not self._is_open:
            return
        words = self._words
        found, in_all = self._archive.find(words, MOST_SHOWN)
        if not message and not found:
            message = NOT_FOUND if words.strip() else NONE_YET
        elif not message and in_all > len(found):
            message = MORE.format(shown=len(found), all=in_all)
        now, current = self._now(), self._archive.current
        items = [
            {
                "id": talk.id,
                "title": talk.title,
                "when": "This conversation" if talk.id == current else when_text(talk.changed, now),
                "about": talk.about if words.strip() else "",
            }
            for talk in found
        ]
        with self._lock:
            # Another key may have been pressed since. Then this is on its way once more.
            if self._is_open and words == self._words:
                self._emit(self._event(items, message))

    def _event(self, items: list[dict[str, str]], message: str) -> Event:
        return {
            "type": "talks_panel",
            "open": self._is_open,
            "items": items,
            "message": message,
            "keep": self._archive.is_on,
        }


def when_text(stamp: str, now: datetime) -> str:
    moment = datetime.fromisoformat(stamp)
    days = (now.date() - moment.date()).days
    if days == 0:
        return f"Today, {moment:%H:%M}"
    if days == 1:
        return f"Yesterday, {moment:%H:%M}"
    return f"{moment.day} {moment:%B %Y}, {moment:%H:%M}"
