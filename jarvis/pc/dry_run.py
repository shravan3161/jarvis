"""A PC for trial runs. It writes down what would have happened and touches nothing."""

from __future__ import annotations

import json
import shutil
import threading
from datetime import datetime
from io import BytesIO
from typing import TYPE_CHECKING

from jarvis.pc.base import AppEntry, ChildResult, WindowInfo
from jarvis.store import unused

if TYPE_CHECKING:
    from pathlib import Path

    from jarvis.cancel import CancelToken
    from jarvis.paths import Paths

APPS = (
    "Calculator",
    "Microsoft Edge",
    "Notepad",
    "Spotify",
    "Visual Studio 2022",
    "Visual Studio Code",
    "Word",
)
NOTEPAD = WindowInfo(1, "notes.txt - Notepad", "notepad.exe", "Notepad")
SPOTIFY = WindowInfo(2, "Spotify Free", "spotify.exe", "Spotify")
SCREEN = (1280, 720)


class DryRunPc:
    def __init__(self, paths: Paths) -> None:
        self._paths = paths
        self._windows = [NOTEPAD, SPOTIFY]
        self._volume = 50
        self._muted = False
        self._brightness = 50
        self._starts_with_windows = False
        self._copied = "dry run clipboard"
        self._in_bin = 3, 4_500_000
        # Two that write at the same time would spoil each other's line.
        self._lock = threading.Lock()

    def installed_apps(self) -> list[AppEntry]:
        self._note("installed_apps")
        return [AppEntry(name, f"DryRun.{name.replace(' ', '')}") for name in APPS]

    def open_app(self, app: AppEntry) -> None:
        self._note("open_app", app=app.name)
        handle = max((window.handle for window in self._windows), default=0) + 1
        self._windows.append(WindowInfo(handle, app.name, f"{app.name.lower()}.exe", app.name))

    def windows(self) -> list[WindowInfo]:
        self._note("windows")
        return list(self._windows)

    def close_window(self, handle: int) -> None:
        """Notepad stays open, as if it asked whether to save."""
        self._note("close_window", handle=handle)
        self._windows = [window for window in self._windows if window.handle != handle or window is NOTEPAD]

    def bring_to_front(self, handle: int) -> bool:
        self._note("bring_to_front", handle=handle)
        return True

    def open_url(self, url: str) -> None:
        self._note("open_url", url=url)

    def open_path(self, path: Path) -> None:
        self._note("open_path", path=str(path))

    def volume(self) -> tuple[int, bool]:
        self._note("volume")
        return self._volume, self._muted

    def set_volume(self, percent: int) -> None:
        self._note("set_volume", percent=percent)
        self._volume = percent

    def set_muted(self, muted: bool) -> None:
        self._note("set_muted", muted=muted)
        self._muted = muted

    def brightness(self) -> int | None:
        self._note("brightness")
        return self._brightness

    def set_brightness(self, percent: int) -> None:
        self._note("set_brightness", percent=percent)
        self._brightness = percent

    def media_key(self, action: str) -> None:
        self._note("media_key", action=action)

    def lock(self) -> None:
        self._note("lock")

    def power(self, action: str) -> None:
        self._note("power", action=action)

    def starts_with_windows(self) -> bool:
        self._note("starts_with_windows")
        return self._starts_with_windows

    def start_with_windows(self, on: bool) -> None:
        self._note("start_with_windows", on=on)
        self._starts_with_windows = on

    def screenshot(self) -> bytes:
        self._note("screenshot")
        return _drawn("DRY RUN")

    def camera_picture(self, token: CancelToken) -> bytes:
        self._note("camera_picture")
        return _drawn("DRY RUN CAMERA")

    def clipboard_text(self) -> str | None:
        self._note("clipboard_text")
        return self._copied

    def copy_text(self, text: str, html: str = "") -> None:
        self._note("copy_text", text=text, html=html)
        self._copied = text

    def recycle(self, path: Path) -> None:
        self._note("recycle", path=str(path))
        bin_folder = self._paths.data / "recycled"
        bin_folder.mkdir(parents=True, exist_ok=True)
        shutil.move(path, unused(bin_folder / path.name))

    def bin_content(self) -> tuple[int, int]:
        self._note("bin_content")
        return self._in_bin

    def empty_bin(self) -> None:
        self._note("empty_bin")
        self._in_bin = 0, 0

    def open_in_windows(self, address: str) -> None:
        self._note("open_in_windows", address=address)

    def app_icon(self, app: AppEntry) -> bytes | None:
        self._note("app_icon", app=app.name)
        return None

    def powershell(self, script: str, seconds: int, token: CancelToken) -> ChildResult:
        self._note("powershell", script=script, seconds=seconds)
        return _not_started()

    def python(self, code: str, seconds: int, token: CancelToken) -> ChildResult:
        self._note("python", code=code, seconds=seconds)
        return _not_started()

    def _note(self, name: str, /, **args: str | int | bool) -> None:
        line = {"time": datetime.now().isoformat(timespec="milliseconds"), "action": name, "args": args}
        with self._lock, open(self._paths.dry_run_log, "a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")


def _drawn(words: str) -> bytes:
    from PIL import Image, ImageDraw

    picture = Image.new("RGB", SCREEN, "#0B1520")
    middle = (SCREEN[0] // 2, SCREEN[1] // 2)
    ImageDraw.Draw(picture).text(middle, words, fill="#DCE8F2", anchor="mm", font_size=96)
    file = BytesIO()
    picture.save(file, "JPEG", quality=85)
    return file.getvalue()


def _not_started() -> ChildResult:
    return ChildResult(0, "(dry run: not started)", "", False, 0.0)
