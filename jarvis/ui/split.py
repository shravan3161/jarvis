"""An app and Jarvis side by side: the app at the left of the screen, Jarvis as a narrow panel at its right."""

from __future__ import annotations

import ctypes
import time
from contextlib import contextmanager
from ctypes import wintypes
from typing import TYPE_CHECKING

from jarvis.ui.strip import (
    HWND_TOPMOST,
    NORMAL_DPI,
    PER_MONITOR_AWARE,
    SWP_NOACTIVATE,
    SWP_NOZORDER,
    area_of,
    library,
    place,
    screen_of,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

Area = tuple[int, int, int, int]

# How much of the screen the app gets, and what Jarvis needs at least on a screen at 100 %
SHARE = 0.7
NARROWEST = 380

# An app that has just started may still put its window where it was the last time. So it has to stay for a few looks.
SECONDS = 2.0
LOOK_EVERY = 0.12
STEADY, STEADY_IN_ANOTHER_SIZE = 3, 6
CLOSE_ENOUGH = 2

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_EX_TOPMOST = 0x8
WS_THICKFRAME, WS_CAPTION = 0x40000, 0xC00000
SW_SHOWNORMAL = 1
SWP_NOSIZE, SWP_NOMOVE, SWP_ASYNCWINDOWPOS = 0x1, 0x2, 0x4000
HWND_NOTOPMOST = -2

_WINDOW, _INT, _BOOL = wintypes.HWND, ctypes.c_int, wintypes.BOOL
_user = library(
    "user32",
    IsIconic=(_BOOL, _WINDOW),
    IsZoomed=(_BOOL, _WINDOW),
    ShowWindowAsync=(_BOOL, _WINDOW, _INT),
    GetWindowRect=(_BOOL, _WINDOW, ctypes.c_void_p),
    GetWindowLongW=(_INT, _WINDOW, _INT),
    SetWindowPos=(_BOOL, _WINDOW, _WINDOW, *[_INT] * 4, wintypes.UINT),
    SetThreadDpiAwarenessContext=(wintypes.HANDLE, wintypes.HANDLE),
)


def put_beside(window: int, jarvis: int) -> Area | None:
    """Puts the window of an app at the left of the screen that Jarvis is on, and gives back what is left for Jarvis.

    None: it isn't the app's main window, or it can't be moved.
    """
    style = _user.GetWindowLongW(window, GWL_STYLE)
    has_edges = bool(style & WS_THICKFRAME)
    if not has_edges and style & WS_CAPTION != WS_CAPTION:
        # Such as the picture that Word shows while it starts
        return None
    with _in_real_points():
        (left, top, right, bottom), dpi = screen_of(jarvis)
        latest = right - NARROWEST * dpi // NORMAL_DPI
        middle = min(left + round((right - left) * SHARE), latest)
        end = _move(window, (left, top, middle, bottom), has_edges)
        if end is not None:
            _raise(window)
        # Some apps can't be as narrow as that.
        return None if end is None else (max(middle, min(end, latest)), top, right, bottom)


def dock(jarvis: int, area: Area) -> None:
    """In front of whatever else is there, but not for good, and without the focus."""
    left, top, right, bottom = area
    with _in_real_points():
        for behind in (HWND_TOPMOST, HWND_NOTOPMOST):
            place(jarvis, left, top, right - left, bottom - top, behind)


def _move(window: int, wanted: Area, may_size: bool) -> int | None:
    """Gives back where its right edge is then. It is only asked and never waited for: a program that hangs doesn't hold up Jarvis."""
    until = time.monotonic() + SECONDS
    before: Area | None = None
    steady = 0
    while time.monotonic() < until:
        now = area_of(window)
        if _user.IsIconic(window) or _user.IsZoomed(window):
            _user.ShowWindowAsync(window, SW_SHOWNORMAL)
            before, steady = None, 0
        elif now:
            is_there = _is_near(now[:2], wanted[:2])
            is_whole = is_there and (not may_size or _is_near(now[2:], wanted[2:]))
            steady = steady + 1 if is_there and now == before else 0
            if steady >= (STEADY if is_whole else STEADY_IN_ANOTHER_SIZE):
                break
            if not is_whole:
                _ask_to_move(window, now, wanted, may_size)
            before = now
        time.sleep(LOOK_EVERY)
    now = area_of(window)
    return now[2] if now and not _user.IsZoomed(window) and _is_near(now[:2], wanted[:2]) else None


def _ask_to_move(window: int, seen: Area, wanted: Area, may_size: bool) -> None:
    # Around what can be seen of a window lies an edge that can't, and Windows counts it in.
    whole = wintypes.RECT()
    _user.GetWindowRect(window, ctypes.byref(whole))
    sides = (whole.left, whole.top, whole.right, whole.bottom)
    left, top, right, bottom = (to + side - at for to, side, at in zip(wanted, sides, seen, strict=True))
    flags = SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS | (0 if may_size else SWP_NOSIZE)
    _user.SetWindowPos(window, None, left, top, right - left, bottom - top, flags)


def _raise(window: int) -> None:
    """In front of the others, but not for good, and the keyboard stays where it is. One that is always on top stays so."""
    if _user.GetWindowLongW(window, GWL_EXSTYLE) & WS_EX_TOPMOST:
        return
    for place_in_row in (HWND_TOPMOST, HWND_NOTOPMOST):
        _user.SetWindowPos(window, place_in_row, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS)


def _is_near(one: tuple[int, ...], other: tuple[int, ...]) -> bool:
    return all(abs(a - b) <= CLOSE_ENOUGH for a, b in zip(one, other, strict=True))


@contextmanager
def _in_real_points() -> Iterator[None]:
    """Otherwise Windows gives other numbers for a screen with another scale."""
    before = _user.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE)
    try:
        yield
    finally:
        _user.SetThreadDpiAwarenessContext(before)
