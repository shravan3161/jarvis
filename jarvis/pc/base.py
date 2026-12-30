"""What Jarvis can do with the PC. windows.py does it, dry_run.py only writes it down."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pathlib import Path

    from jarvis.cancel import CancelToken


@dataclass(frozen=True)
class AppEntry:
    name: str
    app_id: str


@dataclass(frozen=True)
class WindowInfo:
    handle: int
    title: str
    program: str
    description: str


@dataclass(frozen=True)
class ChildResult:
    """How a child process ended. The code is None when it was stopped because its time was over."""

    code: int | None
    out: str
    err: str
    timed_out: bool
    seconds: float


class PcProblem(Exception):
    """Windows couldn't do it. The message is one plain sentence."""


class Pc(Protocol):
    def installed_apps(self) -> list[AppEntry]: ...

    def open_app(self, app: AppEntry) -> None: ...

    def windows(self) -> list[WindowInfo]: ...

    def close_window(self, handle: int) -> None: ...

    def bring_to_front(self, handle: int) -> bool:
        """Also when it is minimised. Returns whether it is in front now."""
        ...

    def open_url(self, url: str) -> None: ...

    def open_path(self, path: Path) -> None: ...

    def volume(self) -> tuple[int, bool]:
        """Percent, and whether it is muted."""
        ...

    def set_volume(self, percent: int) -> None: ...

    def set_muted(self, muted: bool) -> None: ...

    def brightness(self) -> int | None:
        """Percent, or None for a screen whose brightness Windows can't change."""
        ...

    def set_brightness(self, percent: int) -> None: ...

    def media_key(self, action: str) -> None: ...

    def lock(self) -> None: ...

    def power(self, action: str) -> None:
        """Shuts down, restarts or sleeps at once. The countdown before it is in power.py."""
        ...

    def starts_with_windows(self) -> bool:
        """Whether Windows opens Jarvis when the owner signs in."""
        ...

    def start_with_windows(self, on: bool) -> None: ...

    def screenshot(self) -> bytes:
        """The main screen as a JPEG."""
        ...

    def camera_picture(self, token: CancelToken) -> bytes:
        """What the camera sees at this moment, as a JPEG."""
        ...

    def clipboard_text(self) -> str | None: ...

    def copy_text(self, text: str, html: str = "") -> None:
        """Puts this text on the clipboard, in the place of whatever is there. html: the same with headings and tables,
        for programs such as Word."""
        ...

    def recycle(self, path: Path) -> None: ...

    def bin_content(self) -> tuple[int, int]:
        """How many things lie in the Recycle Bin, and how many bytes that is."""
        ...

    def empty_bin(self) -> None:
        """For good, and without a question of its own."""
        ...

    def open_in_windows(self, address: str) -> None:
        """Opens a part of Windows, such as ms-settings:network or shell:RecycleBinFolder."""
        ...

    def app_icon(self, app: AppEntry) -> bytes | None:
        """The picture of an app as a PNG."""
        ...

    def powershell(self, script: str, seconds: int, token: CancelToken) -> ChildResult: ...

    def python(self, code: str, seconds: int, token: CancelToken) -> ChildResult: ...
