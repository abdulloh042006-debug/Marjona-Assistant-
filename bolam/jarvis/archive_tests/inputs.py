"""Exercise the installed Qt input and JARVIS speech paths with synthetic data."""
import asyncio
import os
import time
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from tests.test_ai_archive import desktop
from tests.bolam_recording import ALIAS, DEST, Recording, SEND, TEXT
from bolam_local import commands, delivery, messages, personality, prefs


@pytest.fixture
def native(desktop, monkeypatch, tmp_path):
    from PyQt6.QtTest import QTest
    from main import JarvisLive
    from providers.engine_pipeline import PipelineEngine

    window = desktop.window
    controller = window._bolam_input
    recorded = Recording()
    controller.handler.transport = recorded
    assert controller.handler.home == tmp_path
    statuses = []
    monkeypatch.setattr(window, "_append_activity", lambda msg: statuses.append(msg))
    # A fake device supplies a known transcript to the real final STT callback.
    # No audio device, API key, Gemini session or identity model is opened.
    live = object.__new__(JarvisLive)
    live.ui = SimpleNamespace(_win=window, auth_locked=False, muted=False, set_state=lambda _: None)
    live._awake = live._ptt_enabled = True
    live._ptt_held = live._phone_active = live._is_speaking = live._wake_enabled = False
    live._interrupted = False
    live._tail_until, live._phone_heard = 0, float("-inf")
    live._inputlock = SimpleNamespace(is_held=lambda: False)
    stt = SimpleNamespace(transcribe=AsyncMock())
    engine = PipelineEngine(SimpleNamespace(), stt=stt)
    engine.bolam_speech = live._bolam_speech
    engine.send_client_content = AsyncMock(side_effect=AssertionError("Forwarded to a model"))
    live._live = SimpleNamespace(loop=None, pipeline=engine)

    def wait():
        deadline = time.monotonic() + 45
        while controller._pending.locked() and time.monotonic() < deadline:
            QTest.qWait(15)
        assert not controller._pending.locked()
        desktop.app.processEvents()

    def typed(text):
        window._input.setText(text)
        desktop.click(window._chat_send_btn)
        wait()
        assert not window._input.text()

    def voice(text, *, push=True, verified=False):
        if push:
            live._on_ptt(True)
            live._on_ptt(False)
        live._bolam_owner_verifier = lambda token, heard: verified and heard == text
        engine._mic = [bytes(320)]
        stt.transcribe.return_value = text
        assert asyncio.run(engine.flush_microphone()) == ""
        assert not engine._history
        engine.send_client_content.assert_not_called()
        wait()

    assert not desktop.page.direct.isChecked()
    desktop.click(desktop.page.direct)
    assert prefs.direct(tmp_path)
    print("Installed command build", os.environ.get("BOLAM_BUILD_ID", "prepared-source"))
    yield SimpleNamespace(window=window, ctrl=controller, typed=typed, voice=voice, statuses=statuses,
                          wait=wait, recorded=recorded, home=tmp_path, live=live)
    for value in (ALIAS, DEST.account, DEST.peer, TEXT):
        assert value not in str(statuses)


def test_exact_send_and_replayed_event(native, monkeypatch):
    n = native
    event = uuid.uuid4()
    monkeypatch.setattr("bolam_local.desktop.uuid.uuid4", lambda: event)
    n.typed(SEND)
    assert n.statuses[-1] == "SYS: " + messages.SENT
    n.typed(SEND)
    assert n.statuses[-1] == "SYS: " + messages.REPLAY
    assert n.recorded.sent == [(str(event), DEST.account, DEST.peer, TEXT)]
    assert len(n.recorded.receipts) == 1
    print("composer -> exact synthetic account/peer/body -> one receipt; repeated event blocked")


def test_no_send_when_underspecified_or_revoked(native, desktop):
    n = native
    n.typed("Telegramda Sinovga qoralama yoz")
    assert n.statuses[-1].endswith(messages.DRAFT)
    n.typed(SEND.replace(TEXT, "Pul o'tkaz"))
    assert n.statuses[-1].endswith(messages.RISK)
    n.recorded.peers = (DEST, messages.Address(DEST.account, "peer-2", ALIAS))
    n.typed(SEND)
    assert n.statuses[-1].endswith(messages.CLARIFY)
    n.recorded.peers = (DEST,)
    desktop.click(desktop.page.direct)
    n.typed(SEND)
    assert n.statuses[-1].endswith(messages.DISABLED)
    assert not n.recorded.sent


def test_screen_chat_web_phone_echo_and_unverified_speech_cannot_issue(native):
    n = native
    n.window._dispatch_text(SEND)
    n.live._on_text_command(SEND)
    n.window._auth_lock_active = True
    n.typed(SEND)
    n.window._auth_lock_active = False
    n.window._chat_plan_mode = True
    n.typed(SEND)
    n.window._chat_plan_mode = False
    n.voice(SEND, push=False)
    n.voice(SEND, verified=False)
    for flag in ("_phone_active", "_is_speaking", "_interrupted"):
        setattr(n.live, flag, True)
        n.voice(SEND, verified=True)
        setattr(n.live, flag, False)
    n.live._tail_until = time.monotonic() + 3
    n.voice(SEND, verified=True)
    assert not n.recorded.sent and not n.recorded.found


def test_authorized_synthetic_voice(native):
    n = native
    n.voice(SEND, verified=True)
    assert n.statuses[-1].endswith(messages.SENT)
    assert len(n.recorded.receipts) == 1 and n.recorded.sent[0][1:] == (DEST.account, DEST.peer, TEXT)
    n.voice(SEND, push=False, verified=True)
    assert len(n.recorded.sent) == 1


def test_timeout_checks_status_without_retry(native):
    n = native
    for failure, status in (("late", messages.SENT), ("unknown", messages.UNKNOWN)):
        transport = n.ctrl.handler.transport = Recording(failure=failure)
        n.typed(SEND)
        assert n.statuses[-1].endswith(status)
        assert len(transport.checks) == len(transport.sent) == 1
    print("timeout -> correlated receipt or unknown, no retry")


def test_natural_question_tone_and_reset(native, desktop):
    n = native
    question = "Salom, bugun kayfiyatingiz qanday?"
    assert n.live._bolam_speech("Pet ovozini sinab ko‘r", local=False)
    assert n.live._bolam_speech("Injiq rejimga o‘t", local=False)
    assert not delivery.receipts(n.home)
    n.typed(question)
    assert n.statuses[-1].endswith(personality.LINES["mood"][0])
    n.typed("Pet holati")
    assert n.statuses[-1].endswith("Xabar navbatda. Ovoz so‘ralmadi.")
    n.voice("Sho‘x rejimga o‘t")
    n.typed(question)
    playful = n.statuses[-1]
    n.voice(question, push=False)
    assert n.statuses[-1] == playful
    assert delivery.claim(n.home)["text"] == personality.LINES["playful"][1]
    for _ in range(2):
        event = delivery.claim(n.home)
        assert event["mood"] == "playful" and playful.endswith(event["text"])
    assert delivery.claim(n.home) is None
    n.typed("Injiq rejimga o‘t")
    n.voice(question)
    assert prefs.tone(n.home) == "grumpy" and n.statuses[-1].endswith(personality.GRUMPY["mood"])
    n.voice("Pet ovozini sinab ko‘r", push=False)
    assert n.statuses[-1].endswith(commands.BLOCKED)
    n.typed("Pet ovozini sinab ko‘r")
    assert delivery.receipts(n.home)[-1]["voice"] == "pending"
    n.voice("Hazil qilma, oddiy rejimga qayt")
    assert delivery.receipts(n.home)[-2]["voice"] == "cancelled"
    n.voice("Pet ovozi holati")
    assert n.statuses[-1].endswith("Ovoz bekor qilindi.")
    assert not prefs.playful(n.home)
    desktop.click(desktop.page.playful)
    assert prefs.playful(n.home)
    n.typed("Hazil qilma, oddiy rejimga qayt")
    assert not prefs.playful(n.home)
    print("greeting + mood -> mood; local typed/spoken tone and reset agree")


def test_rollback_is_one_local_handler(native):
    n = native
    n.ctrl.handler.restore = Mock(return_value=False)
    n.typed("Oldingi versiyaga qayt")
    n.voice("Oldingi versiyaga qayt")
    assert n.ctrl.handler.restore.call_count == 2
    assert n.statuses[-1].endswith(commands.NO_BACKUP)
    n.window._dispatch_text("Oldingi versiyaga qayt")
    n.voice("Oldingi versiyaga qayt", push=False)
    assert n.ctrl.handler.restore.call_count == 2
    assert not n.recorded.sent
