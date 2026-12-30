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
    from jarvis.pc.base import AppEntry, Pc, WindowInfo
    from jarvis.safety.approvals import Card
    from jarvis.safety.levels import Level, Ruling
    from jarvis.safety.urls import Draft
    from jarvis.tools.registry import Services

LIST_IS_OLD_AFTER = 60.0
MOST_CLOSEST = 5
MOST_MATCHES = 8
# How the title of a browser's window ends, behind that of the page in front. A web app that is installed has no such end.
BROWSERS = {
    "chrome.exe": "google chrome",
    "msedge.exe": "microsoft edge",
    "firefox.exe": "mozilla firefox",
    "brave.exe": "brave",
    "opera.exe": "opera",
}
CLOSING_SECONDS = 3.0
OPENING_SECONDS = 5.5
LOOK_EVERY = 0.2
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
        if windows := _windows_of_app(app.name, s.pc.windows()):
            if s.pc.bring_to_front(windows[0].handle):
                return f"{app.name} was already open — brought it to the front."
            return f"{app.name} was already open, but Windows didn't let Jarvis bring it to the front."
        s.pc.open_app(app)
        s.apps.opened_at = time.monotonic()
        window = _new_window(s, app.name)
        if window is None:
            return f"Started {app.name}, but its window hasn't appeared yet."
        if s.pc.bring_to_front(window.handle):
            return f"Opened {app.name} and brought it to the front."
        return f"Opened {app.name}, but Windows didn't let Jarvis bring it to the front."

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
        if not by_program and any(_has_tabs(window) for window in found):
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
        return f"Opened {open_page(s, url)} in the owner's browser."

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
        s.pc.open_path(target.path)
        s.apps.opened_at = time.monotonic()
        return f"Opened {target.path}."

    return [open_app, close_app, open_website, open_file]


def open_page(s: Services, url: str) -> str:
    """In the owner's browser, when the rules or the owner allow it. Gives back the whole address."""
    ruling, address = judge_url(url)
    if len(address) > LONGEST_ADDRESS and host_of(address) in (GMAIL, WHATSAPP):
        raise ToolFailed(TOO_LONG)
    if ruling == CARRIES and has_only_their_words(values_in(address), s.said()):
        # Such as a search for what the owner has just named
        ruling = ALLOWED
    s.require(ruling, lambda level: address_card(address, ruling, level))
    s.pc.open_url(address)
    s.apps.opened_at = time.monotonic()
    return address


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


def _has_tabs(window: WindowInfo) -> bool:
    end = BROWSERS.get(window.program.lower())
    return end is not None and plain(window.title).endswith(end)


def _windows_of_app(name: str, windows: list[WindowInfo]) -> list[WindowInfo]:
    """The windows of an installed app, the one that was in front last first.

    Stricter than for close_app, where the owner may mean a page or a document: Notepad with "Word list.txt" isn't Word,
    and neither is WordPad.
    """
    wanted = set(plain(name).split())

    def shares_words(window: WindowInfo) -> bool:
        names = (window.program.rpartition(".")[0], window.description)
        return any(words and (wanted <= words or words <= wanted) for words in (set(plain(n).split()) for n in names))

    if found := windows_of_program(name, [window for window in windows if shares_words(window)]):
        return found
    # Windows runs Store apps and File Explorer under other names, but their titles are or end with their own.
    return [
        window
        for window in windows_with_title(name, windows)
        if not _has_tabs(window) and f" {plain(window.title)}".endswith(f" {plain(name)}")
    ]


def _new_window(s: Services, name: str) -> WindowInfo | None:
    """Waits for the window of an app that has just been started."""
    until = time.monotonic() + OPENING_SECONDS
    while True:
        s.token.check()
        if found := _windows_of_app(name, s.pc.windows()):
            return found[0]
        if time.monotonic() >= until:
            return None
        s.token.wait(LOOK_EVERY)


def _are_closed(s: Services, handles: set[int]) -> bool:
    until = time.monotonic() + CLOSING_SECONDS
    while handles & {window.handle for window in s.pc.windows()}:
        if time.monotonic() >= until or s.token.wait(LOOK_EVERY):
            return False
    return True
