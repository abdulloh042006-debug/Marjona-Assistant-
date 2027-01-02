"""Bind the actual Qt composer and final speech transcripts to one handler."""
from __future__ import annotations

import threading
import time
import uuid

from PyQt6.QtCore import QObject, Qt, pyqtSignal

from . import commands as cmd


class LocalInput(QObject):
    done = pyqtSignal(object)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.handler = cmd.Handler()
        self._pending = threading.Lock()
        self._revoked = threading.Event()
        self.done.connect(self._report, Qt.ConnectionType.QueuedConnection)

    def revoke(self):
        self._revoked.set()
        self._revoked = threading.Event()

    def typed(self, text):
        return self._accept(text, cmd.Source.COMPOSER)

    def _accept(self, text, source, request_id=None):
        action = cmd.parse(text)
        if action is None:
            return False
        win, revoke = self.window, self._revoked

        def allowed():
            return not (revoke.is_set() or win._auth_lock_active or getattr(win, "_chat_plan_mode", False))

        if not allowed() or source is cmd.Source.UNTRUSTED:
            return True
        if not self._pending.acquire(blocking=False):
            self.done.emit(cmd.Result("Mahalliy amal davom etmoqda. Boshqa so‘rov qabul qilinmadi."))
            return True
        event_id = request_id or str(uuid.uuid4())

        def handle():
            try:
                try:
                    result = self.handler.handle(action, source, request_id=event_id, permitted=allowed)
                except Exception:
                    result = cmd.Result(cmd.FAILED)
                if allowed():
                    self.done.emit(result)
            except RuntimeError:
                pass  # Window already closed.
            finally:
                self._pending.release()

        threading.Thread(target=handle, name="bolam-local-input", daemon=True).start()
        return True

    def _report(self, result):
        if self.window._auth_lock_active:
            return
        self.window._append_activity("SYS: " + result.text)
        if result.restart and self.window.close():  # normal unsaved-editor checks still apply
            self.window._bolam_restart = True


def speech(live, text, *, local):
    """Consume the final STT result before local model dispatch or logging.

    Existing push-to-talk authorizes a single reversible desktop action. It
    does not identify a speaker. Sending requires an independent owner verifier
    bound to this exact local turn, absent in stock JARVIS.
    """
    window = getattr(live.ui, "_win", None)
    controller = getattr(window, "_bolam_input", None)
    token = getattr(live, "_bolam_ptt", None)
    live._bolam_ptt = None
    if controller is None or cmd.parse(text) is None:
        return False
    if (not local or live.ui.auth_locked or live.ui.muted or not live._awake or live._phone_active
            or time.monotonic() - live._phone_heard < 3 or live._is_speaking or live._tail_active()
            or live._interrupted or live._inputlock.is_held()):
        return True
    source = cmd.Source.LOCAL_SPEECH
    request_id = None
    if token and live._ptt_enabled and 0 <= time.monotonic() - token[0] <= 8:
        request_id = token[1]
        source = cmd.Source.DESKTOP_PUSH_TO_TALK
        owner = getattr(live, "_bolam_owner_verifier", None)
        if callable(owner) and owner(request_id, text) is True:
            source = cmd.Source.VERIFIED_OWNER_SPEECH
    return controller._accept(text, source, request_id)
