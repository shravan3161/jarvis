"""Listening: the wake word, what is said after it, and the answers to cards.

Everything runs on the thread `voice`, which owns the microphone. The methods that others call only leave a message.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from typing import TYPE_CHECKING

import numpy as np

from jarvis import log
from jarvis.cancel import Cancelled, CancelToken
from jarvis.language import language_now, letters_of
from jarvis.lines import NOT_HEARD, ONLY_ENGLISH, PC_STAYS_ON, YES_OR_NO, Line, say_line
from jarvis.voice.ahead import Ahead
from jarvis.voice.devices import FRAME_SECONDS, HEARD_RATE, NO_MICROPHONE, DeviceProblem
from jarvis.voice.level import SILENCE, LevelMeter, Tones
from jarvis.voice.service import Heard
from jarvis.voice.text import (
    NAMES,
    adds_nothing,
    after_name,
    is_dont_stop,
    is_hindi,
    is_spoken_stop,
    is_stop,
    names_what_to_stop,
    sounds_finished,
    strip_wake_words,
    yes_or_no,
)

if TYPE_CHECKING:
    from jarvis.events import Event
    from jarvis.language import LastLanguage
    from jarvis.safety.approvals import Card
    from jarvis.voice.devices import Microphone
    from jarvis.voice.echo import OwnVoice
    from jarvis.voice.level import Sound
    from jarvis.voice.models import Models
    from jarvis.voice.service import VoiceService
    from jarvis.voice.speech import Speaker

# After its own name has been said, it may still be heard in the room for so many seconds.
OWN_NAME_ECHO = 1.0
FRAMES_BETWEEN_HITS = 12
# While Jarvis speaks, its voice covers part of the owner's, although most of it is taken out, and now and then a piece of
# it looks like the name for a moment. The owner's call does so for longer. So then the last four scores are added up, and
# together they have to be this many times the threshold.
SCORES_WHILE_SPEAKING = 4
TIMES_WHILE_SPEAKING = 3.5

# The numbers below that aren't said to be something else count frames of 80 ms.
SPEECH_SCORE = 0.5
DETECTOR_PIECE = 512
NOBODY_SPEAKS = 75
# So often in a row the owner can go on without saying the name. With a television in the room it would never end.
MOST_FOLLOW_UPS = 5
# There is a card to read first.
NOBODY_ANSWERS = 188
# After such a pause ElevenLabs gets to work, in case that was all.
SHORT_PAUSE = 3
# The owner has finished after this one. If the words are there by then, a shorter one is enough when nothing is missing
# from them, and otherwise the owner gets time to think.
END_OF_SPEECH = 11
AFTER_ALL_WORDS = 5
WHILE_THINKING = 19
LONGEST_WINDOW = 250
LEAST_SPEECH = 2
ENOUGH_SPEECH = 4
ENOUGH_AFTER_OWN_VOICE = 8
REAL_SPEECH = 8
ONLY_WAKE_WORD = 3
# Enough for the whole name. Of half a name Whisper makes other words.
KEPT_BEFORE_HIT = 14
# What was heard before that is mostly Jarvis's own voice. But when little was said, it may hold half of a "stop".
KEPT_OVER_OWN_VOICE = 4
LITTLE_SPEECH = 15
KEPT_BEFORE_SPEECH = 6
# Whoever takes a breath in the middle of a request is still heard for so long after its first part has been sent.
GOES_ON = 20
# How often in a row Jarvis listens again by itself, after saying that it didn't catch something
MOST_MISSES = 2
SKIPPED_AT_CARD = 6

# How certain Whisper has to be of the words, from 0 downwards, for a yes, while the owner talks in Hindi, and after a
# hit over Jarvis's own voice. With sounds that mean nothing, it writes one word over and over.
LEAST_UNDERSTOOD = -1.0
LEAST_SURE = -0.7
LEAST_ENGLISH = -0.7
LEAST_OVER_OWN_VOICE = -0.5
MOST_REPETITION = 2.4
MOST_WORD_PARTS = 128
QUIET_SECONDS = 0.3
SILENT_MICROPHONE = 3.0
# How often to ask Windows whether the PC is locked
BETWEEN_LOOKS_AT_LOCK = 1.0
# How long to wait before trying a microphone again that is gone. The time doubles with every try.
FIRST_PAUSE = 3.0
LONGEST_PAUSE = 60.0
READ_SECONDS = 0.05
# How strong the strongest tone has to be, of 100, before the window shows what is only in the room
LEAST_IN_ROOM = 30

MICROPHONE_STOPPED = (
    "The microphone has stopped working. Check that it's plugged in, then try again. Typing works."
)
STILL_LOADING = "Voice is still loading. You can type already."


@dataclass(eq=False)
class _Window:
    """A time in which the owner is listened to.

    kind is "wake", "follow_up" or "answer". An answer is only ever for the card for which its window was opened. If
    there was none, it is for the countdown.
    needed: right after the wake word, so much speech makes it a command said in one breath. It is 0 otherwise.
    has_name: the recording begins with the name.
    cut_in: Jarvis was speaking when it was called.
    before: what was heard right before the recording, if Jarvis was speaking then.
    is_finished: the owner has clicked to say so, instead of waiting for the pause.
    goes_on: the owner has begun to speak again right after a request, which is on its way already.
    is_again: Jarvis hasn't understood the last words and has said so.
    is_asked: Jarvis has asked something, and the owner may have to think about it.
    ahead: ElevenLabs hears it already, since the first word.
    """

    kind: str
    card: Card | None = None
    needed: int = 0
    has_name: bool = False
    cut_in: bool = False
    frames: list[np.ndarray] = field(default_factory=list)
    before: list[np.ndarray] = field(default_factory=list)
    length: int = 0
    speech: int = 0
    quiet: int = 0
    is_finished: bool = False
    goes_on: bool = False
    is_again: bool = False
    is_asked: bool = False
    ahead: Ahead | None = None

    @property
    def is_for_countdown(self) -> bool:
        return self.kind == "answer" and self.card is None

    @property
    def hears_owner(self) -> bool:
        return self.kind == "wake" or self.speech >= LEAST_SPEECH

    def start_again(self) -> None:
        """Forgets what was heard, but not how long this has been going on."""
        self.forget_ahead()
        self.frames, self.before, self.speech, self.quiet, self.is_finished = [], [], 0, 0, False

    @property
    def begins_with_name(self) -> bool:
        """For a hit in it: what seemed to be the rest of a request, or a second try, was the owner, who has called
        Jarvis again."""
        return (self.goes_on or self.is_again) and self.speech <= KEPT_BEFORE_HIT

    def forget_ahead(self) -> None:
        if self.ahead:
            self.ahead.forget()
        self.ahead = None


NOTHING = Heard("", is_clear=False, is_sure=False)


class Voice:
    def __init__(
        self,
        *,
        microphone: Microphone,
        models: Models,
        speaker: Speaker,
        wake_threshold: float,
        send_text: Callable[..., None],
        answer_card: Callable[[str, str], None],
        stop_everything: Callable[[], None],
        busy: Callable[[], bool],
        emit: Callable[[Event], None],
        on_state: Callable[[str, str], None],
        service: VoiceService | None = None,
        language: LastLanguage | None = None,
    ) -> None:
        """language: None if the owner has chosen English for good."""
        self._microphone = microphone
        self._models = models
        self._speaker = speaker
        self._threshold = wake_threshold
        self._send_text = send_text
        self._answer_card = answer_card
        self._stop_everything = stop_everything
        self._busy = busy
        self._emit = emit
        self._on_state = on_state
        self._service = service
        self._language = language
        # Of the recording that ElevenLabs is getting, or has got last
        self._asking = CancelToken()
        self.on_only_english: Callable[[], None] = lambda: None
        # What is announced waits until the first two are true. If the third isn't true any more by then, it is dropped.
        self.may_announce: Callable[[], bool] = lambda: not busy()
        self.knows_voice: Callable[[], bool] = lambda: True
        self.still_holds: Callable[[str], bool] = lambda text: True
        # In the last seconds before the PC shuts down, the owner can stop that without saying the name first.
        self.counts_down: Callable[[], bool] = lambda: False
        self.on_owner_speaks: Callable[[bool], None] = lambda speaks: None
        # While the PC is locked the owner isn't there, and nobody else may give orders. So the microphone is closed.
        self.is_locked: Callable[[], bool] = lambda: False
        # The owner is about to ask for something.
        self.on_called: Callable[[], None] = lambda: None
        # Takes Jarvis's own voice out of what the microphone hears. Here only its report is of interest.
        self.own_voice: OwnVoice | None = None
        self._was_speaking = False
        self._owner_speaks = False
        self._has_explained = False
        # The window moves with what the owner says, and a little with whatever else can be heard, so that they see that
        # Jarvis has ears before they have called it.
        self._tones = Tones(HEARD_RATE, has_noise=True)
        self._sound = SILENCE
        self._meter = LevelMeter(lambda sound: emit(level_event(sound)))
        self._room = LevelMeter(lambda sound: emit({"type": "room", "bands": sound.bands}))
        self._messages: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._is_stopping = False
        self.threads = (threading.Thread(target=self._run, name="voice", daemon=True),)

        # The microphone
        self._wants_mic = False
        # The owner has switched it off, but has clicked to say one thing. Then it is open for that alone.
        self._opens_once = False
        self._mic_state = ""
        self._mic_is_open = False
        self._mic_has_failed = False
        self._mic_was_reopened = False
        self._mic_notice = False
        self._pc_is_locked = False
        self._next_look_at_lock = 0.0
        self._mic_pause = FIRST_PAUSE
        self._next_try = 0.0
        self._last_frame = 0.0

        # The wake word
        self._recent: deque[np.ndarray] = deque(maxlen=KEPT_BEFORE_HIT + 1)
        self._since_hit = FRAMES_BETWEEN_HITS
        self._scores: deque[float] = deque(maxlen=SCORES_WHILE_SPEAKING)
        self._own_name_until = 0.0

        # Windows. _next is the kind of the one that opens when it has been quiet for a moment.
        self._listening = ""
        self._window: _Window | None = None
        self._ended_at = float("-inf")
        self._to_skip = 0
        self._next = ""
        self._follow_ups = 0
        self._has_asked = False
        self._misses = 0
        # How long the owner may still go on with what has been sent, and whether there was speech in the last frames
        self._tail = 0
        self._tail_speech: deque[bool] = deque(maxlen=2 * LEAST_SPEECH)
        self._quiet_since: float | None = None
        self._card: Card | None = None
        self._has_asked_again = False
        self._reminders: deque[tuple[str, ...]] = deque()

    # Messages

    def start(self) -> None:
        self.threads[0].start()

    def stop(self) -> None:
        self._is_stopping = True
        self._messages.put(lambda: None)
        self._asking.cancel()

    def set_mic(self, on: bool) -> None:
        self._messages.put(lambda: self._switch_mic(on))
        if not on:
            self._asking.cancel()

    def request_finished(self, follow_up: bool, has_asked: bool = False) -> None:
        """has_asked: the reply ends in a question to the owner."""
        self._messages.put(lambda: self._plan_follow_up(follow_up, has_asked))

    def card_opened(self, card: Card) -> None:
        self._messages.put(lambda: self._take_card(card))

    def card_closed(self) -> None:
        self._messages.put(self._drop_card)

    def announce(self, text: str, english: str | None = None) -> None:
        """Says something that nobody has asked for, as soon as it is quiet. For both texts see Speaker.say()."""
        line = (text,) if english is None else (text, english)
        self._messages.put(lambda: self._reminders.append(line))

    def talk(self) -> None:
        """Listens as after "Hey Jarvis", also when the microphone is switched off. While the owner is speaking, it means
        that they have finished."""
        asked_at = time.monotonic()
        self._messages.put(lambda: self._listen_now(asked_at))

    def stop_listening(self) -> None:
        self._messages.put(self._stop_listening)
        self._asking.cancel()

    def set_wake_threshold(self, threshold: float) -> None:
        """How sure it has to be that it has heard its name. Counts at once."""
        self._threshold = threshold

    @property
    def was_called(self) -> bool:
        """Somebody has said "Hey Jarvis", and what they say now hasn't been worked out yet."""
        window = self._window
        return window is not None and window.kind == "wake"

    # Everything below runs on the thread `voice`.

    def _run(self) -> None:
        while not self._is_stopping:
            try:
                self._step()
            except Exception:
                log.error("voice")
                self._to_skip = 0
                self._close_window(owner_spoke=False)
                time.sleep(READ_SECONDS)
        self._close_mic()

    def _step(self) -> None:
        self._look_after_mic()
        if self._mic_is_open:
            frame = self._microphone.read(READ_SECONDS)
            # What has been said to the engine in the meantime comes before what was heard.
            self._take_messages()
            if self._mic_is_open:
                self._take(frame)
        else:
            self._take_messages(READ_SECONDS)
        self._use_quiet_moment()
        # What wasn't understood gets another window.
        self._opens_once = self._opens_once and (self._window is not None or bool(self._next))
        self._report_own_voice()
        # This comes last, so that a stop has had its effect before anybody hears that the owner has finished.
        owner_speaks = self._window is not None and self._window.hears_owner
        if owner_speaks != self._owner_speaks:
            self._owner_speaks = owner_speaks
            self.on_owner_speaks(owner_speaks)

    def _report_own_voice(self) -> None:
        """Once Jarvis has finished speaking, the log gets how well its voice was taken out."""
        was_speaking, self._was_speaking = self._was_speaking, self._speaker.speaking
        if was_speaking and not self._was_speaking and self._mic_is_open and self.own_voice:
            left, offset, is_found = self.own_voice.summary()
            log.event("own-voice", left=left, offset=offset, found="yes" if is_found else "no")

    def _take_messages(self, seconds: float = 0) -> None:
        try:
            self._messages.get(timeout=seconds)()
            while True:
                self._messages.get_nowait()()
        except queue.Empty:
            pass

    def _switch_mic(self, on: bool) -> None:
        self._wants_mic = on
        self._opens_once = False
        self._mic_has_failed = self._mic_was_reopened = False
        self._look_after_mic()

    def _plan_follow_up(self, follow_up: bool, has_asked: bool) -> None:
        if self._next != "answer":
            may_go_on = has_asked or self._follow_ups < MOST_FOLLOW_UPS
            goes_on = follow_up and self._wants_mic and not self._busy() and may_go_on
            self._follow_ups += goes_on and not has_asked
            self._has_asked = goes_on and has_asked
            self._next = "follow_up" if goes_on else ""
        self._quiet_since = None

    def _take_card(self, card: Card) -> None:
        """A window that is open already goes on. What is said in it belongs to the time before the card."""
        self._card = card
        self._has_asked_again = False
        self._to_skip = self._tail = 0
        self._next = "answer"
        self._quiet_since = None

    def _drop_card(self) -> None:
        self._card = None
        self._to_skip = 0
        self._next = ""
        if self._window and self._window.card:
            self._close_window(owner_spoke=False)

    def _listen_now(self, asked_at: float) -> None:
        window = self._window
        is_open = window is not None and self._listening != "hearing"
        if window and is_open and not window.needed and window.speech >= ENOUGH_SPEECH:
            window.is_finished = True
            return
        if window and not is_open and asked_at < self._ended_at:
            # Jarvis has noticed the pause itself just after that.
            return
        self._follow_ups = self._misses = 0
        self._next = ""
        self._to_skip = 0
        if not self._mic_is_open:
            self._opens_once = not self._wants_mic
            self._mic_has_failed = self._mic_was_reopened = False
            self._look_after_mic()
        if not self._mic_is_open:
            if self._wanted_mic_state() == "loading":
                self._emit({"type": "hint", "text": STILL_LOADING})
            self._opens_once = False
            return
        if not is_open:
            # Nothing that was said before is meant for Jarvis.
            since = int((time.monotonic() - asked_at) / FRAME_SECONDS)
            self._stored_frames(self._microphone.stored - since)
        self.on_called()
        self._speaker.get_ready()
        self._speaker.hush()
        self._speaker.chime()
        self._open_window(_Window("answer" if self._card else "wake", self._card))

    def _stored_frames(self, count: int) -> list[np.ndarray]:
        """Those that the engine hasn't got round to yet."""
        frames = [self._microphone.read(0) for _ in range(count)]
        return [frame for frame in frames if frame is not None]

    def _stop_listening(self) -> None:
        self._next = ""
        self._to_skip = self._tail = 0
        self._close_window(owner_spoke=False)

    # The microphone

    def _look_after_mic(self) -> None:
        """Opens or closes it, whichever fits what the owner wants and what is there."""
        if time.monotonic() >= self._next_look_at_lock:
            self._next_look_at_lock = time.monotonic() + BETWEEN_LOOKS_AT_LOCK
            self._pc_is_locked = self.is_locked()
        may_try = self._wants_mic and self._mic_has_failed and not self._speaker.speaking and not self._pc_is_locked
        if may_try and time.monotonic() >= self._next_try:
            self._mic_has_failed = not self._brings_sound()
        state = self._wanted_mic_state()
        if state == "on" and not self._mic_is_open:
            self._open_mic(NO_MICROPHONE)
            state = self._wanted_mic_state()
        elif state != "on" and self._mic_is_open:
            self._close_mic()
            self._to_skip = self._tail = 0
            self._next = ""
            self._close_window(owner_spoke=False)
        # What the owner sees is their own switch.
        shown = state if self._wants_mic else "off"
        if shown != self._mic_state:
            self._mic_state = shown
            self._on_state("mic", shown)

    def _wanted_mic_state(self) -> str:
        parts = {"vad": self._models.vad, "wake": self._models.wake}
        if self._pc_is_locked or not (self._wants_mic or self._opens_once):
            return "off"
        if self._mic_has_failed or any(part in self._models.failed for part in parts):
            return "unavailable"
        if None not in parts.values() and (self._models.whisper or self._service_can_hear()):
            return "on"
        return "loading" if self._models.loading else "unavailable"

    def _service_can_hear(self) -> bool:
        return self._service is not None and self._service.can_hear

    def _open_mic(self, problem_text: str) -> None:
        try:
            self._microphone.open()
        except DeviceProblem:
            self._mic_fails(problem_text)
            return
        self._mic_is_open = True
        self._last_frame = time.monotonic()
        if self._mic_notice:
            self._mic_notice = False
            self._emit({"type": "notice_clear", "id": "mic"})

    def _close_mic(self) -> None:
        if self._mic_is_open:
            self._mic_is_open = False
            self._microphone.close()
        self._recent.clear()
        self._scores.clear()
        self._room.rest()

    def _brings_sound(self) -> bool:
        """Tries a microphone that was gone. A headset comes back, and after a night the devices need a while. The owner
        knows already that it is gone, so nobody hears of a try that fails. It waits until Jarvis has finished speaking,
        because every try interrupts the loudspeaker."""
        self._mic_pause = min(2 * self._mic_pause, LONGEST_PAUSE)
        self._next_try = time.monotonic() + self._mic_pause
        try:
            self._microphone.open()
        except DeviceProblem:
            return False
        frame = self._microphone.read(1.0)
        self._microphone.close()
        return frame is not None

    def _mic_fails(self, text: str) -> None:
        self._close_mic()
        # Without frames an open window would never end, and Jarvis would stay silent.
        self._to_skip = self._tail = 0
        self._next = ""
        self._close_window(owner_spoke=False)
        self._mic_has_failed = self._mic_notice = True
        self._mic_pause = FIRST_PAUSE
        self._next_try = time.monotonic() + FIRST_PAUSE
        log.event("voice", microphone="unavailable")
        # The button would switch it on. Whoever has it switched off clicks on the ring again.
        action, label = ("mic", "Try again") if self._wants_mic else ("", "")
        self._emit({"type": "notice", "id": "mic", "text": text, "action": action, "action_label": label, "link": ""})

    def _take(self, frame: np.ndarray | None) -> None:
        now = time.monotonic()
        if frame is None:
            if now - self._last_frame > SILENT_MICROPHONE:
                self._revive_mic()
            return
        self._last_frame = now
        self._mic_was_reopened = False
        self._recent.append(frame)
        self._sound = self._tones.hear(frame)
        self._show_room()
        is_hit = self._hears_wake_word(frame, now)
        if is_hit and self._window and (self._window.is_for_countdown or self._window.begins_with_name):
            self._close_window(owner_spoke=False)
        if self._window:
            self._record(self._window, frame)
        elif self._to_skip:
            self._to_skip -= 1
            if not self._to_skip:
                self._speaker.chime()
                self._open_window(_Window("answer", self._card))
        elif is_hit:
            self._since_hit = 0
            self.on_called()
            self._speaker.get_ready()
            self._follow_wake_word()
        elif self._tail:
            self._listen_on(frame)

    def _show_room(self) -> None:
        is_heard = max(max(tones) for tones in self._sound.bands) >= LEAST_IN_ROOM
        if is_heard and not self._window and not self._speaker.speaking:
            self._room.show(self._sound)
        else:
            self._room.rest()

    def _listen_on(self, frame: np.ndarray) -> None:
        """A request has just been sent, and perhaps its owner has only taken a breath. Over Jarvis's own voice nobody
        could tell, so this ends as soon as it can be heard."""
        self._tail -= 1
        if self._speaker.current:
            self._tail = 0
            return
        self._tail_speech.append(self._is_speech(frame))
        if sum(self._tail_speech) >= LEAST_SPEECH:
            kept = list(self._recent)[-KEPT_BEFORE_SPEECH:]
            self._open_window(_Window("follow_up", goes_on=True, frames=kept, speech=LEAST_SPEECH))

    def _revive_mic(self) -> None:
        """No sound at all, not even silence, means that the microphone is gone or that the PC has slept."""
        if self._mic_was_reopened:
            self._mic_fails(MICROPHONE_STOPPED)
            return
        self._mic_was_reopened = True
        self._close_mic()
        self._open_mic(MICROPHONE_STOPPED)

    # The wake word

    def _hears_wake_word(self, frame: np.ndarray, now: float) -> bool:
        """Every frame goes through the model, whatever is going on, because it needs to hear without gaps."""
        score = max(self._models.wake.predict(frame).values())
        self._scores.append(score)
        self._since_hit += 1
        threshold = self._threshold
        if self._speaker.speaking:
            score, threshold = sum(self._scores), threshold * TIMES_WHILE_SPEAKING
            current = self._speaker.current.lower()
            if any(name in current for name in NAMES):
                self._own_name_until = now + OWN_NAME_ECHO
        return score >= threshold and self._since_hit >= FRAMES_BETWEEN_HITS and now >= self._own_name_until

    def _follow_wake_word(self) -> None:
        self._follow_ups = self._misses = 0
        was_speaking = self._speaker.speaking
        if self._card:
            # What is left of "Hey Jarvis" can sound like a yes, so nothing of it may get into the window.
            self._speaker.hush()
            self._to_skip = SKIPPED_AT_CARD
            self._next = ""
        elif was_speaking:
            self._speaker.hush()
            heard = list(self._recent)
            before, kept = heard[: -KEPT_OVER_OWN_VOICE - 1], heard[-KEPT_OVER_OWN_VOICE - 1 :]
            self._open_window(_Window("wake", needed=ENOUGH_AFTER_OWN_VOICE, cut_in=True, frames=kept, before=before))
        else:
            kept = list(self._recent)
            self._open_window(_Window("wake", needed=ENOUGH_SPEECH, has_name=True, frames=kept))

    def _end_wake_word(self, window: _Window) -> None:
        """A pause came before there was enough speech. Mostly that was only the name, and what the owner wants comes next.
        But a hit often comes late, in the middle of the next word, and then little is left of a "mute" or a "stop".
        """
        counts_down = self.counts_down()
        if window.speech < LEAST_SPEECH and not counts_down:
            self._chime_and_listen(window)
            return
        if not counts_down and not self._has_work(window):
            window.needed = 0
            return
        heard = self._transcribe(window)
        if self._window is not window:
            return
        if self._means_stop(window, heard):
            self._close_window(owner_spoke=True)
            self._stop_everything()
        elif counts_down and (window.has_name or yes_or_no(heard.words, self._now) == "no"):
            self._use_command(window, heard)
        else:
            self._chime_and_listen(window)

    def _chime_and_listen(self, window: _Window) -> None:
        self._speaker.chime()
        self._open_window(_Window("wake", cut_in=window.cut_in))

    # Windows

    def _use_quiet_moment(self) -> None:
        """Says reminders and opens the next window, once Jarvis has stopped speaking."""
        if self._window or self._to_skip:
            return
        if self._speaker.speaking:
            self._quiet_since = None
            return
        if self._can_announce():
            # One at a time: whoever interrupts it empties the speaker's queue, and the others would be lost.
            while self._reminders:
                line = self._reminders.popleft()
                if self._speaker.on and self.still_holds(line[0]):
                    self._speaker.say(*line)
                    break
            self._quiet_since = None
            return
        if self._waits_for_stop():
            self._next = "answer"
        elif self._next == "answer" and not self._card:
            self._next = ""
        elif self._next == "follow_up" and (self._card or self._busy()):
            self._next = ""
        if not self._next or not self._mic_is_open:
            return
        now = time.monotonic()
        self._quiet_since = self._quiet_since or now
        if now - self._quiet_since >= QUIET_SECONDS:
            kind, self._next = self._next, ""
            goes_on = kind == "follow_up"
            asked, self._has_asked = goes_on and self._has_asked, False
            self._open_window(_Window(kind, self._card, is_again=goes_on and self._misses > 0, is_asked=asked))

    def _can_announce(self) -> bool:
        return bool(self._reminders) and not self._card and self.may_announce() and self.knows_voice()

    def _waits_for_stop(self) -> bool:
        return self.counts_down() and not self._card and self.may_announce()

    def _open_window(self, window: _Window) -> None:
        if self._window:
            self._window.forget_ahead()
        self._window = window
        self._tail = 0
        # On a busy PC the engine is behind. The owner's time begins when they see that Jarvis listens.
        window.length = -self._microphone.stored
        self._quiet_since = None
        self._speaker.pause(True)
        self._models.vad.reset_states()
        for frame in window.frames:
            self._is_speech(frame)
        if window.needed or window.goes_on:
            self._hear_ahead(window, is_speech=True)
        self._show(window.kind)

    def _close_window(self, owner_spoke: bool) -> None:
        """What was held back while the window was open is let go, or dropped if the owner has said something."""
        if self._window:
            self._window.forget_ahead()
            self._window = None
            if owner_spoke:
                self._speaker.hush()
            self._speaker.pause(False)
        self._quiet_since = None
        self._meter.rest()
        self._show("")

    def _show(self, listening: str) -> None:
        if listening != self._listening:
            self._listening = listening
            self._on_state("listening", listening)

    def _is_speech(self, frame: np.ndarray) -> bool:
        return self._models.vad.predict(frame, frame_size=DETECTOR_PIECE) >= SPEECH_SCORE

    def _has_had_its_time(self, window: _Window) -> bool:
        """A window for the countdown lasts as long as that. It gives way as soon as Jarvis has something to do or to
        say, unless the owner is speaking."""
        if not self.counts_down():
            return True
        return not window.hears_owner and (self._can_announce() or not self._waits_for_stop())

    def _record(self, window: _Window, frame: np.ndarray) -> None:
        if window.is_for_countdown and self._has_had_its_time(window):
            self._close_window(owner_spoke=False)
            return
        self._meter.show(self._sound)
        is_speech = self._is_speech(frame)
        window.frames.append(frame)
        window.length += 1
        window.speech += is_speech
        window.quiet = 0 if is_speech else window.quiet + 1
        if window.ahead or (window.speech >= LEAST_SPEECH and not window.is_for_countdown):
            self._hear_ahead(window, is_speech)
        if window.needed:
            if window.speech >= window.needed:
                window.needed = 0
            elif window.quiet >= ONLY_WAKE_WORD:
                self._end_wake_word(window)
        elif not window.speech:
            del window.frames[:-KEPT_BEFORE_SPEECH]
            if window.is_for_countdown:
                window.length = 0
            elif window.length >= (NOBODY_ANSWERS if window.kind == "answer" or window.is_asked else NOBODY_SPEAKS):
                self._end_unused(window)
        elif window.is_finished or window.length >= LONGEST_WINDOW or window.quiet >= self._patience(window):
            if window.is_finished and (rest := self._stored_frames(self._microphone.stored)):
                # On a busy PC the last words may still be waiting.
                window.frames += rest
                if window.ahead:
                    window.ahead.take(window.frames, goes_on=True)
            self._end_speech(window)

    def _hear_ahead(self, window: _Window, is_speech: bool) -> None:
        """Sends the sound on while it is being recorded. It begins once somebody has called Jarvis or says something."""
        if not window.ahead:
            if not self._service_can_hear():
                return
            is_answer = window.kind == "answer"
            record = partial(self._service.record, is_answer=True) if is_answer else self._service.record
            window.ahead = Ahead(record)
            self._asking = window.ahead.token
        window.ahead.take(window.frames, is_speech)
        if window.quiet == SHORT_PAUSE:
            window.ahead.pause()

    def _patience(self, window: _Window) -> int:
        """How many quiet frames in a row it takes until the owner has finished."""
        text = window.ahead.text if window.ahead else None
        if not text:
            return END_OF_SPEECH
        words = _words_of(text, window.has_name)
        if window.kind == "answer":
            return AFTER_ALL_WORDS if is_stop(words, self._now) or yes_or_no(words, self._now) != "unclear" else END_OF_SPEECH
        return AFTER_ALL_WORDS if sounds_finished(words) else WHILE_THINKING

    def _end_speech(self, window: _Window) -> None:
        """The owner has stopped talking, or has talked for as long as a window lasts."""
        is_answer = window.kind == "answer"
        if window.speech >= (LEAST_SPEECH if is_answer or window.has_name or self.counts_down() else ENOUGH_SPEECH):
            self._meter.rest()
            self._ended_at = time.monotonic()
            self._show("hearing")
            heard = self._transcribe(window)
            if self._window is not window:
                return
            if window.is_for_countdown:
                self._use_overheard(window, heard)
            elif is_answer:
                self._use_answer(window, heard)
            else:
                self._use_command(window, heard)
            return
        if window.speech >= LEAST_SPEECH:
            heard = self._transcribe(window)
            if self._window is not window:
                return
            if self._means_stop(window, heard):
                self._close_window(owner_spoke=True)
                self._stop_everything()
                return
        # A click or a cough
        if window.goes_on:
            self._close_window(owner_spoke=False)
            return
        window.start_again()
        if window.length >= LONGEST_WINDOW:
            self._end_unused(window)

    def _end_unused(self, window: _Window) -> None:
        """Nobody has said anything."""
        self._close_window(owner_spoke=False)
        if window.kind == "wake" and self.counts_down():
            # Whoever has called Jarvis may have said "stop" and think that it has worked.
            self._stop_everything()
            self._say(PC_STAYS_ON)

    def _transcribe(self, window: _Window) -> Heard:
        """Takes a second or two. The window may have been closed by a message meanwhile, which the caller checks.

        When ElevenLabs answers but understands nothing, it may be wrong about that, so Whisper gets the same recording.
        But two that don't agree are no good for a yes. Of anything but English, Whisper would only make words that
        nobody has said. So it does of any noise, and after an answer perhaps nobody has spoken.
        """
        heard = self._ask_service(window) if self._service_can_hear() else None
        # Only whoever has called Jarvis has surely said something.
        has_spoken = window.kind == "wake" and window.speech >= ENOUGH_SPEECH
        if heard and (not heard.is_english or window.kind == "follow_up"):
            if has_spoken and not any(letter.isalnum() for letter in heard.text):
                self._service.missed()
            return heard
        if (heard and heard.is_clear) or not self._waits_for_whisper(window):
            return heard or NOTHING
        second = self._understand_here(window)
        if not heard:
            return second
        if second.is_clear and not second.is_from_hindi and has_spoken:
            self._service.missed()
        return replace(second, is_sure=False)

    @property
    def _now(self) -> str:
        """The language that the owner used last."""
        return language_now(self._language)

    def _ask_service(self, window: _Window) -> Heard | None:
        """None: Whisper has to do it. After a stop, nobody does, because the window is closed."""
        self._asking = token = window.ahead.token if window.ahead else CancelToken()
        # Whoever stops the listening leaves a message first. So either it is here by now, or they find this token.
        self._take_messages()
        if self._window is not window:
            return None
        try:
            ahead = window.ahead.whole() if window.ahead else None
            heard = self._service.hear(np.concatenate(window.frames), token, ahead, window.kind == "answer")
        except Cancelled:
            self._close_window(owner_spoke=False)
            return None
        self._take_messages()
        if not heard:
            return None
        log.event("voice", window=window.kind, speech=window.speech)
        heard = replace(heard, words=_words_of(heard.text, window.has_name))
        if heard.is_clear and self._language:
            self._language.follow(heard.words, heard.language)
        return heard

    def _waits_for_whisper(self, window: _Window) -> bool:
        """It may still be loading when ElevenLabs can't do the job. False: it won't be there, or isn't needed."""
        while self._window is window and not self._models.whisper and self._models.loading and not self._is_stopping:
            self._take_messages(READ_SECONDS)
        return self._window is window and self._models.whisper is not None

    def _understand_here(self, window: _Window) -> Heard:
        """After a hit over Jarvis's own voice, Whisper understands a spoken stop more often with the whole name in
        front of it, and everything else without."""
        heard = self._ask_whisper(window, window.frames, window.has_name)
        is_worth_more = window.before and window.speech <= LITTLE_SPEECH and self._window is window
        if is_worth_more and not is_spoken_stop(heard.words):
            whole = self._ask_whisper(window, window.before + window.frames, has_name=True)
            if is_spoken_stop(whole.words):
                return whole
        return heard

    def _ask_whisper(self, window: _Window, frames: list[np.ndarray], has_name: bool) -> Heard:
        started = time.monotonic()
        sound = np.concatenate(frames).astype(np.float32) / 32768
        # With other temperatures than 0 it would try again and again to make something of what it can't understand.
        found, _ = self._models.whisper.transcribe(
            sound,
            language="en",
            beam_size=1,
            temperature=0.0,
            max_new_tokens=MOST_WORD_PARTS,
            without_timestamps=True,
            condition_on_previous_text=False,
        )
        segments = list(found)
        text = " ".join(segment.text.strip() for segment in segments).strip()
        certainty = min((segment.avg_logprob for segment in segments), default=float("-inf"))
        repetition = max((segment.compression_ratio for segment in segments), default=0.0)
        has_words = any(letter.isalnum() for letter in text)
        is_clear = has_words and certainty >= LEAST_UNDERSTOOD and repetition <= MOST_REPETITION
        words = _words_of(text, has_name)
        # Whisper knows only English, and writes other languages down as words that nobody has said. Where it finds
        # Hindi, or isn't quite sure while the owner talks in another language, it has heard something else.
        is_from_hindi = is_clear and (
            is_hindi(words) or (self._now != "en" and certainty < LEAST_ENGLISH)
        )
        log.event(
            "voice",
            window=window.kind,
            speech=window.speech,
            certainty=certainty,
            letters=letters_of(text),
            question="?" in text,
            taken_for_hindi=is_from_hindi,
            seconds=time.monotonic() - started,
        )
        self._take_messages()
        is_sure = is_clear and certainty >= LEAST_SURE
        return Heard(text, is_clear, is_sure, words, "whisper", is_from_hindi=is_from_hindi, certainty=certainty)

    # Words that Whisper has made of Hindi don't count. Only a stop or a no does nevertheless, because it does no harm.

    def _means_stop(self, window: _Window, heard: Heard) -> bool:
        """After a hit there may be words in front of it, as in "HRS stop". But "bus stop" is a request when Jarvis has
        nothing to do, and so is "gaana band karo", unless it can mean the countdown."""
        if is_stop(heard.words, self._now):
            return True
        if window.kind != "wake" or not self._has_work(window) or not is_spoken_stop(heard.words):
            return False
        return self.counts_down() or not names_what_to_stop(heard.words)

    def _has_work(self, window: _Window) -> bool:
        return window.cut_in or self._busy()

    def _use_command(self, window: _Window, heard: Heard) -> None:
        words = heard.words
        is_understood = heard.is_clear and not heard.is_from_hindi
        if window.goes_on and (not is_understood or adds_nothing(words)):
            # What was sent before stands, and so does what Jarvis has to say to it.
            self._close_window(owner_spoke=False)
        elif heard.is_clear and not words:
            self._chime_and_listen(window)
        elif self._means_stop(window, heard):
            self._close_window(owner_spoke=True)
            self._stop_everything()
        elif window.kind != "follow_up" and self.counts_down():
            self._close_window(owner_spoke=True)
            # A shutdown that nobody wanted can cost work. One that didn't happen costs nothing.
            if not is_understood or yes_or_no(words, self._now) == "no":
                self._stop_everything()
            if is_understood:
                self._send(heard)
            else:
                self._apologize(PC_STAYS_ON, window, was_understood=False)
        elif heard.is_clear and is_dont_stop(words) and self._has_work(window):
            self._close_window(owner_spoke=False)
        elif not heard.is_from_hindi and _may_have_been_a_stop(window, heard):
            self._chime_and_listen(window)
        else:
            self._close_window(owner_spoke=True)
            if is_understood:
                self._send(heard, window.goes_on)
                self._listen_for_more()
            elif window.kind != "follow_up" or (window.is_again and window.speech >= REAL_SPEECH):
                self._apologize(NOT_HEARD, window, was_understood=False)
                self._listen_again()

    def _listen_for_more(self) -> None:
        # While the words were being worked out, the microphone went on.
        self._tail = GOES_ON + self._microphone.stored
        self._tail_speech.clear()

    def _listen_again(self) -> None:
        """So that the owner needn't say the name once more. If it is only noise, that ends by itself."""
        self._misses += 1
        if self._misses <= MOST_MISSES and not self._card:
            self._next = "follow_up"

    def _send(self, heard: Heard, goes_on: bool = False) -> None:
        self._misses = 0
        facts = {"goes_on": True} if goes_on else {}
        if heard.by == "whisper" and self._language:
            # Claude has to know that these may be Hindi words in disguise.
            facts["english_only"] = True
        self._send_text(heard.words, **facts)

    def _use_overheard(self, window: _Window, heard: Heard) -> None:
        """For the countdown. Nobody has called Jarvis, so without the name only a stop or a no is meant for it."""
        if heard.is_clear and heard.words != heard.text:
            self._use_command(window, heard)
        elif heard.is_clear and (is_stop(heard.words, self._now) or yes_or_no(heard.words, self._now) == "no"):
            self._close_window(owner_spoke=True)
            self._stop_everything()
        else:
            self._open_window(_Window("answer"))

    def _use_answer(self, window: _Window, heard: Heard) -> None:
        words = heard.words
        meaning = yes_or_no(words, self._now) if heard.is_clear else "unclear"
        is_understood = heard.is_clear and (meaning == "no" or not heard.is_from_hindi)
        is_sure = is_understood and window.speech >= ENOUGH_SPEECH and heard.is_sure
        self._close_window(owner_spoke=True)
        if heard.is_clear and not words:
            # Only the name. Whoever calls Jarvis although it listens already gives the answer next.
            self._speaker.chime()
            self._open_window(_Window("answer", window.card))
            return
        if heard.is_clear and is_stop(words, self._now):
            self._stop_everything()
        elif meaning == "no":
            self._answer_card(window.card.id, "no")
        elif meaning == "yes" and is_sure:
            self._answer_card(window.card.id, "yes")
        elif not self._has_asked_again:
            self._has_asked_again = True
            self._apologize(YES_OR_NO, window, is_understood)
            self._next = "answer"

    def _apologize(self, line: Line, window: _Window, was_understood: bool) -> None:
        """Says once why it didn't understand. A short noise says nothing about the language, so it doesn't count."""
        knows_only_english = not (self._language and self._service_can_hear())
        is_worth_it = not was_understood and window.speech >= REAL_SPEECH and not self._has_explained
        if is_worth_it and knows_only_english:
            self._has_explained = True
            self.on_only_english()
            self._say(line, ONLY_ENGLISH)
        else:
            self._say(line)

    def _say(self, *lines: Line) -> None:
        if self._speaker.on:
            for line in lines:
                say_line(line, language_now(self._language), self._speaker.say)
        else:
            # The window is in English. A second hint would take the place of the first.
            self._emit({"type": "hint", "text": " ".join(line.en for line in lines)})


def level_event(sound: Sound) -> Event:
    return {"type": "level", "value": sound.level, "bands": sound.bands}


def _may_have_been_a_stop(window: _Window, heard: Heard) -> bool:
    """Over Jarvis's own voice a "stop" can come out as something else, and then Whisper isn't sure of it. Sent to
    Claude, that would begin a request that nobody has made. By now Jarvis is silent, so the owner can say it again."""
    is_short = window.speech <= LITTLE_SPEECH
    return bool(window.before) and is_short and heard.certainty < LEAST_OVER_OWN_VOICE


def _words_of(text: str, has_name: bool) -> str:
    """Without the name. has_name: the recording begins with it, so whatever stands there is the name."""
    return after_name(text) if has_name else strip_wake_words(text)
