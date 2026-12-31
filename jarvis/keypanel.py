"""The panel on which the owner pastes their Claude key, and the check of what was pasted."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import TYPE_CHECKING

from jarvis import log
from jarvis.brain.mind import CallFailed, Mind, connect
from jarvis.brain.problems import TEXTS, problem_from
from jarvis.cancel import Cancelled, CancelToken
from jarvis.key import KeyProblem, clean_key, read_env, restore_env, save_key
from jarvis.store import SaveError

if TYPE_CHECKING:
    from jarvis.events import Event
    from jarvis.paths import Environment

CHECKING = "Checking the key..."
WORKS = "The key works. Welcome."
WELCOME_SECONDS = 1.5
NOT_ACCEPTED = "Claude didn't accept that key. Copy the whole key and try again, or create a new one."
NO_LONGER_ACCEPTED = "Claude no longer accepts your key. Create a new one and paste it here."
NOT_CHECKED = "The key is saved, but Jarvis couldn't check it. {problem}"


class KeyPanel:
    """use is called with a key that works, or that couldn't be checked but is saved, and after once the panel has
    closed."""

    def __init__(
        self,
        env: Environment,
        model: Callable[[], str],
        emit: Callable[[Event], None],
        use: Callable[[str], None],
        after: Callable[[], None] = lambda: None,
        connect: Callable[[str, str], Mind] = connect,
        may_close: Callable[[], bool] = lambda: False,
    ) -> None:
        """may_close: there is a key that works, so the owner can also leave the panel without a new one."""
        self.is_open = False
        self._paths = env.paths
        self._base_url = env.base_url
        self._model = model
        self._emit = emit
        self._use = use
        self._after = after
        self._connect = connect
        self._may_close = may_close
        self._token = CancelToken()
        self._lock = threading.Lock()
        self._is_checking = False
        self._message, self._kind = "", "info"

    def open(self) -> None:
        """Shows the panel, with what it said last."""
        self._show(self._message, self._kind)

    def close(self) -> None:
        """The owner keeps the key they have. A key that is being checked closes the panel itself."""
        with self._lock:
            if self.is_open and not self._is_checking and self._may_close():
                self._close()

    def refuse(self) -> None:
        """Claude has turned down the key that worked until now."""
        self._show(NO_LONGER_ACCEPTED, "error")

    def save(self, text: str) -> None:
        with self._lock:
            if self._is_checking:
                return
            self._is_checking = True
        try:
            key = clean_key(text)
        except KeyProblem as problem:
            self._show(str(problem), "error")
            self._is_checking = False
            return
        self._show(CHECKING, "busy")
        threading.Thread(target=self._run, args=(key,), name="key-check", daemon=True).start()

    def stop(self) -> None:
        self._token.cancel()

    def _run(self, key: str) -> None:
        try:
            self._save_and_check(key)
        except SaveError as problem:
            self._show(str(problem), "error")
        except Cancelled:
            pass
        except OSError as error:
            self._show(str(SaveError.about("The key", error)), "error")
        except Exception:
            log.error("key-check")
            self._show(TEXTS["internal"], "error")
        finally:
            self._is_checking = False
        if not self.is_open:
            self._after()

    def _save_and_check(self, key: str) -> None:
        before = read_env(self._paths)
        save_key(self._paths, key)
        client = self._connect(key, self._base_url)
        model = self._model()
        try:
            client.check_model(model, self._token)
        except CallFailed as failed:
            found = problem_from(failed, first_call=True, model=model)
            log.event("problem", code=found.code, where="key-check")
            if found.code == "bad_key":
                restore_env(self._paths, before)
                self._show(NOT_ACCEPTED, "error")
                return
            self._use(key)
            self._close()
            self._emit(
                {
                    "type": "notice",
                    "id": "key",
                    "text": NOT_CHECKED.format(problem=found.text),
                    "action": "link" if found.link else "",
                    "action_label": found.link_label,
                    "link": found.link,
                }
            )
        else:
            self._use(key)
            self._show(WORKS, "ok")
            self._token.wait(WELCOME_SECONDS)
            self._close()
        finally:
            client.close()

    def _show(self, message: str, kind: str) -> None:
        self.is_open = True
        self._message, self._kind = message, kind
        self._emit({"type": "key_panel", "open": True, "message": message, "kind": kind, "can_close": self._may_close()})

    def _close(self) -> None:
        self.is_open = False
        self._message, self._kind = "", "info"
        self._emit({"type": "key_panel", "open": False, "message": "", "kind": "info"})
