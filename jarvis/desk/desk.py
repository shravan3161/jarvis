"""Keeps the window up to date with the PC and the world, and does what the owner clicks there.

Nothing here goes through Claude. What can't be undone, or ends the owner's work, opens a card first, as everywhere.
"""

from __future__ import annotations

import base64
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from jarvis import lines, log
from jarvis.cancel import Cancelled, CancelToken
from jarvis.desk import news, programs, weather
from jarvis.desk.choices import LONGEST_LINK_NAME, MOST_FAVOURITES, MOST_LINKS, ChoiceFile, Link
from jarvis.desk.gauges import Gauges, disks
from jarvis.desk.looks import LOOKS, next_look
from jarvis.desk.notes import FULL, LONGEST, Notepad
from jarvis.desk.pictures import ENDINGS, Frame
from jarvis.desk.rounds import Round
from jarvis.desk.usb import plugged_in
from jarvis.desk.web import WebProblem
from jarvis.errands import Errands
from jarvis.pc.base import PcProblem
from jarvis.pc.beside import (
    AGAIN_SECONDS,
    OPENING_SECONDS,
    is_of_windows,
    of_app,
    opened_since,
    present_beside_jarvis,
    shows_file,
    windows_of_app,
)
from jarvis.plans import MOST_PLANS
from jarvis.power import SECONDS
from jarvis.safety.approvals import ANSWER_FIRST, make_card
from jarvis.safety.levels import Level
from jarvis.safety.urls import judge_url
from jarvis.store import SaveError

if TYPE_CHECKING:
    from pathlib import Path

    from jarvis.events import Event
    from jarvis.pc.base import AppEntry, Pc, WindowInfo
    from jarvis.pc.beside import Find, Share
    from jarvis.paths import Paths
    from jarvis.power import PowerCountdown
    from jarvis.plans import PlannedJob, Plans
    from jarvis.reminders import Reminder, Reminders
    from jarvis.safety.approvals import Approvals, Card
    from jarvis.tools.apps import AppList

GAUGES_EVERY = 1.0
GAUGES_ON_BATTERY = 2.0
SOUND_EVERY = 3.0
# The keys of the PC change it, too. Asking costs Windows a twentieth of a second.
BRIGHTNESS_EVERY = 5.0
# Without a loudspeaker, or a screen that can be dimmed, it is enough to see now and then whether there is one.
NOT_THERE_AGAIN = 30.0
USB_EVERY = 5.0
THINGS_EVERY = 15.0
MEDIA_EVERY = 2.0
# After a press it takes the app a moment to do it, and Windows a moment to say so.
MEDIA_SOON = 0.25
MEDIA_SOON_FOR = 2.5
PROGRAMS_EVERY = 2.0
PICTURE_EVERY = 20.0
WEB_EVERY = 900.0
# After a failure the connection may be back any moment.
WEB_AGAIN = 60.0
# What Claude is told may be as old as what the window shows.
STILL_NEW = WEB_EVERY + 60
LONGEST_PLACE = 80
# So long a tool waits for what the owner has clicked before.
LONGEST_TURN = 20.0

LONGEST_REMINDER = 200
MOST_REMINDERS = 100
REPEATS = ("none", "daily", "weekdays", "weekly", "monthly", "yearly")
MOST_ICONS = 40
SLOW = ("apps", "icons", "find_city", "close_program", "brightness", "picture")
MEGABYTE = 1024**2

FOLDERS = ("desktop", "documents", "downloads", "pictures", "music", "videos")
WINDOWS_PAGES = {
    "bin": "shell:RecycleBinFolder",
    "pc": "shell:MyComputerFolder",
    "control": "shell:ControlPanelFolder",
    "settings": "ms-settings:",
    "wifi": "ms-settings:network-wifi",
    "network": "ms-settings:network-status",
    "bluetooth": "ms-settings:bluetooth",
    "display": "ms-settings:display",
    "sound": "ms-settings:sound",
    "battery": "ms-settings:batterysaver",
    "power": "ms-settings:powersleep",
    "storage": "ms-settings:storagesense",
    "apps": "ms-settings:appsfeatures",
    "updates": "ms-settings:windowsupdate",
    "look": "ms-settings:personalization",
    "time": "ms-settings:dateandtime",
    "privacy": "ms-settings:privacy",
    "accounts": "ms-settings:yourinfo",
    "printers": "ms-settings:printers",
    "keyboard": "ms-settings:keyboard",
}
USB_PAGE = "ms-settings:connecteddevices"
WALLPAPER_PAGE = "ms-settings:personalization-background"
MEDIA_ACTIONS = ("play_pause", "next", "previous", "stop")
POWER = {
    "shut_down": ("Shut down the PC?", "Yes, shut down"),
    "restart": ("Restart the PC?", "Yes, restart"),
    "sleep": ("Put the PC to sleep?", "Yes, sleep"),
}
# Whoever hasn't chosen favourites gets the first of these that are installed.
USUAL = (
    "Google Chrome",
    "Visual Studio Code",
    "File Explorer",
    "WhatsApp",
    "Spotify",
    "Word",
    "Microsoft Office Word 2007",
    "Excel",
    "Microsoft Office Excel 2007",
    "Zoom Workplace",
    "Notepad",
    "Calculator",
    "Settings",
    "Microsoft Edge",
)

NO_SUCH_APP = "That app isn't installed any more."
PAST = "That time has already passed."
TOO_MANY = f"There are already {MOST_REMINDERS} reminders. Remove some first."
TOO_MANY_PLANS = f"There are already {MOST_PLANS} planned jobs. Remove some first."
NOT_A_LINK = "That isn't a web address Jarvis can open."
MANY_LINKS = f"There is room for {MOST_LINKS} links. Remove one first."
MANY_FAVOURITES = f"There is room for {MOST_FAVOURITES} favourites. Remove one first."
NOT_IN_A_TRIAL = "A dry run doesn't ask the web."
NO_PICTURES = "There are no pictures in your Pictures folder that Jarvis can show."


class Desk:
    """start() shows what is quick to get. loaded() goes on with what needs the large libraries and the list of apps."""

    def __init__(
        self,
        *,
        paths: Paths,
        pc: Pc,
        apps: AppList,
        reminders: Reminders,
        plans: Plans,
        power: PowerCountdown,
        approvals: Approvals,
        emit: Callable[[Event], None],
        is_trial: bool = False,
    ) -> None:
        # The window is made after the desk and puts what it can do in here.
        self.turn_full_screen: Callable[[bool | None], bool] = lambda on: False
        self.minimise_window: Callable[[], None] = lambda: None
        self.close_window: Callable[[], None] = lambda: None
        # Puts the window with this handle beside Jarvis, and says whether that has worked.
        self.share_screen: Callable[[int], bool] | None = None
        # The window that was put there last, and when. And when the owner has last changed how large Jarvis is.
        self._beside, self._beside_at, self._sized_at = 0, 0.0, float("-inf")
        self._paths = paths
        self._pc = pc
        self._apps = apps
        self._reminders = reminders
        self._plans = plans
        self._power = power
        self._approvals = approvals
        self._emit = emit
        self._choices = ChoiceFile(paths.data / "desk.json")
        kept = self._choices.now
        self._look = kept.look if kept.look and kept.look_stays else next_look(kept.look)
        self._is_look_asked_for = False
        self._notes = Notepad(paths.data / "notes.txt", self._hint)
        # Whoever types quickly sends more texts than there is time to save. Only the newest counts.
        self._typed: deque[str] = deque(maxlen=1)
        self._frame = Frame(None if is_trial else paths.pictures)
        self._shown: dict[str, Event] = {}
        self._is_seen = True
        self._watches_programs = False
        self._cities: list[weather.City] = []
        self._report: Event | None = None
        self._forecast_at = float("-inf")
        self._news: Event | None = None
        # What Claude was given last
        self._told_headlines: list[dict[str, Any]] = []
        self._is_trial = is_trial
        self._is_asking = False
        self._token = CancelToken()
        self._gauges: Gauges | None = None
        self._player: Any = None
        self._pressed_at = 0.0
        # Whoever looks shows it before anybody changes it, so that nothing old comes after the owner's new value.
        self._choices_lock = threading.RLock()
        self._sound_lock = threading.RLock()
        self._brightness_lock = threading.RLock()
        self._is_loaded = threading.Event()
        # What takes a moment has a thread of its own, so that the sound follows its slider all the same.
        self._hands = Errands()
        self._slow = Errands()

        def seen() -> bool:
            return self._is_seen

        self._gauge_round = Round("gauges", GAUGES_EVERY, self._show_gauges, seen)
        self._usb_round = Round("usb", USB_EVERY, self._show_usb, seen)
        self._things_round = Round("things", THINGS_EVERY, self._show_things, seen)
        self._sound_round = Round("sound", SOUND_EVERY, self._show_sound, seen)
        self._brightness_round = Round("brightness", BRIGHTNESS_EVERY, self._show_brightness, seen)
        self._media_round = Round("media", MEDIA_EVERY, self._show_media, seen)
        self._picture_round = Round("pictures", PICTURE_EVERY, self._go_on_with_pictures, seen)
        self._programs_round = Round("programs", PROGRAMS_EVERY, self._show_programs, lambda: self._watches_programs)
        # These go on while the window is away, so that it never comes back with old news. A trial never leaves this PC.
        self._weather_round = Round("weather", WEB_EVERY, self._show_weather, lambda: not is_trial)
        self._news_round = Round("news", WEB_EVERY, self._show_news, lambda: not is_trial)
        self._first = (self._gauge_round, self._usb_round, self._things_round, self._weather_round, self._news_round)
        self._later = (
            self._sound_round,
            self._brightness_round,
            self._media_round,
            self._picture_round,
            self._programs_round,
        )
        # The dry run writes down every look at the PC, and what isn't asked for has no place there.
        asked_for = (self._gauge_round, self._programs_round)
        self._rounds = asked_for if is_trial else (*self._first, *self._later)

    @property
    def threads(self) -> tuple[threading.Thread, ...]:
        return (*(turn.thread for turn in self._rounds), *self._hands.threads, *self._slow.threads)

    @property
    def is_full_screen(self) -> bool:
        return self._choices.now.full_screen

    @property
    def split_screen(self) -> Share | None:
        """Puts a window beside Jarvis, if there is a window and the owner wants it. A trial moves nothing. Ask for it before
        something is opened: if the owner makes Jarvis large after that, it stays large."""
        share, began = self.share_screen, time.monotonic()
        if share is None or not self._choices.now.split_screen or self._is_trial:
            return None

        def put(window: int) -> bool | None:
            if self._sized_at > began:
                return None
            if not share(window):
                return False
            self._beside, self._beside_at = window, time.monotonic()
            return True

        return put

    @property
    def split_screen_again(self) -> Share | None:
        """For a window that was open before. If the owner has made Jarvis large while just that one stood there, they don't
        want it beside Jarvis."""
        share = self.split_screen
        if share is None:
            return None
        return lambda window: None if window == self._beside and self._sized_at > self._beside_at else share(window)

    @property
    def look_stays(self) -> bool:
        return self._choices.now.look_stays

    @property
    def look(self) -> str:
        """The colours of the window. Each start chooses others, unless the owner wants them to stay."""
        return self._look

    def start(self) -> None:
        self._show_choices()
        self._hands.do(lambda: self._keep_look(self._look))
        self._hands.do(lambda: self._try(self._show_notes))
        self._hands.start()
        self._slow.start()
        for turn in self._rounds:
            if turn not in self._later:
                turn.start()

    def loaded(self) -> None:
        self._is_loaded.set()
        self._show_choices()
        if self._is_trial:
            self._slow.do(self._show_picture)
        for turn in self._rounds:
            if turn in self._later:
                turn.start()

    def stop(self) -> None:
        self._token.cancel()
        for turn in self._rounds:
            turn.stop()
        self._hands.stop()
        self._slow.stop()

    def cancel(self) -> None:
        """The owner has said stop. A question that is still open is over."""
        token, self._token = self._token, CancelToken()
        token.cancel()

    def call(self, given: tuple[Any, ...]) -> None:
        """A click in the window. What doesn't have exactly the right shape is ignored."""
        do = self._what_to_do(given)
        if do:
            hands = self._slow if given[0] in SLOW else self._hands
            hands.do(lambda: self._try(do))

    def _what_to_do(self, given: tuple[Any, ...]) -> Callable[[], None] | None:
        match given:
            case ("seen", bool(on)):
                return lambda: self._see(on)
            case ("open_app", str(app_id)):
                return lambda: self._open_app(app_id)
            case ("apps",):
                return self._show_apps
            case ("icons", list(ids)) if len(ids) <= MOST_ICONS:
                return lambda: self._show_icons([app_id for app_id in ids if isinstance(app_id, str)])
            case ("favourite", str(app_id), bool(on)):
                return lambda: self._choose_favourite(app_id, on)
            case ("folder", str(name)) if name in FOLDERS:
                return lambda: self._open_path(getattr(self._paths, name))
            case ("windows_page", str(name)) if name in WINDOWS_PAGES:
                return lambda: self._open_in_windows(WINDOWS_PAGES[name])
            case ("drive", str(drive)) if re.fullmatch("[A-Z]:", drive):
                return lambda: self._open_in_windows(f"{drive}\\")
            case ("volume", percent) if _is_number(percent, 100):
                return lambda: self._set_volume(percent)
            case ("mute", bool(on)):
                return lambda: self._mute(on)
            case ("brightness", percent) if _is_number(percent, 100):
                return lambda: self._set_brightness(percent)
            case ("media", str(action)) if action in MEDIA_ACTIONS:
                return lambda: self._press(action)
            case ("remind", str(text), str(when), str(repeat)) if repeat in REPEATS:
                return lambda: self._remind(text, when, repeat)
            case ("plan", str(text), str(when), str(repeat)) if repeat in REPEATS:
                return lambda: self._plan(text, when, repeat)
            case ("unremind", str(reminder_id)):
                return lambda: self._unremind(reminder_id)
            case ("power", str(action)) if action in POWER:
                return lambda: self._ask_first(_power_card(action), lambda: self._power.start(action))
            case ("lock",):
                return self._pc.lock
            case ("empty_bin",):
                return self._ask_to_empty_bin
            case ("usb",):
                return lambda: self._open_in_windows(USB_PAGE)
            case ("programs", bool(on)):
                return lambda: self._watch_programs(on)
            case ("close_program", str(program)):
                return lambda: self._close_program(program)
            case ("find_city", str(name)) if name.strip():
                return lambda: self._find_city(name.strip()[:LONGEST_PLACE])
            case ("choose_city", number) if _is_number(number, len(self._cities) - 1):
                return lambda: self._choose_city(self._cities[number])
            case ("news", str(topic), "en" | "hi" as language) if topic in news.TOPICS:
                return lambda: self._choose_news(topic, language)
            case ("refresh",):
                return self._refresh
            case ("add_link", str(name), str(url)):
                return lambda: self._add_link(name, url)
            case ("remove_link", str(url)):
                return lambda: self._remove_link(url)
            case ("full_screen",):
                return self.show_full_screen
            case ("minimise",):
                return self.minimise_window
            case ("close",):
                return self.close_window
            case ("look", str(name)) if name in LOOKS:
                return lambda: self._keep_look(name)
            case ("split_screen", bool(on)):
                return lambda: self._let_split(on)
            case ("look_stays", bool(on)):
                return lambda: self._let_look_stay(on)
            case ("picture", "next" | "previous" as way):
                return lambda: self._turn_picture(1 if way == "next" else -1)
            case ("picture", "run", bool(on)):
                return lambda: self._let_pictures_run(on)
            case ("picture", "open"):
                return self._open_picture
            case ("picture", "folder"):
                return lambda: self._open_path(self._paths.pictures)
            case ("note", str(text)) if len(text) <= LONGEST:
                self._typed.append(text)
                return self._keep_note
            case ("note", str()):
                return lambda: self._hint(FULL)
        return None

    def _try(self, do: Callable[[], None]) -> None:
        try:
            do()
        except (PcProblem, SaveError) as failed:
            self._hint(str(failed))

    # What is shown

    def _show(self, event: Event) -> None:
        """Sends it only when something in it is new."""
        if self._shown.get(event["type"]) != event:
            self._shown[event["type"]] = event
            self._emit(event)

    def _page_has(self, kind: str, **new: Any) -> None:
        """What the page has changed by itself isn't sent back to it. But it goes into the last event of that kind, which
        a new page is told again when the process of this one has ended (ui/told.py).
        """
        if kind in self._shown:
            self._shown[kind].update(new)

    def _show_gauges(self) -> float | None:
        self._gauges = self._gauges or Gauges()
        now = self._gauges.look()
        self._emit(now)
        self._show_reminders()
        on_battery = now["battery"] and not now["battery"]["charging"]
        return GAUGES_ON_BATTERY if on_battery else None

    def _show_reminders(self) -> None:
        """The planned jobs stand among them, because the owner looks for both by their time."""
        jobs = [_describe(plan) | {"job": True} for plan in self._plans.active()]
        self._show(
            {
                "type": "reminders",
                "items": [*(_describe(reminder) for reminder in self._reminders.active()), *jobs],
                "past": [_describe(reminder) for reminder in self._reminders.recent()],
            }
        )

    def _show_usb(self) -> None:
        self._show({"type": "usb", "items": plugged_in()})

    def _show_things(self) -> None:
        self._show({"type": "disks", "items": disks()})
        self._show_bin()
        if self._notes.is_waiting:
            self._hands.do(self._catch_up_with_notes)

    def _show_bin(self) -> None:
        items, size = self._pc.bin_content()
        self._show({"type": "bin", "items": items, "bytes": size})

    def _show_sound(self) -> float | None:
        with self._sound_lock:
            try:
                percent, muted = self._pc.volume()
            except PcProblem:
                self._show({"type": "sound", "volume": None, "muted": False})
                return NOT_THERE_AGAIN
            self._show({"type": "sound", "volume": percent, "muted": muted})
        return None

    def _show_brightness(self) -> float | None:
        with self._brightness_lock:
            try:
                percent = self._pc.brightness()
            except PcProblem:
                percent = None
            self._show({"type": "brightness", "percent": percent})
        return NOT_THERE_AGAIN if percent is None else None

    def _show_media(self) -> float | None:
        if not self._player:
            from jarvis.desk.media import NowPlaying

            self._player = NowPlaying()
        self._show(self._player.look())
        return MEDIA_SOON if time.monotonic() - self._pressed_at < MEDIA_SOON_FOR else None

    def _show_picture(self) -> None:
        self._show(self._frame.event(runs=self._choices.now.pictures_run))

    def _go_on_with_pictures(self) -> float | None:
        """The slow hands do it. A picture that the owner has chosen stays as long as one that has come by itself."""
        self._slow.do(self._show_next_picture)
        is_there_for = time.monotonic() - self._frame.changed_at
        return PICTURE_EVERY - is_there_for if is_there_for < PICTURE_EVERY else None

    def _show_next_picture(self) -> None:
        if not self._choices.now.pictures_run:
            self._frame.follow_wallpaper()
        elif time.monotonic() - self._frame.changed_at >= PICTURE_EVERY:
            self._frame.turn(1, only_own=True)
        self._show_picture()

    def _show_programs(self) -> None:
        self._emit({"type": "programs", "items": programs.programs(self._pc)})

    def _show_weather(self) -> float | None:
        city = self._choices.now.city
        try:
            self._show_forecast(weather.forecast(city), city)
        except WebProblem as failed:
            self._emit({"type": "no_weather", "city": city.name, "region": city.region, "text": str(failed)})
            return WEB_AGAIN
        return None

    def _show_forecast(self, report: Event, city: weather.City) -> None:
        # While it was on its way, the owner may have chosen another place.
        if city == self._choices.now.city:
            self._report = report
            self._forecast_at = time.monotonic()
            # Even if nothing in it is new: the window may be saying that there is no connection.
            self._emit(report)

    def _show_news(self) -> float | None:
        now = self._choices.now
        try:
            self._get_news()
        except WebProblem as failed:
            self._emit({"type": "no_news", "topic": now.topic, "language": now.language, "text": str(failed)})
            return WEB_AGAIN
        return None

    def _get_news(self) -> Event:
        now = self._choices.now
        items = news.headlines(now.topic, now.language)
        found = {"type": "news", "topic": now.topic, "language": now.language, "items": items, "as_of": round(time.time())}
        # While it was on its way, the owner may have chosen another topic.
        if (now.topic, now.language) == (self._choices.now.topic, self._choices.now.language):
            self._news = found
            self._emit(found)
        return found

    def _show_choices(self) -> None:
        favourites = self._favourites()
        with self._choices_lock:
            now = self._choices.now
            self._show(
                {
                    "type": "desk",
                    "links": [{"name": link.name, "url": link.url} for link in now.links],
                    "favourites": [{"id": app.app_id, "name": app.name} for app in favourites],
                    "topic": now.topic,
                    "language": now.language,
                    "has_apps": self._is_loaded.is_set(),
                    "look": self._look,
                    "look_stays": now.look_stays,
                    "split_screen": now.split_screen,
                    "look_asked": self._is_look_asked_for,
                }
            )

    def _show_notes(self) -> None:
        self._show({"type": "notes", "text": self._notes.read()})

    def _show_apps(self) -> None:
        apps = {app.app_id: app.name for app in self._apps.all(self._pc)}
        items = sorted(({"id": app_id, "name": name} for app_id, name in apps.items()), key=lambda app: app["name"].lower())
        self._emit({"type": "apps", "items": items})

    def _show_icons(self, ids: list[str]) -> None:
        apps = {app.app_id: app for app in self._apps.all(self._pc)}
        for app_id in ids:
            picture = self._pc.app_icon(apps[app_id]) if app_id in apps else None
            if picture:
                data = base64.b64encode(picture).decode()
                self._emit({"type": "icon", "id": app_id, "picture": f"data:image/png;base64,{data}"})

    def _hint(self, text: str) -> None:
        self._emit({"type": "hint", "text": text})

    # What Claude asks for. It comes from the thread of a tool, which may wait for the web.

    def weather_for(self, place: str, stays: bool) -> tuple[Event, list[str]]:
        """The weather in a place, or in the one that the window shows. And where else there is a place of this name."""
        if self._is_trial:
            raise WebProblem(NOT_IN_A_TRIAL)
        if not place.strip():
            return self._weather_here(), []
        found = weather.find_cities(place.strip()[:LONGEST_PLACE])
        if not found:
            raise WebProblem("No place of this name was found.")
        city, *others = found
        report = weather.forecast(city)
        if stays:
            self._choices.change(city=city)
            self._show_forecast(report, city)
        return report, [f"{other.name}, {other.region}" for other in others if other.name == city.name]

    def _weather_here(self) -> Event:
        city, shown = self._choices.now.city, self._report
        if shown and (shown["city"], shown["region"]) != (city.name, city.region):
            shown = None
        if shown and time.monotonic() - self._forecast_at < STILL_NEW:
            return shown
        try:
            report = weather.forecast(city)
        except WebProblem:
            if shown:
                # It says itself from when it is.
                return shown
            raise
        self._show_forecast(report, city)
        return report

    def news_about(self, topic: str, language: str) -> Event:
        """Shows the headlines of a topic in the window, too. "same" is what is there already."""
        if self._is_trial:
            raise WebProblem(NOT_IN_A_TRIAL)
        now = self._choices.now
        wanted = now.topic if topic == "same" else topic, now.language if language == "same" else language
        if wanted != (now.topic, now.language):
            self._choices.change(topic=wanted[0], language=wanted[1])
            self._show_choices()
        found = self._shown_news()
        if not found or time.time() - found["as_of"] > STILL_NEW:
            try:
                found = self._get_news()
            except WebProblem:
                # It says so in the window, and tries again in a minute.
                self._news_round.call()
                if not found:
                    raise
        self._told_headlines = found["items"]
        return found

    def headline(self, number: int) -> dict[str, Any] | None:
        """Counted as in the window. If that shows others than Claude was given, nobody knows which one is meant: None."""
        found = self._shown_news()
        items = found["items"] if found else []
        return items[number - 1] if items == self._told_headlines and 0 < number <= len(items) else None

    def _shown_news(self) -> Event | None:
        now, found = self._choices.now, self._news
        return found if found and (found["topic"], found["language"]) == (now.topic, now.language) else None

    def playing(self) -> Event:
        from jarvis.desk.media import NOTHING, NowPlaying, as_of_now

        # A dry run doesn't look, and one that looks all the time belongs to a thread of its own.
        return dict(NOTHING) if self._is_trial else as_of_now(NowPlaying().look())

    def change_look(self, name: str, stays: bool | None) -> tuple[str, bool]:
        """Any other one for "next", and with "" and None nothing changes. Gives back the look, and whether it stays."""
        changes: dict[str, Any] = {} if stays is None else {"look_stays": stays}
        if name:
            with self._choices_lock:
                self._is_look_asked_for = True
                self._look = changes["look"] = next_look(self._look) if name == "next" else name
        if changes:
            try:
                self._choices.change(**changes)
            finally:
                self._show_choices()
        return self._look, self._choices.now.look_stays

    def notes(self) -> str:
        return self._in_turn(self._notes.read)

    def change_notes(self, change: Callable[[str], str]) -> str:
        """Gives back what was on the notepad before. On the page, a new line comes behind what the owner is just typing."""

        def do() -> str:
            try:
                return self._notes.change(change)
            finally:
                with suppress(PcProblem):
                    self._show_notes()

        return self._in_turn(do)

    def _in_turn(self, do: Callable[[], str]) -> str:
        """After everything that the owner has clicked and typed before."""
        from concurrent.futures import Future

        done: Future[str] = Future()

        def job() -> None:
            try:
                done.set_result(do())
            except Exception as failed:
                done.set_exception(failed)

        self._hands.do(job)
        return done.result(LONGEST_TURN)

    def show_full_screen(self, on: bool | None = None) -> bool:
        """Without on it changes to the other one. Gives back what it is now, which only the window knows for sure."""
        self._sized_at = time.monotonic()
        is_on = self.turn_full_screen(on)
        self._choices.change(full_screen=is_on)
        return is_on

    # What the clicks do

    def _keep_look(self, name: str) -> None:
        """The page has changed to these colours. The next start mustn't begin with the same ones."""
        with self._choices_lock:
            self._look = name
            self._page_has("desk", look=name)
        if name != self._choices.now.look:
            # The owner hasn't done anything, so they don't have to hear that it couldn't be written down.
            with suppress(SaveError):
                self._choices.change(look=name)

    def _let_split(self, on: bool) -> None:
        self._choices.change(split_screen=on)
        self._show_choices()

    def _let_look_stay(self, on: bool) -> None:
        self._choices.change(look_stays=on)
        self._show_choices()

    def _keep_note(self) -> None:
        if self._typed:
            text = self._typed.pop()
            self._page_has("notes", text=text)
            self._notes.write(text)
            # That is nothing new, unless the file could only be read just now.
            self._show_notes()

    def _catch_up_with_notes(self) -> None:
        """Another program had the file. The owner has been told so, and doesn't have to hear it every few seconds."""
        with suppress(PcProblem, SaveError):
            self._notes.catch_up()
            self._show_notes()

    def _turn_picture(self, step: int) -> None:
        self._frame.turn(step)
        self._show_picture()
        if not self._frame.count:
            self._hint(NO_PICTURES)

    def _let_pictures_run(self, on: bool) -> None:
        if on and self._frame.is_own:
            self._frame.changed_at = time.monotonic()
        elif on:
            self._frame.turn(1, only_own=True)
        if on and not self._frame.is_own:
            self._hint(NO_PICTURES)
            return
        try:
            self._choices.change(pictures_run=on)
        finally:
            self._show_picture()

    def _open_picture(self) -> None:
        path = self._frame.path
        if path and path.suffix.lower() in ENDINGS:
            self._open_path(path)
        elif path:
            # Windows' own copy of the wallpaper has a name that no app knows.
            self._open_in_windows(WALLPAPER_PAGE)

    def _see(self, on: bool) -> None:
        self._is_seen = on
        if on:
            for turn in self._rounds:
                if turn not in (self._weather_round, self._news_round):
                    turn.call()

    def _open_app(self, app_id: str) -> None:
        found = [app for app in self._apps.all(self._pc) if app.app_id == app_id]
        if not found:
            raise PcProblem(NO_SUCH_APP)
        app, share = found[0], self.split_screen
        before = {window.handle for window in windows_of_app(app.name, self._pc.windows())} if share else set()
        self._pc.open_app(app)
        self._hint(f"Opening {app.name}.")
        # An app that is open already may get a second window, or only show the one it has.
        self._present(share, of_app(app.name, before), AGAIN_SECONDS if before else OPENING_SECONDS)

    def open_beside(self, open_it: Callable[[], None], is_it: Callable[[WindowInfo], bool]) -> None:
        """Opens something of which the window is known by is_it, and puts it beside Jarvis as soon as it is there."""
        share = self.split_screen
        before = self._pc.windows() if share else []
        open_it()
        seconds = AGAIN_SECONDS if any(is_it(window) for window in before) else OPENING_SECONDS
        self._present(share, opened_since(before, is_it), seconds)

    def show_beside(self, window: int) -> None:
        """For a window of Jarvis's own, such as its browser, which has come to the front by itself."""
        if share := self.split_screen_again:
            self._slow.do(lambda: share(window) and None)

    def _open_path(self, path: Path) -> None:
        self.open_beside(lambda: self._pc.open_path(path), shows_file(path))

    def _open_in_windows(self, address: str) -> None:
        self.open_beside(lambda: self._pc.open_in_windows(address), is_of_windows)

    def _present(self, share: Share | None, find: Find, seconds: float) -> None:
        """A window takes a moment, and other clicks mustn't wait for it."""
        if not share:
            return
        token = self._token

        def present() -> None:
            with suppress(Cancelled):
                present_beside_jarvis(self._pc, share, token, find, seconds)

        self._slow.do(lambda: self._try(present))

    def _favourites(self) -> list[AppEntry]:
        """Those that are installed. None before the list of apps is there."""
        if not self._is_loaded.is_set():
            return []
        apps = self._apps.all(self._pc)
        chosen = self._choices.now.favourites
        if chosen is None:
            by_name = {app.name: app for app in reversed(apps)}
            return [by_name[name] for name in USUAL if name in by_name][:MOST_FAVOURITES]
        by_id = {app.app_id: app for app in apps}
        return [by_id[app_id] for app_id in chosen if app_id in by_id]

    def _choose_favourite(self, app_id: str, on: bool) -> None:
        now = [app.app_id for app in self._favourites()]
        if on and app_id not in now:
            if len(now) >= MOST_FAVOURITES:
                self._hint(MANY_FAVOURITES)
                return
            now.append(app_id)
        elif not on:
            now = [known for known in now if known != app_id]
        self._choices.change(favourites=tuple(now))
        self._show_choices()

    def _set_volume(self, percent: int) -> None:
        # The slider already stands where the owner wants it. Whatever Windows did, it has to show what is.
        with self._sound_lock:
            self._shown.pop("sound", None)
            try:
                self._pc.set_volume(percent)
                self._pc.set_muted(False)
            finally:
                self._show_sound()

    def _mute(self, on: bool) -> None:
        with self._sound_lock:
            self._pc.set_muted(on)
            self._show_sound()

    def _set_brightness(self, percent: int) -> None:
        with self._brightness_lock:
            self._shown.pop("brightness", None)
            try:
                self._pc.set_brightness(percent)
            finally:
                self._show_brightness()

    def _press(self, action: str) -> None:
        self._pc.media_key(action)
        self._pressed_at = time.monotonic()
        self._media_round.call()

    def _remind(self, text: str, when: str, repeat: str) -> None:
        """when is a time such as 2026-12-26T17:00, or minutes from now such as +10."""
        now = self._reminders.now()
        words = " ".join(text.split())[:LONGEST_REMINDER]
        due = _read_time(when, now)
        if not words or due is None:
            return
        if repeat == "none" and due <= now:
            self._hint(PAST)
        elif len(self._reminders.active()) >= MOST_REMINDERS:
            self._hint(TOO_MANY)
        else:
            self._reminders.add(words, due, repeat)
            self._show_reminders()

    def _plan(self, text: str, when: str, repeat: str) -> None:
        """A job in the owner's own words. It is done at its time, whether they are at the PC or not."""
        now = self._reminders.now()
        words = " ".join(text.split())[:LONGEST_REMINDER]
        due = _read_time(when, now)
        if not words or due is None:
            return
        if repeat == "none" and due <= now:
            self._hint(PAST)
        elif len(self._plans.active()) >= MOST_PLANS:
            self._hint(TOO_MANY_PLANS)
        else:
            self._plans.add(words, due, repeat, (words,), is_own=True)
            self._show_reminders()

    def _unremind(self, reminder_id: str) -> None:
        if not self._reminders.cancel(reminder_id):
            self._plans.cancel(reminder_id)
        self._show_reminders()

    def _ask_to_empty_bin(self) -> None:
        items, size = self._pc.bin_content()
        if not items:
            self._hint("The Recycle Bin is empty.")
            return

        def empty() -> None:
            self._pc.empty_bin()
            self._show_bin()
            self._hint("The Recycle Bin is empty now.")

        self._ask_first(_bin_card(items, size), empty)

    def _ask_first(self, card: Card, do: Callable[[], None]) -> None:
        """Goes on only after a yes. The card may stay open for minutes, so it gets a thread of its own.

        While any card is open, no other one is put behind it: it would come up when nobody expects it any more.
        """
        if self._is_asking or self._approvals.open_card:
            self._hint(ANSWER_FIRST)
            return
        self._is_asking = True
        token = self._token

        def ask() -> None:
            try:
                answer = self._approvals.ask(card, token)
            finally:
                self._is_asking = False
            if answer == "yes":
                self._try(do)

        threading.Thread(target=lambda: self._guard(ask), name="desk-ask", daemon=True).start()

    def _guard(self, do: Callable[[], None]) -> None:
        try:
            do()
        except Exception:
            log.error("desk-ask")

    def _watch_programs(self, on: bool) -> None:
        self._watches_programs = on
        self._programs_round.call()

    def _close_program(self, program: str) -> None:
        self._hint(programs.close(program, self._pc, self._token.wait))
        self._programs_round.call()

    def _find_city(self, name: str) -> None:
        if self._is_trial:
            self._emit({"type": "cities", "items": [], "text": NOT_IN_A_TRIAL})
            return
        try:
            self._cities = weather.find_cities(name)
            text = "" if self._cities else f'No place called "{name}" was found.'
        except WebProblem as failed:
            self._cities, text = [], str(failed)
        items = [{"name": city.name, "region": city.region} for city in self._cities]
        self._emit({"type": "cities", "items": items, "text": text})

    def _choose_city(self, city: weather.City) -> None:
        self._choices.change(city=city)
        self._weather_round.call()

    def _choose_news(self, topic: str, language: str) -> None:
        self._choices.change(topic=topic, language=language)
        self._show_choices()
        self._news_round.call()

    def _refresh(self) -> None:
        for turn in (self._weather_round, self._news_round, self._things_round):
            turn.call()

    def _add_link(self, name: str, url: str) -> None:
        ruling, address = judge_url(url.strip())
        links = self._choices.now.links
        if ruling.level == Level.BLOCK or not address:
            self._hint(NOT_A_LINK)
        elif len(links) >= MOST_LINKS:
            self._hint(MANY_LINKS)
        else:
            words = " ".join(name.split())[:LONGEST_LINK_NAME] or address.partition("://")[2].partition("/")[0]
            kept = tuple(link for link in links if link.url != address)
            self._choices.change(links=(*kept, Link(words[:LONGEST_LINK_NAME], address)))
            self._show_choices()

    def _remove_link(self, url: str) -> None:
        self._choices.change(links=tuple(link for link in self._choices.now.links if link.url != url))
        self._show_choices()


def _is_number(given: Any, most: int) -> bool:
    # For Python, True is a number too.
    return type(given) is int and 0 <= given <= most


def _describe(reminder: Reminder | PlannedJob) -> dict[str, Any]:
    return {
        "id": reminder.id,
        "text": reminder.text,
        "due": reminder.due.isoformat(timespec="seconds"),
        "repeat": reminder.repeat,
    }


def _read_time(when: str, now: datetime) -> datetime | None:
    if minutes := re.fullmatch(r"\+([0-9]{1,4})", when):
        return now.replace(microsecond=0) + timedelta(minutes=int(minutes[1]))
    try:
        return datetime.fromisoformat(when) if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", when) else None
    except ValueError:
        return None


def _power_card(action: str) -> Card:
    title, yes = POWER[action]
    question = lines.POWER[action].filled(when=lines.AFTER_COUNTDOWN)
    return make_card(
        tool="power",
        level=Level.ASK,
        title=title,
        rows=[("What happens", f"A {SECONDS} second countdown starts. You can stop it.")],
        yes=yes,
        spoken=question.en,
        spoken_hindi=question.hi,
    )


def _bin_card(items: int, size: int) -> Card:
    return make_card(
        tool="empty_bin",
        level=Level.ASK,
        title="Empty the Recycle Bin?",
        rows=[
            ("In it", f"{items:,} {'item' if items == 1 else 'items'}, {size / MEGABYTE:,.1f} MB"),
            ("Warning", "This deletes them for good. Nobody can bring them back."),
        ],
        yes="Yes, delete for good",
        spoken=lines.EMPTY_BIN.en,
        spoken_hindi=lines.EMPTY_BIN.hi,
    )
