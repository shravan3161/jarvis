"""Decides when ElevenLabs speaks and listens, and with which voice, and lets it rest where it can't.

Whatever goes wrong, whoever asks gets to know at once, and Piper and Whisper do the work instead.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any, Literal

import numpy as np

from jarvis import log
from jarvis.cancel import Cancelled, CancelToken
from jarvis.events import Changes
from jarvis.language import LastLanguage, is_foreign, listened_for, words_of
from jarvis.tongues import code_of
from jarvis.voice.asking import Asker
from jarvis.voice.choice import Candidate, best_voices
from jarvis.voice.devices import HEARD_RATE
from jarvis.voice.elevenlabs import ElevenLabs, Recording, ServiceProblem, Transcript
from jarvis.voice.outage import Outages, Side, sides_of
from jarvis.voice.problems import CONCERNS_BOTH, Advice, about_model, about_new_voice, advice_for
from jarvis.voice.text import is_short_refusal

if TYPE_CHECKING:
    from jarvis.events import Event
    from jarvis.paths import Environment
    from jarvis.settings import Settings
    from jarvis.voice.shelf import Shelf

SAMPLE = "Hello, I'm Jarvis. What can I do for you?"
SAMPLE_WITH_HINDI = "Hello, I'm Jarvis. नमस्ते, बताइए, क्या मदद चाहिए?"
SILENCE_SECONDS = 0.5
MOST_TRIED = 3

# How certain ElevenLabs has to be of the words, from 0 downwards: on average, and for a yes of each of them.
LEAST_CLEAR = -1.0
LEAST_SURE = -0.3
MOST_MISSED = 3
FEW_WORDS = 2
# How certain it has to be of the language: of so few words, and of any
SURE_OF_LANGUAGE = 0.9
LEAST_SURE_OF_LANGUAGE = 0.5
ENGLISH = ("en", "eng")


@dataclass(frozen=True)
class Heard:
    """What the owner said.

    is_sure: it can count as a yes.
    words: the text without the name in front.
    is_english: what isn't, only ElevenLabs can judge.
    is_from_hindi: Whisper knows only English, and seems to have made these words of something else.
    language: the one that ElevenLabs took it for, or "" if it had been told which one to expect.
    certainty: how certain Whisper is of the words, from 0 downwards. What ElevenLabs says of its words has been judged
    already, so there it stays 0.
    """

    text: str
    is_clear: bool
    is_sure: bool
    words: str = ""
    by: Literal["elevenlabs", "whisper"] = "elevenlabs"
    is_english: bool = True
    is_from_hindi: bool = False
    certainty: float = 0.0
    language: str = ""


NO_VOICE = Candidate("", "", "")


class VoiceService:
    """Can be used from any thread. The lock only guards the fields: nothing slow happens under it."""

    def __init__(
        self,
        env: Environment,
        settings: Settings,
        save: Callable[[dict[str, Any]], None],
        emit: Callable[[Event], None],
        on_change: Callable[[], None],
        shelf: Shelf | None = None,
        language: LastLanguage | None = None,
    ) -> None:
        self._shelf = shelf
        self._language = language or LastLanguage(settings.language)
        self._url = env.voice_url
        self._model = settings.voice_model
        self._save = save
        self._emit = emit
        self._token = CancelToken()
        self._lock = threading.Lock()
        # Made anew for every key. What comes back over an old one doesn't count any more.
        self._asker: Asker | None = None
        self._is_wanted = settings.voice_service == "auto"
        self._voice = Candidate(settings.voice_id, settings.voice_name, "")
        # The one that ElevenLabs has taken away, until there is a new one.
        self._lost = NO_VOICE
        self._useless: set[str] = set()
        self._outages = Outages()
        self._missed = 0
        self._last_was_english = True
        # What a search finds only counts if the owner hasn't decided anything since it began.
        self._decisions = 0
        self._is_searching = False

        self._abilities: Changes[tuple[bool, ...]] = Changes(lambda now: on_change(), known=(False, False, False))
        self._name_shown: Changes[str] = Changes(self._show_name)
        self._notices: Changes[dict[str, Advice]] = Changes(self._show_notices, known={})
        self._notices_shown: dict[str, Advice] = {}

    # What is possible now

    @property
    def knows_hindi(self) -> bool:
        """With ElevenLabs the owner can talk in Hindi and all the other languages, too, unless they want only English."""
        return bool(self._language)

    @property
    def sample_text(self) -> str:
        return SAMPLE_WITH_HINDI if self.knows_hindi else SAMPLE

    @property
    def can_speak(self) -> bool:
        """Where only a voice is missing, this also starts the search for one."""
        with self._lock:
            is_ready, has_voice = self._is_ready("speak"), bool(self._voice.id)
        if is_ready and not has_voice:
            self._search()
        return is_ready and has_voice

    @property
    def is_speaking_well(self) -> bool:
        """As can_speak, but only looks, and starts nothing."""
        with self._lock:
            return self._is_ready("speak") and bool(self._voice.id)

    @property
    def can_hear(self) -> bool:
        with self._lock:
            return self._is_ready("hear")

    @property
    def is_searching(self) -> bool:
        """Whether it can speak will be known in a moment."""
        return self._is_searching

    @property
    def has_key(self) -> bool:
        return self._asker is not None

    @property
    def is_wanted(self) -> bool:
        """The owner hasn't chosen the built-in voice."""
        return self._is_wanted

    @property
    def voice(self) -> Candidate | None:
        """The chosen voice, also while it can't be used."""
        with self._lock:
            return self._voice if self._is_wanted and self._voice.id else None

    def _is_ready(self, side: Side) -> bool:
        return self._asker is not None and self._is_wanted and not self._outages.is_resting(side)

    # Starting, stopping, and what the owner decides

    def start(self, key: str | None) -> None:
        if key and self._url:
            self._asker = self._make_asker(key)
            self._search()
        self._tell()

    def stop(self) -> None:
        self._token.cancel()
        if self._asker:
            self._asker.link.close()

    def set_key(self, key: str) -> None:
        with self._lock:
            before, self._asker = self._asker, self._make_asker(key)
            self._useless.clear()
            self._decide(is_wanted=True)
        if before:
            before.link.close()
        self._save({"voice_service": "auto"})
        self._tell()

    def use(self, voice: Candidate | None) -> None:
        with self._lock:
            self._decide(is_wanted=voice is not None)
            if voice:
                self._voice, self._lost = voice, NO_VOICE
                self._useless.discard(voice.id)
        if voice:
            self._save({"voice_service": "auto", "voice_id": voice.id, "voice_name": voice.name})
        else:
            self._save({"voice_service": "built-in"})
        self._tell()

    def _make_asker(self, key: str) -> Asker:
        link = ElevenLabs(key, self._url)
        return Asker(link, self._model, lambda model: self._tell_news(about_model(model)))

    def _decide(self, is_wanted: bool) -> None:
        self._decisions += 1
        self._is_wanted = is_wanted
        self._outages = Outages()
        self._missed = 0

    # Speaking and listening

    def speak(self, text: str, previous: str, token: CancelToken) -> Iterator[np.ndarray]:
        """Passes on the sound as it arrives. After a failure, somebody else has to say the sentence."""
        with self._lock:
            asker, voice = self._asker, self._voice
        if not asker or not voice.id:
            raise ServiceProblem("no_voice")
        shelf = self._shelf if self._shelf and self._shelf.is_for(text) else None
        voice_and_model = f"{voice.id} {self._model}"
        if shelf and (kept := shelf.get(voice_and_model, text)) is not None:
            yield kept
            return
        began = time.monotonic()
        sounds = []
        try:
            # What is kept for later goes with any sentence before it.
            for sound in asker.say(voice.id, text, "" if shelf else previous, token, self._language.now):
                if shelf:
                    sounds.append(sound)
                yield sound
        except ServiceProblem as problem:
            if _blames_the_voice(problem):
                self._lose(asker, voice)
            elif problem.reason != "too_long":
                self._fail(asker, problem, began)
            raise
        self._work(asker, "speak", began)
        if shelf and sounds:
            shelf.put(voice_and_model, text, np.concatenate(sounds))

    def too_slow(self) -> None:
        self._fail(self._asker, ServiceProblem("timeout"), time.monotonic())

    def record(self, token: CancelToken, is_answer: bool = False) -> Recording | None:
        """Begins to hear what is still being said. None: that isn't possible now. is_answer: mostly a yes or a no."""
        with self._lock:
            asker = self._asker if self._is_ready("hear") else None
        return asker.record(token, listened_for(self._language, is_answer)) if asker else None

    def hear(
        self, samples: np.ndarray, token: CancelToken, ahead: Recording | None = None, is_answer: bool = False
    ) -> Heard | None:
        """ahead: what record() has got of the same recording. is_answer: mostly a yes or a no."""
        with self._lock:
            asker = self._asker if self._is_ready("hear") else None
        if not asker:
            return None
        began = time.monotonic()
        try:
            transcript = asker.understand(samples, token, ahead, listened_for(self._language, is_answer))
            if self._is_too_short(transcript):
                transcript = self._ask_again(asker, samples, token, transcript)
        except ServiceProblem as problem:
            if problem.reason != "too_long":
                self._fail(asker, _as_refusal(problem), began)
            return None
        self._work(asker, "hear", began)
        heard = self._judge(transcript)
        if heard.is_clear:
            self._missed = 0
        self._last_was_english = heard.is_english
        return heard

    def _is_too_short(self, transcript: Transcript) -> bool:
        """Of a word or two ElevenLabs often can't tell the language, and then it hears "Huh" instead of the Hindi yes."""
        is_free = self._language.choice == "auto" and not transcript.is_told
        is_short = 0 < len(words_of(transcript.text)) <= FEW_WORDS
        return is_free and is_short and transcript.language_certainty < SURE_OF_LANGUAGE

    def _ask_again(self, asker: Asker, samples: np.ndarray, token: CancelToken, first: Transcript) -> Transcript:
        """The same, but now it hears which language it has been so far."""
        try:
            return asker.understand(samples, token, languages=listened_for(self._language, is_answer=True))
        except ServiceProblem:
            return first

    def _judge(self, transcript: Transcript) -> Heard:
        """Of a noise it makes words too, in any language, but then it isn't certain of them. What isn't English nobody
        could check, so where it says nothing about that, the words are taken as they are. And a no or a stop always
        counts there, because nothing bad can come of it."""
        has_words = any(letter.isalnum() for letter in transcript.text)
        is_english = not self.knows_hindi or (
            transcript.language in ENGLISH and not any(map(is_foreign, transcript.text))
        )
        is_doubtful = transcript.mean is not None and transcript.mean < LEAST_CLEAR
        is_clear = has_words and (not is_doubtful or (not is_english and is_short_refusal(transcript.text)))
        is_sure = is_clear and transcript.lowest is not None and transcript.lowest >= LEAST_SURE
        is_known = not transcript.is_told and transcript.language_certainty >= LEAST_SURE_OF_LANGUAGE
        language = code_of(transcript.language) if is_known else ""
        return Heard(transcript.text, is_clear, is_sure, is_english=is_english, language=language)

    def missed(self) -> None:
        """The last answer had no words, although there must have been some. If that goes on, it is no use."""
        self._missed += 1
        if self._missed < MOST_MISSED:
            return
        self._missed = 0
        asker = self._asker
        # Where nobody else can understand it, the form of the request gets another chance.
        if self._last_was_english or not asker or not asker.listen_modestly():
            self._fail(asker, ServiceProblem("bad_answer", use="hear"), time.monotonic())

    # For the panel, which tells the owner itself what goes wrong. It only asks when there is a key.

    def voices(self, token: CancelToken) -> list[Candidate]:
        asker, began = self._asker, time.monotonic()
        try:
            return self.best_of(asker.link.voices(token))
        except ServiceProblem as problem:
            # Reading the voices may be forbidden although speaking isn't.
            if problem.reason in CONCERNS_BOTH:
                self._fail(asker, problem, began, is_told=False)
            raise

    def best_of(self, found: list[Any]) -> list[Candidate]:
        return best_voices(found, date.today(), self.knows_hindi)

    def pick(self, token: CancelToken) -> tuple[Candidate, np.ndarray]:
        asker, began = self._asker, time.monotonic()
        try:
            return self._pick(asker, token)
        except ServiceProblem as problem:
            self._fail(asker, problem, began, is_told=False)
            raise

    def sample(self, voice_id: str, token: CancelToken) -> np.ndarray:
        asker, began = self._asker, time.monotonic()
        try:
            sound = self._sample(asker, voice_id, token)
        except ServiceProblem as problem:
            if _blames_the_voice(problem):
                self._useless.add(voice_id)
            else:
                self._fail(asker, problem, began, is_told=False)
            raise
        self._work(asker, "speak", began)
        return sound

    def may_hear(self, token: CancelToken) -> bool:
        asker, began = self._asker, time.monotonic()
        try:
            asker.may_hear(np.zeros(round(SILENCE_SECONDS * HEARD_RATE), np.int16), token)
        except ServiceProblem as problem:
            if problem.reason in ("bad_key", "no_permission", "no_credit"):
                self._fail(asker, problem, began, is_told=False, sides=("hear",))
                return False
        return True

    # Finding a voice

    def _pick(self, asker: Asker, token: CancelToken) -> tuple[Candidate, np.ndarray]:
        """Takes the voice in use if this account has it, and otherwise the best one that really works."""
        decisions, in_use = self._decisions, self._voice.id
        found = [voice for voice in self.best_of(asker.link.voices(token)) if voice.id not in self._useless]
        found.sort(key=lambda voice: voice.id != in_use)
        failure = ServiceProblem("no_voice", use="voices")
        for voice in found[:MOST_TRIED]:
            began = time.monotonic()
            try:
                sound = self._sample(asker, voice.id, token)
            except ServiceProblem as problem:
                if not _blames_the_voice(problem):
                    raise
                self._useless.add(voice.id)
                is_gone = problem.reason == "voice_gone"
                failure = ServiceProblem("no_voice", use="voices") if is_gone else _as_refusal(problem)
            else:
                self._take(voice, decisions)
                self._work(asker, "speak", began)
                return voice, sound
        raise failure

    def _sample(self, asker: Asker, voice_id: str, token: CancelToken) -> np.ndarray:
        return np.concatenate(list(asker.say(voice_id, self.sample_text, "", token)))

    def _take(self, voice: Candidate, decisions: int) -> None:
        with self._lock:
            if decisions != self._decisions:
                raise Cancelled
            self._voice = voice
        self._save({"voice_id": voice.id, "voice_name": voice.name})

    def _lose(self, asker: Asker, voice: Candidate) -> None:
        """ElevenLabs doesn't speak with this voice any more."""
        with self._lock:
            if asker is not self._asker or voice != self._voice:
                return
            self._useless.add(voice.id)
            self._voice, self._lost = NO_VOICE, voice
        self._tell()
        self._search()

    def _search(self) -> None:
        with self._lock:
            if self._is_searching or not self._is_ready("speak"):
                return
            self._is_searching = True
        threading.Thread(target=self._find_voice, name="voice-choice", daemon=True).start()

    def _find_voice(self) -> None:
        """The thread `voice-choice`. At the start it also loads what the first sentence would have to wait for."""
        asker, began = self._asker, time.monotonic()
        try:
            asker.link.prepare()
            if not self._voice.id:
                voice, _ = self._pick(asker, self._token)
                if self._lost.id:
                    self._tell_news(about_new_voice(self._lost.name or self._lost.id, voice.name))
                    self._lost = NO_VOICE
        except Cancelled:
            pass
        except ServiceProblem as problem:
            self._fail(asker, problem, began)
        except Exception:
            log.error("voice-choice")
        finally:
            self._is_searching = False
            self._tell()

    # What requests have shown, and what the window shows of that

    def _work(self, asker: Asker, side: Side, began: float) -> None:
        with self._lock:
            if asker is not self._asker:
                return
            self._outages.work(side, began)
        self._tell()

    def _fail(
        self,
        asker: Asker | None,
        problem: ServiceProblem,
        began: float,
        is_told: bool = True,
        sides: tuple[Side, ...] = (),
    ) -> None:
        with self._lock:
            if asker is not self._asker:
                return
            self._outages.fail(problem, sides or sides_of(problem), began, is_told)
        self._tell()

    def _tell(self) -> None:
        """Passes on what is new: the voice in the status line, the notices, and what is possible now."""
        self._name_shown.update(self._find_name)
        self._notices.update(self._find_notices)
        self._abilities.update(self._find_abilities)

    def _find_name(self) -> str:
        with self._lock:
            speaks = self._asker and self._is_wanted and self._voice.id and not self._outages.is_out("speak")
            return f"Voice: {self._voice.name or 'ElevenLabs'}" if speaks else "Voice: built-in"

    def _find_notices(self) -> dict[str, Advice]:
        with self._lock:
            told = self._outages.told()
        return {notice_id: self.advice_for(problem) for notice_id, problem in told.items()}

    def advice_for(self, problem: ServiceProblem) -> Advice:
        return advice_for(problem, loses_hindi=self.knows_hindi)

    def _find_abilities(self) -> tuple[bool, ...]:
        with self._lock:
            return self._is_ready("speak") and bool(self._voice.id), self._is_ready("hear"), self._is_searching

    def _show_name(self, name: str) -> None:
        self._emit({"type": "voice_used", "text": name, "can_open": self._url is not None})

    def _show_notices(self, now: dict[str, Advice]) -> None:
        for notice_id in self._notices_shown.keys() - now.keys():
            self._emit({"type": "notice_clear", "id": notice_id})
        for notice_id, advice in now.items():
            if self._notices_shown.get(notice_id) != advice:
                self._emit(_notice(notice_id, advice))
        self._notices_shown = now

    def _tell_news(self, advice: Advice) -> None:
        self._emit(_notice("elevenlabs-news", advice))


def _blames_the_voice(problem: ServiceProblem) -> bool:
    """When even the simplest request is turned down, it is the voice. Its code may be one that nobody knows yet."""
    return problem.reason in ("voice_gone", "refused", "no_model")


def _as_refusal(problem: ServiceProblem) -> ServiceProblem:
    if problem.reason in ("no_model", "voice_gone"):
        return ServiceProblem("refused", problem.words, problem.use, problem.request_id)
    return problem


def _notice(notice_id: str, advice: Advice) -> Event:
    return {
        "type": "notice",
        "id": notice_id,
        "text": advice.text,
        "action": advice.action,
        "action_label": advice.label,
        "link": advice.link,
    }
