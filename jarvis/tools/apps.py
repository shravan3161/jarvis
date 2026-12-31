"""Opening and closing apps, and opening web pages and files for the owner."""

from __future__ import annotations

import contextlib
import threading
import time
from typing import TYPE_CHECKING, Any

from jarvis.brain.tool import tool
from jarvis.errors import ToolFailed
from jarvis.lines import OPEN_DRAFT, OPEN_PAGE, OPEN_UNKNOWN, OPEN_WEBSITE
from jarvis.matching import (
    best_matches,
    is_same_name,
    likeness,
    plain,
    programs_of,
    windows_of_program,
    windows_with_title,
)
from jarvis.pc.base import PcProblem
from jarvis.pc.beside import (
    LOOK_EVERY,
    OPENING_SECONDS,
    has_tabs,
    of_app,
    open_beside_jarvis,
    present_beside_jarvis,
    shows_file,
    windows_of_app,
)
from jarvis.safety.approvals import Block, make_card
from jarvis.safety.files import WEB_PAGES, ending, judge_open, resolve
from jarvis.safety.levels import ALLOWED
from jarvis.safety.orders import has_only_their_words
from jarvis.safety.urls import (
    CARRIES,
    DRAFTS,
    GMAIL,
    LONGEST_ADDRESS,
    WHATSAPP,
    draft_in,
    host_of,
    judge_url,
    sent_along,
    values_in,
)
from jarvis.tools.paths import check_again, must_exist, not_blocked, shown
from jarvis.tools.writing import renew_page

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from jarvis.pc.base import AppEntry, Pc, WindowInfo
    from jarvis.pc.beside import Presented, Share
    from jarvis.safety.approvals import Card
    from jarvis.safety.levels import Level, Ruling
    from jarvis.safety.urls import Draft
    from jarvis.tools.registry import Services

LIST_IS_OLD_AFTER = 60.0
MOST_CLOSEST = 5
MOST_MATCHES = 8
CLOSING_SECONDS = 3.0
TOO_LONG = (
    f"This draft is too long for a web address, which can have {LONGEST_ADDRESS} characters. Shorten it. Or leave the "
    "text out of the address, and have use_app write it there."
)


class AppList:
    """The installed apps. Asking Windows takes seconds, so the answer is kept."""

    def __init__(self) -> None:
        self._apps: list[AppEntry] | None = None
        self._read_at = 0.0
        self._lock = threading.Lock()
        # When Jarvis has last opened something. Its window can take a while.
        self.opened_at = float("-inf")

    def prepare(self, pc: Pc) -> None:
        """Reads the list before anybody needs it. If that fails, whoever needs it first tries again."""
        with self._lock, contextlib.suppress(PcProblem):
            if self._apps is None:
                self._read(pc)

    def find(self, name: str, pc: Pc) -> list[AppEntry]:
        """The apps that match best. An old list is read again before the answer is that there is none."""
        with self._lock:
            if self._apps is None:
                self._read(pc)
            found = best_matches(name, self._apps, lambda app: [app.name])
            if not found and time.monotonic() - self._read_at > LIST_IS_OLD_AFTER:
                self._read(pc)
                found = best_matches(name, self._apps, lambda app: [app.name])
            return found

    def all(self, pc: Pc) -> list[AppEntry]:
        with self._lock:
            if self._apps is None:
                self._read(pc)
            return list(self._apps or [])

    def named(self, name: str) -> list[str]:
        """The names of the apps that match best, as far as the list is there already."""
        with self._lock:
            return [app.name for app in best_matches(name, self._apps or [], lambda app: [app.name])]

    def closest(self, name: str) -> list[str]:
        names = {app.name for app in self._apps or []}
        return sorted(names, key=lambda known: likeness(name, known), reverse=True)[:MOST_CLOSEST]

    def _read(self, pc: Pc) -> None:
        self._apps = pc.installed_apps()
        self._read_at = time.monotonic()


def tools(s: Services) -> list[Any]:
    @tool
    def open_app(name: str) -> str:
        """Open an app that is installed on this PC, by the name the owner would use for it.

        It opens the app and nothing else. To open a file use open_file, and for a web page use open_website. If several apps match, nothing is opened and the result lists them.

        Args:
            name: The app's name, such as "Spotify" or "Word".
        """
        found = s.apps.find(name, s.pc)
        if not found:
            raise ToolFailed(
                f'No installed app matches "{name}". The closest names are: {", ".join(s.apps.closest(name))}.'
            )
        names = list(dict.fromkeys(app.name for app in found))
        if not all(is_same_name(names[0], known) for known in names):
            raise ToolFailed(
                f'Several apps match "{name}": {", ".join(names[:MOST_MATCHES])}. '
                "Ask the owner which one, or use the full name."
            )
        s.token.check()
        app = found[0]
        share = share_of(s)
        if windows_of_app(app.name, s.pc.windows()):
            shown_now = present_beside_jarvis(s.pc, share, s.token, of_app(app.name), 0)
            return f"{app.name} was already open{shown_now.told(' — ')}"
        s.pc.open_app(app)
        s.apps.opened_at = time.monotonic()
        shown_now = present_beside_jarvis(s.pc, share, s.token, of_app(app.name), OPENING_SECONDS)
        return f"{'Started' if shown_now.how == 'missing' else 'Opened'} {app.name}{shown_now.told()}"

    @tool
    def close_app(name: str) -> str:
        """Ask an open app to close, like clicking the X on its windows. It is never forced, so the app may first ask the owner to save their work.

        Args:
            name: The app's name, or part of the title of its window.
        """
        windows = s.pc.windows()
        by_program = windows_of_program(name, windows)
        found = by_program or windows_with_title(name, windows)
        programs = programs_of(found)
        if not found:
            if is_same_name(name, "Jarvis"):
                raise ToolFailed("Jarvis can't close itself. The owner can close its window.")
            open_now = ", ".join(programs_of(windows)) or "nothing"
            raise ToolFailed(f'No open window matches "{name}". Open now: {open_now}.')
        if len(programs) > 1:
            raise ToolFailed(f'Several open apps match "{name}": {", ".join(programs)}.')
        if not by_program and any(has_tabs(window) for window in found):
            raise ToolFailed(
                f'"{name}" is a page in {programs[0]}. Jarvis can\'t close one tab, and closing {programs[0]} would close '
                "all of them, so nothing was closed. Ask the owner whether to close it all."
            )
        s.token.check()
        handles = {window.handle for window in found}
        for handle in handles:
            s.pc.close_window(handle)
        if _are_closed(s, handles):
            return f"Closed {programs[0]}."
        return f"Asked {programs[0]} to close, but it is still open. It may be asking the owner to save something."

    @tool
    def open_website(url: str) -> str:
        """Open a web page in the owner's browser, for the owner to look at. To read a page yourself, use web_fetch.

        Args:
            url: The full address, starting with https:// or http://.
        """
        address, end = open_page(s, url)
        return f"Opened {address} in the owner's browser{end}"

    @tool
    def open_file(path: str) -> str:
        """Open a file or folder with the app Windows normally uses for it, so that the owner can see or hear it. To read a file yourself, use read_file.

        Args:
            path: The full path, or one that starts with Desktop, Documents, Downloads, Pictures, Music or Videos.
        """
        target = resolve(path, s.paths)
        renew_page(s, target.path)
        ruling = not_blocked(judge_open(target, s.paths, is_own=s.own_files.may_open(target.path)))
        must_exist(target)
        question = (OPEN_PAGE if ending(target.path) in WEB_PAGES else OPEN_UNKNOWN).filled(name=target.path.name)
        s.require(
            ruling,
            lambda level: make_card(
                tool="open_file",
                level=level,
                title="Open this file?",
                rows=[("File", shown(target.path, s.paths)), ("Warning", ruling.reason)],
                yes="Yes, open it",
                spoken=question.en,
                spoken_hindi=question.hi,
            ),
        )
        check_again(s, {path: target})
        return f"Opened {target.path}{open_path(s, target.path)}"

    return [open_app, close_app, open_website, open_file]


def share_of(s: Services) -> Share | None:
    return s.desk.split_screen if s.desk else None


def open_path(s: Services, path: Path) -> str:
    """Opens a file or folder that may be opened, beside Jarvis. Gives back the end of the sentence that says so."""
    return _open_beside(s, lambda: s.pc.open_path(path), shows_file(path))


def _open_beside(s: Services, open_it: Callable[[], None], is_it: Callable[[WindowInfo], bool]) -> str:
    def open_now() -> None:
        open_it()
        s.apps.opened_at = time.monotonic()

    shown_now: Presented | None = open_beside_jarvis(s.pc, share_of(s), s.token, open_now, is_it)
    return shown_now.told() if shown_now else "."


def open_page(s: Services, url: str) -> tuple[str, str]:
    """In the owner's browser, when the rules or the owner allow it. Gives back the whole address, and the end of the
    sentence that says that it is open."""
    ruling, address = judge_url(url)
    if len(address) > LONGEST_ADDRESS and host_of(address) in (GMAIL, WHATSAPP):
        raise ToolFailed(TOO_LONG)
    if ruling == CARRIES and has_only_their_words(values_in(address), s.said()):
        # Such as a search for what the owner has just named
        ruling = ALLOWED
    s.require(ruling, lambda level: address_card(address, ruling, level))
    return address, _open_beside(s, lambda: s.pc.open_url(address), has_tabs)


def address_card(address: str, ruling: Ruling, level: Level, tool: str = "open_website") -> Card:
    if ruling in DRAFTS.values() and (draft := draft_in(address)):
        return _draft_card(draft, ruling, level)
    blocks = [Block("Full address", "text", address)]
    if sent := sent_along(address):
        blocks.insert(0, Block("What goes to the site", "text", sent))
    return make_card(
        tool=tool,
        level=level,
        title="Open this web page?",
        rows=[("Site", host_of(address)), ("Why you're asked", ruling.reason)],
        blocks=blocks,
        yes="Yes, open it",
        spoken=OPEN_WEBSITE.en,
        spoken_hindi=OPEN_WEBSITE.hi,
    )


def _draft_card(draft: Draft, ruling: Ruling, level: Level) -> Card:
    is_mail = draft.app == "Gmail"
    copies = [(label, people) for label, people in (("Cc", draft.cc), ("Bcc", draft.bcc)) if people]
    return make_card(
        tool="open_website",
        level=level,
        title="Open this email draft?" if is_mail else "Open this WhatsApp draft?",
        rows=[
            ("To", draft.to or f"You choose in {draft.app}"),
            *copies,
            *([("Subject", draft.subject or "None")] if is_mail else []),
            ("Why you're asked", ruling.reason),
            ("What happens", "This only opens it. Jarvis asks again before it sends anything."),
        ],
        blocks=[Block("Text" if is_mail else "Message", "text", draft.text)] if draft.text else [],
        yes="Yes, open it",
        spoken=OPEN_DRAFT.en,
        spoken_hindi=OPEN_DRAFT.hi,
    )


def _are_closed(s: Services, handles: set[int]) -> bool:
    until = time.monotonic() + CLOSING_SECONDS
    while handles & {window.handle for window in s.pc.windows()}:
        if time.monotonic() >= until or s.token.wait(LOOK_EVERY):
            return False
    return True
