"""The window of a task, as Claude knows it.

Nothing of a window goes to Claude before the rules have passed it and the owner has agreed to the app or the site.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from jarvis.errors import Blocked, ToolFailed
from jarvis.hands.cards import WHAT_HAPPENS, app_card, app_name
from jarvis.hands.link import STORE_FRAME, HandProblem, StepFailed
from jarvis.hands.owner import LOOKING, ORDERED
from jarvis.hands.rules import BROWSERS, CHOOSING_FILE, judge_address, judge_window, names_of, site_of
from jarvis.hands.view import NOTHING, changes, readable_title, rows_of, usable, write_down
from jarvis.matching import matching_windows, programs_of
from jarvis.pc.beside import present_beside_jarvis, with_handle
from jarvis.safety.levels import ALLOWED, Level, Ruling, strictest
from jarvis.safety.orders import is_mentioned
from jarvis.safety.untrusted import untrusted

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from jarvis.hands.link import AppWindow, Control, Hand, View
    from jarvis.hands.owner import Owner
    from jarvis.hands.view import Row
    from jarvis.tools.registry import Services

FIND_SECONDS, FIND_EVERY = 5.0, 0.5
WAIT_EVERY = 0.5
# On a PC that is short of memory a browser takes 15 to 20 seconds to show a page that Jarvis has just opened.
START_SECONDS, JUST_OPENED = 20.0, 60.0

NOT_OPEN = (
    'No open window matches "{asked}". Open now: {programs}. Open it with open_app, or a page with open_website, and '
    "call use_app again."
)
NOT_YET_OPEN = (
    'No open window matches "{asked}" yet. Open now: {programs}. What was opened a moment ago may still be starting, '
    "so call use_app again before you open it once more."
)
SEVERAL = 'Several open apps match "{asked}": {programs}.'
NO_PROGRAM = (
    "Jarvis can't tell which app that window belongs to, so it doesn't use it. The owner can click into it once and "
    "ask again."
)
OTHER_WINDOWS = "Other windows of this app: {titles}"
CLOSED = "The window has closed. Only finish is left."
CANT_GO_ON = "Jarvis can't go on here: {reason} Only finish is left."
INTRUDER = "{program} has opened a window. This task stays in {app}."
OPENED = "{app} has opened another window. The task goes on there."
BACK = "That window has closed. The task goes on in this one."
DIALOG = "A dialog has opened."


@dataclass(frozen=True)
class News:
    """What a reading has brought. said: by Jarvis. shown: by the window."""

    said: str = ""
    shown: str = ""


class Scene:
    """Finds the window, reads it, and tells what has changed since Claude has last heard of it."""

    def __init__(self, hand: Hand, services: Services, owner: Owner) -> None:
        self._hand = hand
        self._s = services
        self._owner = owner
        self._asked = self._task = ""
        self._been_in: set[int] = set()
        # The apps and sites that this task may use.
        self._agreed: set[str] = set()
        self.app = ""
        self.view: View
        self.controls: dict[int, Control] = {}
        self.rows: dict[int, Row] = {}
        # Why nothing more can be done in this window, if that is so.
        self.why_over = ""

    def open(self, asked: str, task: str) -> str:
        """Finds the window, and returns what is in it. asked: the name that the app was asked for by."""
        self.app, self._asked, self._task = asked, asked, task
        window = self._hand.take(self._find(asked))
        self.app = app_name(window, "")
        if window.program == STORE_FRAME:
            raise ToolFailed(NO_PROGRAM)
        _raise_if_blocked(judge_window(window))
        self._put_beside(window.handle)
        view = self._hand.read()
        if view is None:
            raise HandProblem("closed")
        self._accept(view)
        self._owner.see(LOOKING)
        beside = [readable_title(other.title) for other in self._hand.windows() if _is_beside(other, view.window)]
        text = write_down(view)
        if beside and window.program not in BROWSERS:
            text = f"{OTHER_WINDOWS.format(titles='; '.join(beside))}\n\n{text}"
        return untrusted(self.app, text)

    def _put_beside(self, handle: int) -> None:
        """Before it is read, because a window in another size shows other things. The keyboard stays where the owner has it."""
        share = self._s.desk.split_screen_again if self._s.desk else None
        if share:
            present_beside_jarvis(self._s.pc, share, self._s.token, with_handle(handle), 0, takes_keyboard=False)

    def control(self, number: int, way: str = "") -> Control:
        """The control with this number, if it can be used in this way. Raises StepFailed."""
        control = self.controls.get(number)
        if control is None:
            raise StepFailed("gone", number)
        if way and "greyed out" in control.states:
            raise StepFailed("greyed out", number)
        if way and way not in control.can:
            raise StepFailed("unable", number)
        return control

    def read(self) -> str:
        """Reads the window. Returns what Jarvis says to that, if anything."""
        before, been_in = self.view, set(self._been_in)
        view = self._hand.read()
        if view is None:
            self.why_over = CLOSED
            return CLOSED
        try:
            self._accept(view)
        except Blocked as blocked:
            self.why_over = CANT_GO_ON.format(reason=blocked)
            return self.why_over
        said = [INTRUDER.format(program=view.intruder, app=self.app)] if view.intruder else []
        if view.window.handle != before.window.handle:
            said.append((BACK if view.window.handle in been_in else OPENED).format(app=self.app))
        return " ".join(said)

    def news(self, *pauses: float) -> News:
        """Reads the window, after each of these pauses, until something in it has changed."""
        return self._news(pauses or (0.0,))

    def wait(self, seconds: float) -> News:
        """The same, but looks again and again for so long. What has begun to change gets one more moment to finish."""
        until = time.monotonic() + seconds

        def pauses() -> Iterator[float]:
            while (left := until - time.monotonic()) > 0:
                yield min(WAIT_EVERY, left)

        return self._news(pauses(), settles=True)

    def _news(self, pauses: Iterable[float], settles: bool = False) -> News:
        before, said = self.view, []
        shown, has_changed = NOTHING, False
        for seconds in pauses:
            self.pause(seconds)
            said.append(self.read())
            if self.why_over:
                return News(self.why_over)
            if self.view.window.handle != before.window.handle:
                return News(_joined(*said), write_down(self.view))
            shown = changes(before, self.view)
            if shown != NOTHING and (has_changed or not settles):
                break
            has_changed = has_changed or shown != NOTHING
        if shown == NOTHING:
            return News(_joined(*said, NOTHING))
        is_dialog_new = _dialogs(self.controls) - _dialogs(usable(before))
        return News(_joined(*said, DIALOG if is_dialog_new else ""), shown)

    def told(self, said: str, news: News, more: str = "") -> str:
        """Puts it together for Claude. more: from the window too. What the window says stands between the marks."""
        head = _joined(said, news.said)
        body = "\n".join(part for part in (more, news.shown) if part)
        return f"{head}\n{untrusted(self.app, body)}".strip() if body else head

    def pause(self, seconds: float) -> None:
        self._s.token.wait(seconds)
        self._s.token.check()

    def _find(self, asked: str) -> AppWindow:
        is_starting = time.monotonic() - self._s.apps.opened_at < JUST_OPENED
        until = time.monotonic() + (START_SECONDS if is_starting else FIND_SECONDS)
        while True:
            windows = [_named_by_title(window) for window in self._hand.windows()]
            found = matching_windows(asked, windows)
            if found or time.monotonic() > until:
                break
            self.pause(FIND_EVERY)
        programs = programs_of(found)
        if not found:
            open_now = ", ".join(programs_of(windows)) or "nothing"
            raise ToolFailed((NOT_YET_OPEN if is_starting else NOT_OPEN).format(asked=asked, programs=open_now))
        if len(programs) > 1:
            raise ToolFailed(SEVERAL.format(asked=asked, programs=", ".join(programs)))
        return found[0]

    def _accept(self, view: View) -> None:
        """Makes this reading the one that Claude knows. Raises Blocked, or Declined if the owner doesn't agree."""
        _raise_if_blocked(
            judge_window(view.window),
            judge_address(view.address, view.window.program in BROWSERS),
            CHOOSING_FILE if view.chooses_file else ALLOWED,
        )
        self.app = app_name(view.window, view.address)
        self._owner.go_to(self.app, view.window.handle)
        self._ask_for_it(view)
        self._been_in.add(view.window.handle)
        self.view = view
        self.controls = usable(view)
        self.rows = {row.number: row for row in rows_of(view)}

    def _ask_for_it(self, view: View) -> None:
        """Once for every app and every site. Nobody has to agree to one that they have named themselves, or that nobody
        else can have given Claude the idea of. What the first window says already comes from others."""
        site = site_of(view.address).removeprefix("www.")
        key = f"use_app:{view.window.path}" + (f"|{site}" if site else "")
        if key in self._agreed or self._s.approvals.allowed_for_session(key):
            return
        is_wanted = is_mentioned(names_of(view.window, view.address), self._s.said())
        order = "" if self._been_in else "app"
        ruling = ALLOWED if is_wanted else Ruling(Level.ASK, WHAT_HAPPENS, order)
        if self._owner.ask(app_card(view, self.app, self._task, self._asked), ruling) != ORDERED:
            self._s.approvals.allow_for_session(key)
        self._agreed.add(key)


def _raise_if_blocked(*rulings: Ruling) -> None:
    ruling = strictest(*rulings)
    if ruling.level == Level.BLOCK:
        raise Blocked(ruling.reason)


def _named_by_title(window: AppWindow) -> AppWindow:
    """The window of a Store app that is asleep belongs to a program of Windows. Only its title says what it is."""
    return replace(window, description=readable_title(window.title)) if window.program == STORE_FRAME else window


def _is_beside(other: AppWindow, window: AppWindow) -> bool:
    return other.path == window.path and other.handle != window.handle


def _dialogs(controls: dict[int, Control]) -> set[int]:
    return {number for number, control in controls.items() if control.kind == "dialog" and control.is_visible}


def _joined(*sentences: str) -> str:
    return " ".join(sentence for sentence in sentences if sentence)
