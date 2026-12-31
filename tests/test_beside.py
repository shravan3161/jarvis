"""Whatever is opened comes to stand beside Jarvis in one way. No real window is opened or moved here."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from jarvis.cancel import Cancelled, CancelToken
from jarvis.desk.desk import Desk
from jarvis.pc import beside
from jarvis.pc.base import WindowInfo
from jarvis.pc.beside import has_tabs, of_app, open_beside_jarvis, opened_since, present_beside_jarvis, shows_file, with_handle

MAIL = WindowInfo(1, "Inbox - Google Chrome", "chrome.exe", "Google Chrome")
DRAFT = WindowInfo(1, "Compose - Google Chrome", "chrome.exe", "Google Chrome")
OTHER = WindowInfo(2, "News - Google Chrome", "chrome.exe", "Google Chrome")
EDGE = WindowInfo(3, "News - Microsoft Edge", "msedge.exe", "Microsoft Edge")
WORD = WindowInfo(4, "Letter - Word", "WINWORD.EXE", "Microsoft Word")


class FakePc:
    def __init__(self, *windows: WindowInfo) -> None:
        self.now, self.fronted = list(windows), []

    def windows(self) -> list[WindowInfo]:
        return list(self.now)

    def bring_to_front(self, handle: int) -> bool:
        self.fronted.append(handle)
        return True


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, seconds in (("OPENING_SECONDS", 0.4), ("AGAIN_SECONDS", 0.2), ("LOOK_EVERY", 0.02)):
        monkeypatch.setattr(beside, name, seconds)


def test_a_page_in_a_browser_that_is_open() -> None:
    pc: Any = FakePc(OTHER, MAIL)
    moved: list[int] = []

    def open_it() -> None:
        pc.now = [OTHER, DRAFT]

    shown = open_beside_jarvis(pc, lambda handle: moved.append(handle) or True, CancelToken(), open_it, has_tabs)
    assert shown and shown.how == "beside" and moved == [1] and pc.fronted == [1]


def test_a_file_whose_window_takes_a_moment() -> None:
    pc: Any = FakePc(MAIL)
    open_it = lambda: threading.Timer(0.1, lambda: pc.now.insert(0, WORD)).start()
    shown = open_beside_jarvis(pc, lambda handle: handle == 4, CancelToken(), open_it, shows_file(Path("Letter.docx")))
    assert shown and shown.how == "beside" and pc.fronted == [4]


def test_nothing_appears() -> None:
    pc: Any = FakePc(MAIL)
    shown = open_beside_jarvis(pc, lambda _: True, CancelToken(), lambda: None, shows_file(Path("Letter.docx")))
    assert shown and shown.told() == ", but its window hasn't appeared yet." and pc.fronted == []


def test_with_two_browsers_and_no_change_nobody_guesses() -> None:
    assert opened_since([MAIL, EDGE], has_tabs)([MAIL, EDGE], True) == []
    assert opened_since([MAIL, OTHER], has_tabs)([MAIL, OTHER], True) == [MAIL, OTHER]


def test_switched_off_nothing_is_looked_for() -> None:
    opened: list[int] = []
    pc: Any = SimpleNamespace()
    assert open_beside_jarvis(pc, None, CancelToken(), lambda: opened.append(1), has_tabs) is None and opened == [1]


def test_stop_ends_the_waiting() -> None:
    token = CancelToken()
    threading.Timer(0.1, token.cancel).start()
    began = time.monotonic()
    with pytest.raises(Cancelled):
        present_beside_jarvis(FakePc(), lambda _: True, token, of_app("Word"), 5)  # type: ignore[arg-type]
    assert time.monotonic() - began < 2


def test_use_app_leaves_the_keyboard_alone() -> None:
    pc: Any = FakePc(WORD)
    assert present_beside_jarvis(pc, lambda _: True, CancelToken(), with_handle(4), 0, takes_keyboard=False).how == "beside"
    assert present_beside_jarvis(pc, lambda _: False, CancelToken(), with_handle(4), 0, takes_keyboard=False).how == "behind"
    assert pc.fronted == []


def test_an_owner_who_makes_jarvis_large() -> None:
    """While something opens it stays large. Beside the same window as before it does, too, unless that is opened anew."""
    desk: Any = Desk.__new__(Desk)
    moved: list[int] = []
    desk.share_screen = lambda handle: moved.append(handle) or True
    desk.turn_full_screen = lambda on: True
    desk._choices = SimpleNamespace(now=SimpleNamespace(split_screen=True), change=lambda **_: None)
    desk._is_trial, desk._beside, desk._beside_at, desk._sized_at = False, 0, 0.0, float("-inf")
    assert desk.split_screen(4)
    before = desk.split_screen
    time.sleep(0.03)
    desk.show_full_screen()
    time.sleep(0.03)
    pc: Any = FakePc(WORD)
    assert present_beside_jarvis(pc, before, CancelToken(), of_app("Word"), 0).how == "kept"
    assert desk.split_screen_again(4) is None and moved == [4]
    assert desk.split_screen_again(5) and desk.split_screen(4) and moved == [4, 5, 4]
    desk._choices.now.split_screen = False
    assert desk.split_screen is None and desk.split_screen_again is None
