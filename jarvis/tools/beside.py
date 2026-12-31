"""Finding the windows of an app, and putting one of them beside Jarvis."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from jarvis.matching import plain, windows_of_program, windows_with_title

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

    from jarvis.cancel import CancelToken
    from jarvis.pc.base import Pc, WindowInfo

# How the title of a browser's window ends, behind that of the page in front. A web app that is installed has no such end.
BROWSERS = {
    "chrome.exe": "google chrome",
    "msedge.exe": "microsoft edge",
    "firefox.exe": "mozilla firefox",
    "brave.exe": "brave",
    "opera.exe": "opera",
}
OPENING_SECONDS = 5.0
# So long an app that is open already has for another window.
AGAIN_SECONDS = 1.5
LOOK_EVERY = 0.2


def has_tabs(window: WindowInfo) -> bool:
    end = BROWSERS.get(window.program.lower())
    return end is not None and plain(window.title).endswith(end)


def windows_of_app(name: str, windows: list[WindowInfo]) -> list[WindowInfo]:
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
        if not has_tabs(window) and f" {plain(window.title)}".endswith(f" {plain(name)}")
    ]


def wait_beside(
    name: str,
    pc: Pc,
    share: Callable[[int], bool],
    token: CancelToken,
    until: float,
    before: Collection[int] = (),
) -> WindowInfo | None:
    """Waits for a window of the app that can stand beside Jarvis, and puts it there. before: the ones it had already, which only
    count once the time is up. It is looked for at least once.
    """
    while True:
        token.check()
        is_over = time.monotonic() >= until
        for window in windows_of_app(name, pc.windows()):
            if (is_over or window.handle not in before) and share(window.handle):
                return window
        if is_over:
            return None
        token.wait(LOOK_EVERY)
