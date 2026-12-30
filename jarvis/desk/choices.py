"""What the owner has chosen for the window: the city, the favourite apps, the links, the news, the colours and so on.

Kept in desk.json.
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from jarvis.desk.looks import LOOKS
from jarvis.desk.news import TOPICS
from jarvis.desk.weather import City
from jarvis.store import read_json, write_json

MOST_LINKS = 8
MOST_FAVOURITES = 7
LONGEST_LINK_NAME = 24


@dataclass(frozen=True)
class Link:
    name: str
    url: str


# Nobody has said where they live. So it is the capital, and one click changes it.
CITY = City("New Delhi", "India", 28.62, 77.21)
LINKS = (
    Link("Gmail", "https://mail.google.com/"),
    Link("WhatsApp", "https://web.whatsapp.com/"),
    Link("YouTube", "https://www.youtube.com/"),
    Link("Meet", "https://meet.google.com/"),
    Link("Calendar", "https://calendar.google.com/"),
    Link("Instagram", "https://www.instagram.com/"),
)


@dataclass(frozen=True)
class Choices:
    city: City = CITY
    links: tuple[Link, ...] = LINKS
    # The ids of apps, or None as long as the owner hasn't chosen any.
    favourites: tuple[str, ...] | None = None
    topic: str = "top"
    language: str = "en"
    full_screen: bool = True
    # The colours that were shown last, and whether they stay.
    look: str = ""
    look_stays: bool = False
    pictures_run: bool = False
    # The calm view has the conversation and little else. The full one has every panel.
    calm: bool = True


class ChoiceFile:
    """Changes are saved at once. A file that can't be read gives the standard choices and is left alone."""

    def __init__(self, path: Path) -> None:
        self._path = path
        # The owner clicks and Claude's tools change something in threads of their own.
        self._lock = threading.Lock()
        loaded = read_json(path, _parse, Choices())
        self._is_locked = loaded.trouble == "locked"
        self.now = loaded.value

    def change(self, **values: Any) -> None:
        with self._lock:
            self.now = replace(self.now, **values)
            if not self._is_locked:
                write_json(self._path, asdict(self.now))


def _parse(value: Any) -> Choices:
    if not isinstance(value, dict):
        raise ValueError("desk.json has to hold an object")
    try:
        chosen = value["favourites"]
        topic, language, look = value["topic"], value["language"], value.get("look")
        return Choices(
            city=City(**value["city"]),
            links=tuple(Link(**link) for link in value["links"])[:MOST_LINKS],
            favourites=None if chosen is None else tuple(str(app) for app in chosen)[:MOST_FAVOURITES],
            topic=topic if topic in TOPICS else "top",
            language=language if language in ("en", "hi") else "en",
            # In a file from before there were colours nobody has chosen this. It was written along with something else.
            full_screen=value["full_screen"] is True or look is None,
            look=look if look in LOOKS else "",
            look_stays=value.get("look_stays") is True,
            pictures_run=value.get("pictures_run") is True,
            calm=value.get("calm") is not False,
        )
    except (KeyError, TypeError) as strange:
        raise ValueError("desk.json has another shape") from strange
