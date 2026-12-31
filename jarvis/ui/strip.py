"""What the owner sees while Jarvis works in another app: a strip at the top of the screen, and a frame round the app.

Jarvis's own page can't show this, because the app may cover it. Neither of the two ever takes the focus.
"""

from __future__ import annotations

import ctypes
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import wintypes
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from jarvis import log

if TYPE_CHECKING:
    from jarvis.events import Event

# Sizes for a screen at 100 %. The colours are those of the page.
HEIGHT, LONGEST = 44, 560
MARGIN, GAP, LINE = 14, 8, 3
BUTTON_HEIGHT, BUTTON_PADDING, CORNER = 32, 14, 3
FONT_SIZE, NORMAL, SEMI_BOLD = 13, 400, 600
TEXT_FONT, BUTTON_FONT = ("Segoe UI", NORMAL), ("Bahnschrift", SEMI_BOLD)
TEXT, AMBER, BACKGROUND = 0xE6F0FA, 0xFFB02E, 0x02040A
# How much of the neon is in the strip, its buttons, one that is pressed, and their edges
FIELD, RAISED, PRESSED, EDGE = 0.08, 0.18, 0.34, 0.6

STOP, SHOW = 1, 2
CAPTIONS = {STOP: "Stop", SHOW: "Show Jarvis"}
UPDATE_MS = 100
CLASS = "Jarvis.Strip"
NORMAL_DPI = 96

WM_PAINT, WM_MOUSEACTIVATE, WM_DRAWITEM, WM_COMMAND, WM_TIMER = 0x0F, 0x21, 0x2B, 0x111, 0x113
WS_POPUP, WS_CHILD, WS_CLIPCHILDREN = 0x80000000, 0x40000000, 0x02000000
WS_EX_TOPMOST, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_LAYERED = 0x8, 0x20, 0x80, 0x80000
WS_EX_NOACTIVATE = 0x08000000
MA_NOACTIVATE = 3
BS_OWNERDRAW, ODS_SELECTED = 0xB, 0x1
LWA_ALPHA, OPAQUE = 0x2, 255
SW_HIDE = 0
SWP_NOZORDER, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x4, 0x10, 0x40
HWND_TOP, HWND_TOPMOST = 0, -1
GW_HWNDPREV, GWL_EXSTYLE = 3, -20
PRIMARY_SCREEN, NEAREST_SCREEN = 1, 2
PER_MONITOR_AWARE = -4
EXTENDED_FRAME_BOUNDS, CLOAKED = 9, 14
IDC_ARROW = 32512
IN_ONE_LINE = 0x4 | 0x20 | 0x800
DT_CENTER, DT_CALCRECT, DT_END_ELLIPSIS = 0x1, 0x400, 0x8000
TRANSPARENT, RGN_DIFF = 1, 4
DEFAULT_CHARSET, CLEARTYPE = 1, 5


class Strip:
    """Follows the event `hands`. Both windows live on a thread of their own, which is only there while they are."""

    def __init__(self, stop: Callable[[], None], show_jarvis: Callable[[], None], look: Callable[[], str]) -> None:
        self._actions = {STOP: stop, SHOW: show_jarvis}
        self._look = look
        self._lock = threading.Lock()
        self._now: Event | None = None
        self._is_running = False

    def push(self, event: Event) -> None:
        if event["type"] != "hands":
            return
        with self._lock:
            self._now = event if event["text"] else None
            if self._now and not self._is_running:
                self._is_running = True
                threading.Thread(target=self._run, name="strip", daemon=True).start()

    def _run(self) -> None:
        try:
            while self._is_wanted():
                _Windows(lambda: self._now, self._actions, self._look).run()
        except Exception:
            # It would only fail again, so there is no second try. "Stop" still works by voice and in Jarvis's window.
            log.error("strip")

    def _is_wanted(self) -> bool:
        with self._lock:
            self._is_running = self._now is not None
            return self._is_running


class _Look(NamedTuple):
    """What decides how the strip looks and where it is."""

    text: str
    asks: bool
    screen: tuple[int, int, int, int]
    dpi: int
    neon: int

    def px(self, size: int) -> int:
        return round(size * self.dpi / NORMAL_DPI)

    def tone(self, share: float) -> int:
        """The neon, faint in front of the background"""
        pairs = zip(self.neon.to_bytes(3, "big"), BACKGROUND.to_bytes(3, "big"))
        return int.from_bytes(bytes(round(neon * share + dark * (1 - share)) for neon, dark in pairs), "big")


class _Windows:
    """The strip and the frame, from the first text to the last."""

    def __init__(
        self, now: Callable[[], Event | None], actions: dict[int, Callable[[], None]], look: Callable[[], str]
    ) -> None:
        self._now = now
        self._actions = actions
        self._look_now = look
        self._strip = self._frame = 0
        self._buttons: dict[int, int] = {}
        self._look = _Look("", False, (0, 0, 0, 0), NORMAL_DPI, AMBER)
        self._text_ends = 0
        self._framed: tuple[int, int, int, int] | None = None
        self._failure: Exception | None = None

    def run(self) -> None:
        """Returns when there is nothing to show any more."""
        # Otherwise Windows would draw both for the first screen, and stretch them on any other.
        _user.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE)
        procedure = _Procedure(self._answer)
        arrow = _user.LoadCursorW(None, IDC_ARROW)
        kind = _Kind(ctypes.sizeof(_Kind), procedure=procedure, instance=_instance, cursor=arrow, name=CLASS)
        _made(_user.RegisterClassExW(ctypes.byref(kind)))
        try:
            self._make()
            message = wintypes.MSG()
            while _user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                _user.DispatchMessageW(ctypes.byref(message))
        finally:
            for window in (self._strip, self._frame):
                _user.DestroyWindow(window)
            _user.UnregisterClassW(CLASS, _instance)
        if self._failure:
            raise self._failure

    def _make(self) -> None:
        apart = WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        self._strip = _create(CLASS, "", WS_POPUP | WS_CLIPCHILDREN, apart | WS_EX_TOPMOST)
        # Clicks go through it to the app.
        self._frame = _create(CLASS, "", WS_POPUP, apart | WS_EX_LAYERED | WS_EX_TRANSPARENT)
        _user.SetLayeredWindowAttributes(self._frame, 0, OPAQUE, LWA_ALPHA)
        for number, caption in CAPTIONS.items():
            self._buttons[number] = _create("BUTTON", caption, WS_CHILD | BS_OWNERDRAW, 0, self._strip, number)
        self._update()
        _made(_user.SetTimer(self._strip, 1, UPDATE_MS, None))

    def _answer(self, window: int, message: int, first: int, second: int) -> int:
        """Windows calls this for everything that happens to the two windows."""
        try:
            if message == WM_TIMER:
                self._update()
            elif message == WM_PAINT:
                self._paint(window)
            elif message == WM_DRAWITEM:
                self._paint_button(_Item.from_address(second))
            elif message == WM_COMMAND:
                self._actions[first & 0xFFFF]()
            elif message == WM_MOUSEACTIVATE:
                return MA_NOACTIVATE
            else:
                return _user.DefWindowProcW(window, message, first, second)
        except Exception as error:
            self._failure = error
            _user.PostQuitMessage(0)
        return 0

    def _update(self) -> None:
        event = self._now()
        if event is None:
            _user.PostQuitMessage(0)
            return
        look = _Look(event["text"], event["asks"], *screen_of(event["window"]), _neon_of(self._look_now()))
        if look != self._look:
            self._look = look
            self._place_strip()
        self._place_frame(event["window"])

    def _place_strip(self) -> None:
        look, px = self._look, self._look.px
        _user.SetWindowTextW(self._strip, look.text)
        shown = [STOP, SHOW] if look.asks else [STOP]
        widths = [self._width(CAPTIONS[number], BUTTON_FONT) + 2 * px(BUTTON_PADDING) for number in shown]
        height, edge = px(HEIGHT), px(HEIGHT - BUTTON_HEIGHT) // 2
        needed = px(MARGIN) + self._width(look.text, TEXT_FONT) + sum(px(GAP) + width for width in widths) + edge
        width = min(needed, px(LONGEST))
        left, top, right, _ = look.screen
        place(self._strip, (left + right - width) // 2, top, width, height, HWND_TOPMOST)
        end = width - edge
        for number, button_width in zip(shown, widths):
            place(self._buttons[number], end - button_width, edge, button_width, px(BUTTON_HEIGHT))
            end -= button_width + px(GAP)
        self._text_ends = end
        for number in CAPTIONS.keys() - shown:
            _user.ShowWindow(self._buttons[number], SW_HIDE)
        for window in (self._strip, self._frame, *self._buttons.values()):
            _user.InvalidateRect(window, None, True)

    def _place_frame(self, window: int) -> None:
        """Directly above the app's window, and not above all others: what the owner puts in front stays there."""
        area = area_of(window)
        above = _user.GetWindow(window, GW_HWNDPREV) or HWND_TOP
        if above == self._frame and area == self._framed:
            return
        if area is None:
            _user.ShowWindow(self._frame, SW_HIDE)
        else:
            left, top, right, bottom = area
            if area != self._framed:
                _user.SetWindowRgn(self._frame, _ring(right - left, bottom - top, self._look.px(LINE)), True)
            behind = HWND_TOP if _is_topmost(above) and not _is_topmost(window) else above
            place(self._frame, left, top, right - left, bottom - top, None if above == self._frame else behind)
        self._framed = area

    def _paint(self, window: int) -> None:
        look, px = self._look, self._look.px
        signal = AMBER if look.asks else look.neon
        with _painting(window) as (device, area):
            if window == self._frame:
                _fill(device, area, signal)
                return
            _fill(device, area, look.tone(FIELD))
            line = area.bottom - px(LINE)
            _fill(device, wintypes.RECT(0, line, area.right, area.bottom), signal)
            text = wintypes.RECT(px(MARGIN), 0, self._text_ends, line)
            colour = AMBER if look.asks else TEXT
            _write(device, look.text, TEXT_FONT, look.dpi, text, IN_ONE_LINE | DT_END_ELLIPSIS, colour)

    def _paint_button(self, item: _Item) -> None:
        px, tone, area = self._look.px, self._look.tone, item.area
        _fill(item.device, area, tone(FIELD))
        pen = _gdi.CreatePen(0, px(1), _bgr(tone(EDGE)))
        brush = _gdi.CreateSolidBrush(_bgr(tone(PRESSED if item.state & ODS_SELECTED else RAISED)))
        with _using(item.device, pen, brush):
            _gdi.RoundRect(item.device, 0, 0, area.right, area.bottom, px(2 * CORNER), px(2 * CORNER))
        _write(item.device, CAPTIONS[item.number], BUTTON_FONT, self._look.dpi, area, IN_ONE_LINE | DT_CENTER, TEXT)

    def _width(self, text: str, font: tuple[str, int]) -> int:
        area = wintypes.RECT()
        device = _user.GetDC(self._strip)
        _write(device, text, font, self._look.dpi, area, IN_ONE_LINE | DT_CALCRECT)
        _user.ReleaseDC(self._strip, device)
        return area.right


@cache
def _neon_of(look: str) -> int:
    """The colours stand in the page's styles and nowhere else."""
    styles = Path(__file__).with_name("page.css").read_text(encoding="utf-8")
    found = re.search(rf'\[data-look="{look}"\] \{{ --neon: #([0-9A-F]{{6}});', styles)
    return int(found[1], 16) if found else AMBER


def screen_of(window: int) -> tuple[tuple[int, int, int, int], int]:
    """The part of its screen that the taskbar leaves free, and the scale there."""
    # The app may have closed its window a moment ago.
    screen = _user.MonitorFromWindow(window, NEAREST_SCREEN) or _user.MonitorFromWindow(None, PRIMARY_SCREEN)
    about = _Screen(ctypes.sizeof(_Screen))
    _made(_user.GetMonitorInfoW(screen, ctypes.byref(about)))
    dpi = wintypes.UINT(NORMAL_DPI)
    _shcore.GetDpiForMonitor(screen, 0, ctypes.byref(dpi), ctypes.byref(wintypes.UINT()))
    return _sides(about.free), dpi.value


def area_of(window: int) -> tuple[int, int, int, int] | None:
    """None while nobody can see the window, because it is gone, minimised or on another desktop."""
    hidden, area = wintypes.DWORD(), wintypes.RECT()
    _dwm.DwmGetWindowAttribute(window, CLOAKED, ctypes.byref(hidden), ctypes.sizeof(hidden))
    failed = _dwm.DwmGetWindowAttribute(window, EXTENDED_FRAME_BOUNDS, ctypes.byref(area), ctypes.sizeof(area))
    if failed or hidden.value or _user.IsIconic(window) or not _user.IsWindowVisible(window):
        return None
    return _sides(area)


def _sides(area: wintypes.RECT) -> tuple[int, int, int, int]:
    return area.left, area.top, area.right, area.bottom


def _is_topmost(window: int) -> bool:
    return bool(_user.GetWindowLongW(window, GWL_EXSTYLE) & WS_EX_TOPMOST)


def _create(kind: str, title: str, style: int, more: int, parent: int | None = None, number: int | None = None) -> int:
    return _made(_user.CreateWindowExW(more, kind, title, style, 0, 0, 0, 0, parent, number, _instance, None))


def _made(result: int) -> int:
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())
    return result


def place(window: int, left: int, top: int, width: int, height: int, behind: int | None = None) -> None:
    """Shows a window there. behind: the one above it, or None if that stays as it is."""
    flags = SWP_NOACTIVATE | SWP_SHOWWINDOW | (SWP_NOZORDER if behind is None else 0)
    _user.SetWindowPos(window, behind, left, top, width, height, flags)


def _ring(width: int, height: int, line: int) -> int:
    ring = _gdi.CreateRectRgn(0, 0, width, height)
    hole = _gdi.CreateRectRgn(line, line, width - line, height - line)
    _gdi.CombineRgn(ring, ring, hole, RGN_DIFF)
    _gdi.DeleteObject(hole)
    return ring


@contextmanager
def _painting(window: int) -> Iterator[tuple[int, wintypes.RECT]]:
    paint, area = _Paint(), wintypes.RECT()
    device = _user.BeginPaint(window, ctypes.byref(paint))
    try:
        _user.GetClientRect(window, ctypes.byref(area))
        yield device, area
    finally:
        _user.EndPaint(window, ctypes.byref(paint))


@contextmanager
def _using(device: int, *tools: int) -> Iterator[None]:
    """Takes fonts, pens or brushes for a while, and throws them away."""
    before = [_gdi.SelectObject(device, tool) for tool in tools]
    try:
        yield
    finally:
        for tool, old in zip(tools, before):
            _gdi.SelectObject(device, old)
            _gdi.DeleteObject(tool)


def _fill(device: int, area: wintypes.RECT, colour: int) -> None:
    brush = _gdi.CreateSolidBrush(_bgr(colour))
    _user.FillRect(device, ctypes.byref(area), brush)
    _gdi.DeleteObject(brush)


def _write(
    device: int, text: str, font: tuple[str, int], dpi: int, area: wintypes.RECT, how: int, colour: int = TEXT
) -> None:
    name, weight = font
    height = -round(FONT_SIZE * dpi / NORMAL_DPI)
    letters = _gdi.CreateFontW(height, 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE, 0, name)
    with _using(device, letters):
        _gdi.SetTextColor(device, _bgr(colour))
        _gdi.SetBkMode(device, TRANSPARENT)
        _user.DrawTextW(device, text, -1, ctypes.byref(area), how)


def _bgr(colour: int) -> int:
    """Windows writes blue first."""
    return int.from_bytes(colour.to_bytes(3, "little"), "big")


_Procedure = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class _Kind(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.UINT),
        ("style", wintypes.UINT),
        ("procedure", _Procedure),
        ("class_extra", ctypes.c_int),
        ("window_extra", ctypes.c_int),
        ("instance", wintypes.HINSTANCE),
        ("icon", wintypes.HICON),
        ("cursor", wintypes.HANDLE),
        ("background", wintypes.HBRUSH),
        ("menu", wintypes.LPCWSTR),
        ("name", wintypes.LPCWSTR),
        ("small_icon", wintypes.HICON),
    ]


class _Paint(ctypes.Structure):
    _fields_ = [
        ("device", wintypes.HDC),
        ("erase", wintypes.BOOL),
        ("area", wintypes.RECT),
        ("restore", wintypes.BOOL),
        ("update", wintypes.BOOL),
        ("reserved", wintypes.BYTE * 32),
    ]


class _Item(ctypes.Structure):
    _fields_ = [
        ("kind", wintypes.UINT),
        ("number", wintypes.UINT),
        ("entry", wintypes.UINT),
        ("action", wintypes.UINT),
        ("state", wintypes.UINT),
        ("window", wintypes.HWND),
        ("device", wintypes.HDC),
        ("area", wintypes.RECT),
        ("data", ctypes.c_size_t),
    ]


class _Screen(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("whole", wintypes.RECT),
        ("free", wintypes.RECT),
        ("flags", wintypes.DWORD),
    ]


def library(name: str, **functions: tuple[Any, ...]) -> ctypes.WinDLL:
    """functions: what each of them gives back, and then what it takes. ctypes would cut handles down to 32 bits."""
    library = ctypes.WinDLL(name, use_last_error=True)
    for function, (gives, *takes) in functions.items():
        getattr(library, function).restype = gives
        getattr(library, function).argtypes = takes
    return library


_WINDOW, _DEVICE, _THING, _AT = wintypes.HWND, wintypes.HDC, wintypes.HANDLE, ctypes.c_void_p
_INT, _UINT, _BOOL, _NAME = ctypes.c_int, wintypes.UINT, wintypes.BOOL, wintypes.LPCWSTR
_FIRST, _SECOND, _RESULT = wintypes.WPARAM, wintypes.LPARAM, ctypes.c_ssize_t

_user = library(
    "user32",
    RegisterClassExW=(wintypes.ATOM, _AT),
    UnregisterClassW=(_BOOL, _NAME, _THING),
    CreateWindowExW=(_WINDOW, _UINT, _NAME, _NAME, _UINT, *[_INT] * 4, _WINDOW, _THING, _THING, _AT),
    DestroyWindow=(_BOOL, _WINDOW),
    DefWindowProcW=(_RESULT, _WINDOW, _UINT, _FIRST, _SECOND),
    GetMessageW=(_INT, _AT, _WINDOW, _UINT, _UINT),
    DispatchMessageW=(_RESULT, _AT),
    PostQuitMessage=(None, _INT),
    SetTimer=(_FIRST, _WINDOW, _FIRST, _UINT, _AT),
    SetWindowTextW=(_BOOL, _WINDOW, _NAME),
    SetWindowPos=(_BOOL, _WINDOW, _WINDOW, *[_INT] * 4, _UINT),
    ShowWindow=(_BOOL, _WINDOW, _INT),
    IsWindowVisible=(_BOOL, _WINDOW),
    IsIconic=(_BOOL, _WINDOW),
    GetWindow=(_WINDOW, _WINDOW, _UINT),
    GetWindowLongW=(_INT, _WINDOW, _INT),
    SetWindowRgn=(_INT, _WINDOW, _THING, _BOOL),
    SetLayeredWindowAttributes=(_BOOL, _WINDOW, _UINT, wintypes.BYTE, _UINT),
    SetThreadDpiAwarenessContext=(_THING, _THING),
    LoadCursorW=(_THING, _THING, _AT),
    MonitorFromWindow=(_THING, _WINDOW, _UINT),
    GetMonitorInfoW=(_BOOL, _THING, _AT),
    GetClientRect=(_BOOL, _WINDOW, _AT),
    InvalidateRect=(_BOOL, _WINDOW, _AT, _BOOL),
    BeginPaint=(_DEVICE, _WINDOW, _AT),
    EndPaint=(_BOOL, _WINDOW, _AT),
    GetDC=(_DEVICE, _WINDOW),
    ReleaseDC=(_INT, _WINDOW, _DEVICE),
    FillRect=(_INT, _DEVICE, _AT, _THING),
    DrawTextW=(_INT, _DEVICE, _NAME, _INT, _AT, _UINT),
)
_gdi = library(
    "gdi32",
    CreateFontW=(_THING, *[_INT] * 5, *[_UINT] * 8, _NAME),
    CreateSolidBrush=(_THING, _UINT),
    CreatePen=(_THING, _INT, _INT, _UINT),
    CreateRectRgn=(_THING, *[_INT] * 4),
    CombineRgn=(_INT, _THING, _THING, _THING, _INT),
    SelectObject=(_THING, _DEVICE, _THING),
    DeleteObject=(_BOOL, _THING),
    SetTextColor=(_UINT, _DEVICE, _UINT),
    SetBkMode=(_INT, _DEVICE, _INT),
    RoundRect=(_BOOL, _DEVICE, *[_INT] * 6),
)
_dwm = library("dwmapi", DwmGetWindowAttribute=(_INT, _WINDOW, _UINT, _AT, _UINT))
_shcore = library("shcore", GetDpiForMonitor=(_INT, _THING, _INT, _AT, _AT))
_instance = library("kernel32", GetModuleHandleW=(_THING, _NAME)).GetModuleHandleW(None)
