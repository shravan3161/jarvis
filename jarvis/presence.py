"""The one state that the window shows, worked out from what every part reports."""

from __future__ import annotations

import threading
from collections.abc import Callable

from jarvis.events import Changes, Event

PROBLEM_SECONDS = 8.0

WORDS = {
    "starting": "STARTING",
    "no_key": "NO KEY",
    "idle": "STANDING BY",
    "listening": "LISTENING",
    "thinking": "THINKING",
    "speaking": "SPEAKING",
    "approval": "NEEDS YOUR OK",
    "error": "PROBLEM",
}
IDLE_HINTS = {
    "on": 'Say "Hey Jarvis", click the ring, or type below.',
    "loading": "Voice is still loading. You can type already.",
    "off": "The mic is off. Click the ring to talk, or type below.",
    "unavailable": "Type below. The mic isn't available.",
}
SAY_STOP = 'Say "stop", or press "Stop it".'
LISTENING_HINTS = {
    "wake": "Go ahead.",
    "follow_up": "Anything else? No need to say my name.",
    "hearing": "Working out what you said.",
    # Without a card it is about the countdown.
    "answer": SAY_STOP,
}


class Presence:
    """Sends a `state` event whenever the state or its hint changes."""

    def __init__(self, emit: Callable[[Event], None]) -> None:
        self._emit = emit
        self._lock = threading.Lock()
        self._flags: dict[str, object] = {
            "has_key": False,
            "loaded": False,
            "busy": False,
            "speaking": False,
            "counting": False,
            "card": False,
            "listening": "",
            "mic": "loading",
        }
        # The open card has had a window for a yes, so after that the owner may need to know how to get another one.
        self._has_listened = False
        self._problem: threading.Timer | None = None
        self._changes = Changes(self._send)

    def set(self, **flags: object) -> None:
        with self._lock:
            unknown = flags.keys() - self._flags.keys()
            if unknown:
                raise TypeError(f"unknown flags: {', '.join(sorted(unknown))}")
            self._flags.update(flags)
            if "card" in flags:
                self._has_listened = False
            if self._flags["card"] and self._flags["listening"] == "answer":
                self._has_listened = True
            if flags.get("busy"):
                self._forget_problem()
        self._changes.update(self._state_and_hint)

    def problem(self) -> None:
        with self._lock:
            self._forget_problem()
            timer = threading.Timer(PROBLEM_SECONDS, self._problem_is_over)
            timer.daemon = True
            timer.start()
            self._problem = timer
        self._changes.update(self._state_and_hint)

    def _problem_is_over(self) -> None:
        with self._lock:
            self._forget_problem()
        self._changes.update(self._state_and_hint)

    def _forget_problem(self) -> None:
        if self._problem:
            self._problem.cancel()
        self._problem = None

    def _send(self, now: tuple[str, str]) -> None:
        state, hint = now
        self._emit({"type": "state", "state": state, "word": WORDS[state], "hint": hint})

    def _state_and_hint(self) -> tuple[str, str]:
        flags = self._flags
        mic_on = flags["mic"] == "on"
        if not flags["has_key"]:
            return "no_key", "Jarvis needs your Claude key first."
        if flags["card"]:
            return "approval", self._card_hint(mic_on)
        # The window for an answer closes a moment after its card.
        is_too_late = flags["listening"] == "answer" and not flags["counting"]
        if flags["listening"] in LISTENING_HINTS and not is_too_late:
            return "listening", LISTENING_HINTS[flags["listening"]]
        if flags["speaking"]:
            return "speaking", 'To interrupt, click the ring or say "Hey Jarvis".' if mic_on else "To interrupt, click the ring."
        if flags["busy"]:
            return "thinking", "Working on it."
        if self._problem:
            return "error", "See the message in the conversation."
        if not flags["loaded"]:
            return "starting", "Getting ready. You can type already."
        return "idle", SAY_STOP if flags["counting"] and mic_on else IDLE_HINTS[flags["mic"]]

    def _card_hint(self, mic_on: bool) -> str:
        listening = self._flags["listening"]
        if listening == "hearing":
            return LISTENING_HINTS[listening]
        if listening == "answer":
            return "Say yes or no, or choose on the card."
        if self._has_listened and mic_on:
            return 'Say "Hey Jarvis", then yes or no. Or choose on the card.'
        return "Read the card, then choose."
