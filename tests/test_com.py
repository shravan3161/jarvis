"""What Jarvis asks Windows through COM: the brightness of the screen and the installed apps (4.6, check G4).

Windows' side is played by the test, in the shape that comtypes gives it. A change of the real screen would disturb the owner."""
from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from comtypes import COMError

from bench import Bench, FakePc, change_number
from helpers import make_paths, wait_until
from jarvis.pc.base import AppEntry, PcProblem
from jarvis.pc.dry_run import DryRunPc
from jarvis.pc.windows import WindowsPc
from running import Jarvis, results_in

NO_SCREEN = "This PC doesn't let Windows change the brightness of its screen."
NO_ANSWER = "Windows didn't answer. Nothing was changed."
NOT_SUPPORTED, ACCESS_DENIED, FAILED = -2147217396, -2147024891, -2147217407


def com_error(number: int) -> COMError:
    return COMError(number, "text of Windows", (None, None, None, 0, None))


class Several(list[Any]):
    """A collection of COM, which Windows only looks up when somebody asks for what is in it."""

    fails: BaseException | None = None

    def _look(self) -> None:
        if self.fails:
            raise self.fails

    def __iter__(self) -> Iterator[Any]:
        self._look()
        return super().__iter__()

    @property
    def Count(self) -> int:
        self._look()
        return len(self)

    def ItemIndex(self, index: int) -> Any:
        self._look()
        return self[index]

    def Item(self, index: int) -> Any:
        self._look()
        return self[index]


class Named(dict[str, Any]):
    """Properties and methods of a WMI object. comtypes finds them by `Item()` only."""

    def Item(self, name: str) -> Any:
        return self[name]


class Screen:
    """A built-in screen as `root\\WMI` shows it."""

    def __init__(self) -> None:
        self.light, self.obeys = 33, True
        self.slow, self.no_connection = 0.0, False
        self.no_reading: BaseException | None = None
        self.no_setting: BaseException | None = None
        self.there = True
        self.asked: list[str] = []

    def connect(self, name: str, *_: Any, **__: Any) -> Screen:
        self.asked.append(name)
        time.sleep(self.slow)
        if self.no_connection:
            raise com_error(ACCESS_DENIED)
        return self

    def InstancesOf(self, name: str, *_: Any) -> Several:
        self.asked.append(name)
        if name == "WmiMonitorBrightness":
            one = SimpleNamespace(Properties_=Named(CurrentBrightness=SimpleNamespace(Value=self.light), Active=SimpleNamespace(Value=True)))
        else:
            assert name == "WmiMonitorBrightnessMethods"
            inputs = SimpleNamespace(SpawnInstance_=lambda: SimpleNamespace(Properties_=Named(Timeout=SimpleNamespace(Value=None), Brightness=SimpleNamespace(Value=None))))
            one = SimpleNamespace(Methods_=Named(WmiSetBrightness=SimpleNamespace(InParameters=inputs)), ExecMethod_=self.change)
        found = Several([one] if self.there else [])
        found.fails = self.no_reading
        return found

    def change(self, method: str, values: Any, *_: Any) -> None:
        assert method == "WmiSetBrightness" and values.Properties_["Timeout"].Value == 0
        if self.no_setting:
            raise self.no_setting
        if self.obeys:
            self.light = values.Properties_["Brightness"].Value


def refuse(*args: Any, **named: Any) -> None:
    raise AssertionError(f"this would have reached the real PC: {args}")


@pytest.fixture
def screen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Bench, Screen]:
    made = Screen()
    monkeypatch.setattr("comtypes.client.CoGetObject", made.connect)
    monkeypatch.setattr("comtypes.client.CreateObject", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    paths = make_paths(tmp_path)
    bench = Bench(paths, WindowsPc(paths))
    assert bench.text("brightness", action="get") == "Brightness is 33 percent.", "reading goes past the stand-in, so nothing may be set"
    assert made.asked == [r"winmgmts:\\.\root\WMI", "WmiMonitorBrightness"]
    return bench, made


def test_g04_brightness_by_windows(screen: tuple[Bench, Screen]) -> None:
    bench, windows = screen
    assert bench.text("brightness", action="set", percent=80) == "Brightness is 80 percent." and windows.light == 80
    assert bench.text("brightness", action="up", percent=30) == "Brightness is 100 percent." and windows.light == 100
    assert bench.text("brightness", action="down") == "Brightness is 90 percent." and windows.light == 90


def test_g04_brightness_that_windows_only_half_changes(screen: tuple[Bench, Screen]) -> None:
    bench, windows = screen
    windows.obeys = False
    assert bench.text("brightness", action="set", percent=80) == "Brightness is 33 percent."


@pytest.mark.parametrize("how", ["none", "not supported"])
def test_g04_no_screen_that_can_be_changed(screen: tuple[Bench, Screen], how: str) -> None:
    """Windows answers "Not supported" on a PC without a built-in screen."""
    bench, windows = screen
    windows.there = how != "none"
    windows.no_reading = com_error(NOT_SUPPORTED) if how != "none" else None
    for action in ("get", "set", "up"):
        assert bench.failure("brightness", action=action) == NO_SCREEN
    assert windows.light == 33


@pytest.mark.parametrize("how", ["no connection", "no reading", "no setting"])
def test_g04_windows_does_not_answer(screen: tuple[Bench, Screen], how: str) -> None:
    """Another trouble is no reason to tell the owner that their PC can't do it."""
    bench, windows = screen
    windows.no_connection = how == "no connection"
    windows.no_reading = com_error(FAILED) if how == "no reading" else None
    windows.no_setting = com_error(FAILED) if how == "no setting" else None
    assert bench.failure("brightness", action="set", percent=80) == NO_ANSWER and windows.light == 33


def test_g04_windows_takes_too_long(screen: tuple[Bench, Screen]) -> None:
    bench, windows = screen
    windows.slow = 9
    began = time.monotonic()
    assert bench.failure("brightness", action="get") == NO_ANSWER
    assert 4.5 < time.monotonic() - began < 7


# ---------------------------------------------------------------------------------------------------------------------
# The list of apps
# ---------------------------------------------------------------------------------------------------------------------

def test_g04_the_apps_of_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    items = Several(SimpleNamespace(Name=name, Path=path) for name, path in (
        ("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"), ("Zoë's Notes", r"C:\Program Files\Notes\notes.exe"), ("Help for Notes", "http://notes.example/help"),
        ("Notes online", "HTTPS://notes.example/"), ("Uninstall Notes", r"C:\Program Files\Notes\unins000.exe"), ("7-Zip", "{6D809377}\\7-Zip\\7zFM.exe")))
    asked = []

    def create(name: str, *_: Any, **__: Any) -> Any:
        asked.append(name)
        return SimpleNamespace(NameSpace=lambda folder: asked.append(folder) or SimpleNamespace(Items=lambda: items))

    monkeypatch.setattr("comtypes.client.CreateObject", create)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    apps = WindowsPc(make_paths(tmp_path)).installed_apps()
    assert asked == ["Shell.Application", "shell:AppsFolder"]
    assert [app.name for app in apps] == ["Spotify", "Zoë's Notes", "7-Zip"]
    assert apps[0] == AppEntry("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")


def test_g04_an_app_that_was_installed_since(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pc = FakePc(tmp_path / "recycled")
    bench = Bench(make_paths(tmp_path), pc)
    assert bench.text("open_app", name="Word") == "Opened Word and brought it to the front."
    pc.apps = [*pc.apps, AppEntry("Photoshop", "photoshop")]
    assert bench.failure("open_app", name="Photoshop").startswith("No installed app matches"), "a list that is younger than a minute is good enough"
    change_number(monkeypatch, "jarvis.tools.apps", 60, 0)
    assert bench.text("open_app", name="Photoshop") == "Opened Photoshop and brought it to the front."


class Counted:
    """The dry run's list of apps, with a note of who reads it."""

    def __init__(self, patch: pytest.MonkeyPatch) -> None:
        self.readers: list[str] = []
        self.does: Callable[[], None] = lambda: None
        real = DryRunPc.installed_apps

        def read(pc: DryRunPc) -> list[AppEntry]:
            self.readers.append(threading.current_thread().name)
            self.does()
            return real(pc)

        patch.setattr(DryRunPc, "installed_apps", read)


def opened(j: Jarvis, name: str) -> str:
    j.ask(f'call open_app {{"name": "{name}"}}')
    return results_in(j.bodies[-1])[0][0]


def test_g04_the_list_is_there_before_anybody_asks(jarvis: Callable[..., Jarvis], monkeypatch: pytest.MonkeyPatch) -> None:
    counted = Counted(monkeypatch)
    j = jarvis()
    wait_until(lambda: counted.readers, 15, "the list")
    assert opened(j, "Word") == "Opened Word and brought it to the front."
    assert opened(j, "Photoshop").startswith("No installed app matches")
    assert counted.readers == ["load"]


def test_g04_asked_while_the_list_is_still_read(jarvis: Callable[..., Jarvis], monkeypatch: pytest.MonkeyPatch) -> None:
    counted = Counted(monkeypatch)
    counted.does = lambda: time.sleep(3)
    j = jarvis()
    wait_until(lambda: counted.readers, 15, "the list")
    assert opened(j, "Word") == "Opened Word and brought it to the front."


def test_g04_no_list_in_the_background(jarvis: Callable[..., Jarvis], monkeypatch: pytest.MonkeyPatch) -> None:
    """Nobody has asked for it, so nobody hears of it, and the owner's own request tries again."""
    counted = Counted(monkeypatch)

    def fail_once() -> None:
        if len(counted.readers) == 1:
            raise PcProblem("Windows didn't say which apps are installed.")

    counted.does = fail_once
    j = jarvis()
    wait_until(lambda: counted.readers, 15, "the list")
    time.sleep(0.5)
    assert not [e for e in j.events.all if e["type"] in ("problem", "notice", "hint")]
    assert opened(j, "Word") == "Opened Word and brought it to the front." and len(counted.readers) == 2


@pytest.mark.parametrize("answer, is_fault", [(0x80070490 - 2**32, False), (0x80004005 - 2**32, True)], ids=["no loudspeaker", "a fault"])
def test_only_a_fault_of_the_sound_is_written_down(monkeypatch: pytest.MonkeyPatch, answer: int, is_fault: bool) -> None:
    from comtypes import COMError
    from pycaw.pycaw import AudioUtilities

    from jarvis.pc import windows
    from jarvis.pc.base import PcProblem

    def none_there() -> None:
        raise COMError(answer, "", (None, None, None, 0, None))

    faults: list[str] = []
    monkeypatch.setattr(AudioUtilities, "GetSpeakers", none_there)
    monkeypatch.setattr(windows.log, "error", faults.append)
    with pytest.raises(PcProblem, match="no sound output"):
        windows._with_sound(lambda sound: sound)
    assert faults == (["sound"] if is_fault else [])
