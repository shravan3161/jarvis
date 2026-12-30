"""The real PC: apps, sound, brightness, power, screen, clipboard and the Recycle Bin."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
import time
import winreg
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

import psutil

from jarvis import log, pictures
from jarvis.cancel import Cancelled, CancelToken, run_blocking
from jarvis.paths import known_folder
from jarvis.pc import startup
from jarvis.pc.base import AppEntry, ChildResult, PcProblem, WindowInfo
from jarvis.pc.child import child_environment, run_child, work_folder

if TYPE_CHECKING:
    from jarvis.paths import Paths

T = TypeVar("T")

APPS_SECONDS = 20
BRIGHTNESS_SECONDS = 5
CLIPBOARD_TRIES = 5
CLIPBOARD_PAUSE = 0.1

NO_SOUND = "Windows has no sound output to control."
NO_APPS = "Windows didn't say which apps are installed."
NO_ANSWER = "Windows didn't answer. Nothing was changed."
MEDIA_KEYS = {"next": 0xB0, "previous": 0xB1, "stop": 0xB2, "play_pause": 0xB3}
SHELL_WINDOWS = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
STORE_APP_FRAME = "ApplicationFrameWindow"

KEY_UP = 0x2
WM_CLOSE = 0x10
ACCESS_DENIED = 5
NO_APP_FOR_FILE = 1155
GW_OWNER = 4
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_APPWINDOW = 0x40000
DWMWA_CLOAKED = 14
CF_UNICODETEXT = 13
MOVABLE = 0x2
# How programs hand each other text with headings and tables. The numbers count bytes from the very beginning.
HTML_HEAD = "Version:0.9\r\nStartHTML:{:010}\r\nEndHTML:{:010}\r\nStartFragment:{:010}\r\nEndFragment:{:010}\r\n"
HTML_AROUND = "<html><body>\r\n<!--StartFragment-->", "<!--EndFragment-->\r\n</body></html>"
# A window that only gets messages and is never seen
ONLY_MESSAGES = -3
FIXED_DRIVE = 3
ADJUST_AND_QUERY = 0x28
ENABLED = 0x2
MEGABYTE = 1024**2
# Empties the bin without asking again and without a window that shows how far it is. The sound stays.
NO_QUESTION = 0x1 | 0x2
WAS_EMPTY = 0x8000FFFF

BIN_SETTINGS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume"
HARDWARE = r"winmgmts:\\.\root\WMI"
# What Windows answers on a PC without a built-in screen
NOT_SUPPORTED = 0x8004100C - 2**32
# What it answers on a PC without a loudspeaker
NOT_FOUND = 0x80070490 - 2**32
# Keeps letters that aren't English, and the exit code of the script.
RUN_SCRIPT = (
    "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); $OutputEncoding = [Console]::OutputEncoding; "
    "$ProgressPreference = 'SilentlyContinue'; & '{script}'; exit $LASTEXITCODE"
)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_user32.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
_user32.EnumChildWindows.argtypes = [wintypes.HWND, _EnumProc, wintypes.LPARAM]
_user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetWindow.restype = wintypes.HWND
_user32.OpenClipboard.argtypes = _user32.DestroyWindow.argtypes = [wintypes.HWND]
_user32.GetClipboardData.restype = _user32.SetClipboardData.restype = wintypes.HANDLE
_user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU,
    wintypes.HINSTANCE, wintypes.LPVOID,
]  # fmt: skip
_user32.CreateWindowExW.restype = wintypes.HWND
_kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
_kernel32.GlobalLock.argtypes = _kernel32.GlobalUnlock.argtypes = _kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalLock.restype = wintypes.LPVOID
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class WindowsPc:
    def __init__(self, paths: Paths) -> None:
        self._paths = paths
        self._environment = child_environment(paths, dry_run=False)
        self._powershell = known_folder("windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"

    def installed_apps(self) -> list[AppEntry]:
        apps = _ask_com(_list_apps, APPS_SECONDS, NO_APPS)
        return [app for app in apps if app.name and not _is_link_or_uninstaller(app)]

    def open_app(self, app: AppEntry) -> None:
        try:
            os.startfile(f"shell:AppsFolder\\{app.app_id}")
        except OSError as error:
            raise PcProblem(f"Windows couldn't open {app.name}.") from error

    def windows(self) -> list[WindowInfo]:
        """The windows an owner would call open: with a title, and on the taskbar."""
        found = []
        for handle in top_windows():
            title, process_id = title_of(handle), process_of(handle)
            if title and process_id != os.getpid() and is_on_taskbar(handle):
                program = program_path(process_id)
                found.append(WindowInfo(handle, title, program.name, description_of(program)))
        return found

    def close_window(self, handle: int) -> None:
        if not _user32.PostMessageW(wintypes.HWND(handle), WM_CLOSE, 0, 0) and ctypes.get_last_error() == ACCESS_DENIED:
            raise PcProblem("Windows doesn't let Jarvis close that window, because its program runs as administrator.")

    def bring_to_front(self, handle: int) -> bool:
        # Not at the top, because that module takes from this one.
        from jarvis.hands import desk

        if desk.front_window() != handle:
            desk.bring_to_front(handle)
        if desk.front_window() != handle:
            desk.push_to_front(handle)
        return desk.front_window() == handle

    def open_url(self, url: str) -> None:
        try:
            os.startfile(url)
        except OSError as error:
            raise PcProblem("Windows couldn't open the browser.") from error

    def open_path(self, path: Path) -> None:
        # For a file "README", Windows starts a README.exe or README.bat next to it. What has a space in it is no ending.
        if not path.is_dir() and not re.search(r"\.[^. ]+$", path.name):
            raise PcProblem(f"No app on this PC opens files like {path.name}.")
        try:
            # Without a backslash behind the folder "holiday", Windows starts a holiday.exe or holiday.bat next to it.
            os.startfile(os.path.join(path, "") if path.is_dir() else path)
        except OSError as error:
            if error.winerror == NO_APP_FOR_FILE:
                raise PcProblem(f"No app on this PC opens files like {path.name}.") from error
            raise PcProblem(f"Windows couldn't open {path}.") from error

    def volume(self) -> tuple[int, bool]:
        level, muted = _with_sound(lambda sound: (sound.GetMasterVolumeLevelScalar(), sound.GetMute()))
        return round(level * 100), bool(muted)

    def set_volume(self, percent: int) -> None:
        _with_sound(lambda sound: sound.SetMasterVolumeLevelScalar(percent / 100, None))

    def set_muted(self, muted: bool) -> None:
        _with_sound(lambda sound: sound.SetMute(muted, None))

    def brightness(self) -> int | None:
        return _ask_com(_read_brightness, BRIGHTNESS_SECONDS, NO_ANSWER)

    def set_brightness(self, percent: int) -> None:
        _ask_com(lambda: _change_brightness(percent), BRIGHTNESS_SECONDS, NO_ANSWER)

    def media_key(self, action: str) -> None:
        key = MEDIA_KEYS[action]
        _user32.keybd_event(key, 0, 0, None)
        _user32.keybd_event(key, 0, KEY_UP, None)

    def lock(self) -> None:
        if not _user32.LockWorkStation():
            raise PcProblem("Windows didn't let Jarvis lock the PC.")

    def power(self, action: str) -> None:
        if action == "sleep":
            _allow_shutdown()
            if not ctypes.WinDLL("powrprof").SetSuspendState(0, 0, 0):
                raise PcProblem("Windows didn't put the PC to sleep.")
            return
        shutdown = known_folder("windows") / "System32" / "shutdown.exe"
        # Without /f, so that a program with unsaved work can still hold it up.
        switch = {"shut_down": "/s", "restart": "/r"}[action]
        ended = subprocess.run([shutdown, switch, "/t", "0"], creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        if ended.returncode:
            raise PcProblem("Windows didn't shut the PC down.")

    def starts_with_windows(self) -> bool:
        return startup.is_on(self._paths)

    def start_with_windows(self, on: bool) -> None:
        startup.turn(self._paths, on)

    def screenshot(self) -> bytes:
        from PIL import ImageGrab

        try:
            return pictures.pack(ImageGrab.grab().convert("RGB"))
        except OSError as error:
            raise PcProblem("Windows didn't let Jarvis take a picture of the screen.") from error

    def camera_picture(self, token: CancelToken) -> bytes:
        from jarvis.pc.camera import take_picture

        return take_picture(self._paths, token)

    def clipboard_text(self) -> str | None:
        with _open_clipboard():
            handle = _user32.GetClipboardData(CF_UNICODETEXT)
            address = _kernel32.GlobalLock(handle) if handle else None
            if not address:
                return None
            try:
                return ctypes.wstring_at(address)
            finally:
                _kernel32.GlobalUnlock(handle)

    def copy_text(self, text: str, html: str = "") -> None:
        # Notepad and most others expect the line ends of Windows, and a zero ends the text for all of them.
        lines = text.replace("\0", "").replace("\r\n", "\n").replace("\n", "\r\n")
        kinds = {CF_UNICODETEXT: f"{lines}\0".encode("utf-16-le", "replace")}
        if html:
            kinds[_user32.RegisterClipboardFormatW("HTML Format")] = _as_clipboard_html(html)
        # Without a window of its own, whoever has emptied the clipboard may not put anything there.
        window = _user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, ONLY_MESSAGES, None, None, None)
        try:
            with _open_clipboard(window):
                _user32.EmptyClipboard()
                for kind, data in kinds.items():
                    _put_on_clipboard(kind, data)
        finally:
            _user32.DestroyWindow(window)

    def recycle(self, path: Path) -> None:
        import send2trash

        reason = why_not_recycle(path)
        if reason:
            raise PcProblem(reason)
        try:
            send2trash.send2trash(path)
        except OSError:
            pass
        if os.path.lexists(path):
            raise PcProblem(f"Windows wouldn't move {path} to the Recycle Bin.")

    def bin_content(self) -> tuple[int, int]:
        found = _BinContent(ctypes.sizeof(_BinContent))
        if ctypes.WinDLL("shell32").SHQueryRecycleBinW(None, ctypes.byref(found)):
            raise PcProblem("Windows doesn't say what is in the Recycle Bin.")
        return found.items, found.bytes

    def empty_bin(self) -> None:
        empty = ctypes.WinDLL("shell32").SHEmptyRecycleBinW
        empty.restype = wintypes.DWORD
        if empty(None, None, NO_QUESTION) not in (0, WAS_EMPTY):
            raise PcProblem("Windows couldn't empty the Recycle Bin. A file in it may be in use.")

    def open_in_windows(self, address: str) -> None:
        try:
            os.startfile(address)
        except OSError as error:
            raise PcProblem("Windows couldn't open that.") from error

    def app_icon(self, app: AppEntry) -> bytes | None:
        from jarvis.pc import icons

        try:
            return icons.icon_of(app.app_id)
        except OSError:
            return None

    def powershell(self, script: str, seconds: int, token: CancelToken) -> ChildResult:
        with work_folder(self._paths) as folder:
            file = folder / "script.ps1"
            file.write_bytes(script.encode("utf-8-sig"))
            command = RUN_SCRIPT.replace("{script}", str(file).replace("'", "''"))
            options = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command]
            return run_child([str(self._powershell), *options], folder, self._environment, seconds, token)

    def python(self, code: str, seconds: int, token: CancelToken) -> ChildResult:
        with work_folder(self._paths) as folder:
            # With the mark in front, a line that names another encoding can't turn a comment into code.
            (folder / "main.py").write_bytes(code.encode("utf-8-sig"))
            args = [str(self._paths.python), "-I", "-X", "utf8", "main.py"]
            return run_child(args, folder, self._environment, seconds, token)


def why_not_recycle(path: Path) -> str:
    """Why Windows would delete this for good, without a word, instead of moving it to the Recycle Bin. Or ""."""
    drive = path.anchor
    if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(drive)) != FIXED_DRIVE:
        return (
            f"{path} is on a drive that has no Recycle Bin, so Jarvis won't delete it. "
            "The owner can do that in File Explorer."
        )
    settings = _bin_settings(drive)
    if settings.get("NukeOnDelete") == 1:
        return f"The Recycle Bin is switched off for that drive, so Jarvis won't delete {path}."
    limit = settings.get("MaxCapacity")
    if limit is not None and _is_larger(path, limit * MEGABYTE):
        return f"{path} is too big for the Recycle Bin, so Jarvis won't delete it."
    return ""


def _bin_settings(drive: str) -> dict[str, int]:
    """What the owner has set for the Recycle Bin of a drive. What isn't there counts as normal."""
    volume = ctypes.create_unicode_buffer(60)
    ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(ctypes.c_wchar_p(drive), volume, len(volume))
    volume_id = volume.value.removeprefix("\\\\?\\Volume").rstrip("\\")
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{BIN_SETTINGS}\\{volume_id}") as key:
            for name in ("NukeOnDelete", "MaxCapacity"):
                try:
                    found[name] = winreg.QueryValueEx(key, name)[0]
                except OSError:
                    continue
    except OSError:
        pass
    return found


def _is_larger(path: Path, limit: int) -> bool:
    total = 0
    for size in _sizes(path):
        total += size
        if total > limit:
            return True
    return False


def _sizes(path: Path) -> Iterator[int]:
    """The sizes of a file, or of all files in a folder. Links are not followed."""
    if not path.is_dir() or path.is_symlink() or path.is_junction():
        yield path.lstat().st_size
        return
    for folder, _, names in os.walk(path):
        for name in names:
            try:
                yield os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                continue


def _put_on_clipboard(kind: int, data: bytes) -> None:
    memory = _kernel32.GlobalAlloc(MOVABLE, len(data))
    address = _kernel32.GlobalLock(memory) if memory else None
    if not address:
        raise PcProblem("There isn't enough memory to copy that.")
    ctypes.memmove(address, data, len(data))
    _kernel32.GlobalUnlock(memory)
    # From then on the memory belongs to Windows, but not when it has said no.
    if not _user32.SetClipboardData(kind, memory):
        _kernel32.GlobalFree(memory)
        raise PcProblem("Windows didn't let Jarvis copy that. Try it again.")


def _as_clipboard_html(html: str) -> bytes:
    before, after = (part.encode() for part in HTML_AROUND)
    middle = html.replace("\0", "").encode("utf-8", "replace")
    begins = len(HTML_HEAD.format(0, 0, 0, 0))
    ends = begins + len(before) + len(middle)
    head = HTML_HEAD.format(begins, ends + len(after), begins + len(before), ends)
    return head.encode() + before + middle + after + b"\0"


@contextmanager
def _open_clipboard(window: int | None = None) -> Iterator[None]:
    for _ in range(CLIPBOARD_TRIES):
        if _user32.OpenClipboard(window):
            break
        time.sleep(CLIPBOARD_PAUSE)
    else:
        raise PcProblem("Another program is using the clipboard right now.")
    try:
        yield
    finally:
        _user32.CloseClipboard()


def _ask_com(ask: Callable[[], T], seconds: float, problem: str) -> T:
    """Asks a part of Windows that may take its time or never answer, so it gets a thread and a time limit of its own."""

    def guarded() -> list[T]:
        try:
            return [ask()]
        except Exception:
            log.error("ask-windows")
        # Not raised above: the exception would keep COM objects alive longer than this thread.
        return []

    token = CancelToken()
    alarm = threading.Timer(seconds, token.cancel)
    alarm.daemon = True
    alarm.start()
    try:
        answer = run_blocking(guarded, token, "ask-windows")
    except Cancelled:
        log.event("problem", where="ask-windows", seconds=seconds)
        answer = []
    finally:
        alarm.cancel()
    if not answer:
        raise PcProblem(problem)
    return answer[0]


def _list_apps() -> list[AppEntry]:
    """Everything in the start menu, as File Explorer shows it in the folder of all apps."""
    from comtypes.client import CreateObject

    folder = CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder")
    return [AppEntry(item.Name, item.Path) for item in folder.Items()]


def _read_brightness() -> int | None:
    screen = _built_in_screen("WmiMonitorBrightness")
    return None if screen is None else screen.Properties_.Item("CurrentBrightness").Value


def _change_brightness(percent: int) -> None:
    screen = _built_in_screen("WmiMonitorBrightnessMethods")
    values = screen.Methods_.Item("WmiSetBrightness").InParameters.SpawnInstance_()
    values.Properties_.Item("Timeout").Value = 0
    values.Properties_.Item("Brightness").Value = percent
    screen.ExecMethod_("WmiSetBrightness", values)


def _built_in_screen(kind: str) -> Any:
    """The first screen whose brightness Windows can change, or None."""
    from comtypes import COMError
    from comtypes.client import CoGetObject

    hardware = CoGetObject(HARDWARE, dynamic=True)
    try:
        return next(iter(hardware.InstancesOf(kind)), None)
    except COMError as error:
        if error.hresult != NOT_SUPPORTED:
            raise
        return None


def _is_link_or_uninstaller(app: AppEntry) -> bool:
    return app.app_id.lower().startswith("http") or "uninstall" in app.name.lower()


def _with_sound(use: Callable[[Any], T]) -> T:
    """Hands over the Windows object for the volume of the loudspeaker in use."""
    from comtypes import COMError
    from pycaw.pycaw import AudioUtilities

    try:
        return use(AudioUtilities.GetSpeakers().EndpointVolume)
    except COMError as error:
        # A PC may have none, and that is no fault. The window asks again and again.
        if error.hresult != NOT_FOUND:
            log.error("sound")
    except Exception:
        log.error("sound")
    # Not raised above: an exception that carries the other one would keep its COM objects alive for too long.
    raise PcProblem(NO_SOUND)


class _BinContent(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("bytes", ctypes.c_longlong), ("items", ctypes.c_longlong)]


class _Privilege(ctypes.Structure):
    _fields_ = [
        ("count", wintypes.DWORD),
        ("id_low", wintypes.DWORD),
        ("id_high", wintypes.LONG),
        ("attributes", wintypes.DWORD),
    ]


def _allow_shutdown() -> bool:
    """Switches on this process's right to put the PC to sleep. Every user has it, but it is off at first."""
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.AdjustTokenPrivileges.argtypes = [
        wintypes.HANDLE,
        wintypes.BOOL,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.LPVOID,
    ]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(_kernel32.GetCurrentProcess(), ADJUST_AND_QUERY, ctypes.byref(token)):
        return False
    right = _Privilege(count=1, attributes=ENABLED)
    advapi.LookupPrivilegeValueW(None, "SeShutdownPrivilege", ctypes.byref(right, _Privilege.id_low.offset))
    advapi.AdjustTokenPrivileges(token, False, ctypes.byref(right), 0, None, None)
    allowed = ctypes.get_last_error() == 0
    _kernel32.CloseHandle(token)
    return allowed


def top_windows() -> list[int]:
    return _collect(lambda add: _user32.EnumWindows(add, 0))


def _collect(enumerate_with: Callable[[Any], object]) -> list[int]:
    handles: list[int] = []

    @_EnumProc
    def add(handle: int, _: int) -> bool:
        handles.append(handle)
        return True

    enumerate_with(add)
    return handles


def is_on_taskbar(handle: int) -> bool:
    if not _user32.IsWindowVisible(wintypes.HWND(handle)) or class_of(handle) in SHELL_WINDOWS:
        return False
    # Store apps that were closed stay behind as windows that can't be seen.
    cloaked = wintypes.DWORD()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(handle), DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    style = _user32.GetWindowLongW(wintypes.HWND(handle), GWL_EXSTYLE)
    belongs_to_another = _user32.GetWindow(handle, GW_OWNER) or style & WS_EX_TOOLWINDOW
    return not cloaked.value and (bool(style & WS_EX_APPWINDOW) or not belongs_to_another)


def title_of(handle: int) -> str:
    text = ctypes.create_unicode_buffer(512)
    _user32.GetWindowTextW(wintypes.HWND(handle), text, len(text))
    return text.value


def class_of(handle: int) -> str:
    text = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(wintypes.HWND(handle), text, len(text))
    return text.value


def process_of(handle: int) -> int:
    """The process behind a window. The windows of Store apps all belong to one that only draws the frame."""
    owner = _window_process(handle)
    if class_of(handle) == STORE_APP_FRAME:
        for child in _collect(lambda add: _user32.EnumChildWindows(handle, add, 0)):
            if _window_process(child) != owner:
                return _window_process(child)
    return owner


def _window_process(handle: int) -> int:
    process_id = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(process_id))
    return process_id.value


def program_path(process_id: int) -> Path:
    try:
        return Path(psutil.Process(process_id).exe())
    except (psutil.Error, OSError):
        return Path("unknown")


def description_of(program: Path) -> str:
    """The name a program gives itself, such as "Google Chrome" for chrome.exe."""
    version = ctypes.WinDLL("version")
    size = version.GetFileVersionInfoSizeW(str(program), None)
    data = ctypes.create_string_buffer(size or 1)
    if not size or not version.GetFileVersionInfoW(str(program), 0, size, data):
        return program.stem
    pointer, length = ctypes.c_void_p(), wintypes.UINT()
    languages = "\\VarFileInfo\\Translation"
    if not version.VerQueryValueW(data, languages, ctypes.byref(pointer), ctypes.byref(length)) or length.value < 4:
        return program.stem
    language, code_page = (ctypes.c_ushort * 2).from_address(pointer.value)
    entry = f"\\StringFileInfo\\{language:04x}{code_page:04x}\\FileDescription"
    if not version.VerQueryValueW(data, entry, ctypes.byref(pointer), ctypes.byref(length)) or not length.value:
        return program.stem
    return ctypes.wstring_at(pointer.value).strip() or program.stem
