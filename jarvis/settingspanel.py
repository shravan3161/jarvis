"""The panel with all settings in one place: what Jarvis is connected to, its voice, its model, and what it does by itself.

It holds no setting itself. It shows how each one is, and the owner's clicks lead to the parts that have them. Of a key it
only ever says whether there is one.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from jarvis import log
from jarvis.brain.problems import TEXTS
from jarvis.cancel import Cancelled, CancelToken, run_blocking
from jarvis.errors import ToolFailed
from jarvis.pc.base import PcProblem
from jarvis.store import SaveError, read_json, write_json
from jarvis.voicepanel import LANGUAGE_ROWS

if TYPE_CHECKING:
    from pathlib import Path

    from jarvis.events import Event
    from jarvis.voice.service import VoiceService

State = Literal["on", "idle", "checking", "trouble", "off", "unknown"]

WHATSAPP_ON = "Signed in when Jarvis last used it, on {day}."
WHATSAPP_OFF = "It asked for your phone when Jarvis last used it, on {day}."
WHATSAPP_UNKNOWN = "Jarvis hasn't looked yet. The first time, WhatsApp asks for your phone once."
WHATSAPP_BUSY = "Opening WhatsApp. If a code appears, scan it with your phone: Linked devices, then Link a device."
WHATSAPP_NOT_SIGNED_IN = "WhatsApp isn't signed in yet. Press Connect again when you have your phone at hand."
WHATSAPP_FAILED = "WhatsApp couldn't be opened just now. Try again in a moment."


@dataclass(frozen=True)
class _Seen:
    """Whether WhatsApp was signed in when Jarvis last used it, and on which day. "" stands for never."""

    signed_in: bool = False
    day: str = ""


class SettingsPanel:
    """The page shows what the last event says."""

    def __init__(
        self,
        path: Path,
        state: Callable[[], dict[str, Any]],
        emit: Callable[[Event], None],
        later: Callable[[Callable[[], None]], None],
        sign_in: Callable[[CancelToken], None],
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        """state: how the settings are now. sign_in: opens WhatsApp and waits until the owner is signed in there."""
        self.is_open = False
        self._path = path
        self._state = state
        self._emit = emit
        self._later = later
        self._sign_in = sign_in
        self._now = now
        self._lock = threading.Lock()
        self._seen: _Seen = read_json(path, _parse, _Seen()).value
        self._token: CancelToken | None = None
        self._message = ""

    def open(self) -> None:
        self.is_open, self._message = True, ""
        self.refresh()

    def close(self) -> None:
        with self._lock:
            if self.is_open:
                self.is_open = False
                self._emit({"type": "settings", "open": False})

    def stop(self) -> None:
        if token := self._token:
            token.cancel()

    def refresh(self) -> None:
        """Something may have changed, here or elsewhere."""
        if self.is_open:
            self._later(self._show)

    def change(self, do: Callable[[], None]) -> None:
        """Something that takes a moment and can fail. The panel then says why."""

        def work() -> None:
            self._message = ""
            try:
                run_blocking(do, CancelToken(), "settings")
            except (PcProblem, SaveError) as problem:
                self._message = str(problem)
            self._show()

        self._later(work)

    # WhatsApp

    def listen(self, event: Event) -> None:
        """Whoever uses WhatsApp tells whether it was signed in."""
        if event["type"] == "whatsapp":
            self._seen = _Seen(event["signed_in"], self._now().date().isoformat())
            self._later(self._keep_seen)
            self.refresh()

    def connect_whatsapp(self) -> None:
        """A second click ends it."""
        with self._lock:
            token = self._token
            if not token:
                self._token = CancelToken()
                threading.Thread(target=self._connect, args=(self._token,), name="whatsapp-sign-in", daemon=True).start()
        if token:
            token.cancel()

    def _connect(self, token: CancelToken) -> None:
        self._message = ""
        self.refresh()
        try:
            run_blocking(lambda: self._sign_in(token), token, "whatsapp-sign-in")
        except Cancelled:
            pass
        except ToolFailed:
            # Its words are meant for Claude.
            is_known_out = bool(self._seen.day) and not self._seen.signed_in
            self._message = WHATSAPP_NOT_SIGNED_IN if is_known_out else WHATSAPP_FAILED
        except Exception:
            log.error("whatsapp-sign-in")
            self._message = TEXTS["internal"]
        finally:
            self._token = None
            self.refresh()

    def _keep_seen(self) -> None:
        try:
            write_json(self._path, {"whatsapp": {"signed_in": self._seen.signed_in, "day": self._seen.day}})
        except SaveError:
            # Then the panel doesn't know it after the next start, and says so.
            log.error("connections")

    def _whatsapp(self) -> dict[str, Any]:
        seen = self._seen
        if self._token:
            return {"whatsapp": "checking", "whatsapp_note": WHATSAPP_BUSY}
        if not seen.day:
            return {"whatsapp": "unknown", "whatsapp_note": WHATSAPP_UNKNOWN}
        day = datetime.fromisoformat(seen.day)
        note = (WHATSAPP_ON if seen.signed_in else WHATSAPP_OFF).format(day=f"{day.day} {day:%B}")
        return {"whatsapp": "on" if seen.signed_in else "off", "whatsapp_note": note}

    def _show(self) -> None:
        if not self.is_open:
            return
        event = {"type": "settings", "open": True, **self._state(), **self._whatsapp(), "message": self._message}
        with self._lock:
            # It may have been closed meanwhile.
            if self.is_open:
                self._emit(event)


def voice_state(service: VoiceService, is_known: bool) -> State:
    """How the connection to ElevenLabs is. is_known: the key has been looked for. "idle": there is a key, but the owner
    has chosen the built-in voice."""
    if not is_known:
        return "checking"
    if not service.has_key:
        return "off"
    if not service.is_wanted:
        return "idle"
    if service.is_speaking_well:
        return "on"
    return "checking" if service.is_searching else "trouble"


def language_text(choice: str) -> str:
    """As the list in the voice panel calls it."""
    wanted = "both" if choice == "hi" else choice
    return next((row["name"] for row in LANGUAGE_ROWS if row["id"] == wanted), choice)


def _parse(value: Any) -> _Seen:
    seen = value["whatsapp"] if isinstance(value, dict) and isinstance(value.get("whatsapp"), dict) else None
    if not seen or not isinstance(seen.get("signed_in"), bool) or not isinstance(seen.get("day"), str):
        raise ValueError("connections.json has another shape")
    datetime.fromisoformat(seen["day"])
    return _Seen(seen["signed_in"], seen["day"])
