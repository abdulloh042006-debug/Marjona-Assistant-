"""An external pytest case for a disposable versioned installation only."""
import json
import os
from pathlib import Path

from tests.test_ai_archive import desktop
from tests.test_bolam_inputs import native
from bolam_local import commands, messages
from tests.bolam_recording import SEND


def test_installed_recovery_via_input(native, monkeypatch):
    # The catalog UI fixture deliberately clears this environment variable.
    # Recovery must use the pinned synthetic mount, not an empty test HOME.
    monkeypatch.setenv("JARVIS_AI_ARCHIVE_ROOT", "/archive")
    root = Path.cwd().parents[2]
    assert Path("/lab") in root.parents and root.name in {"typed", "spoken"}
    assert Path(commands.__file__).resolve().parents[1] == Path.cwd()
    assert os.environ["BOLAM_BUILD_ID"] == "B"
    assert native.ctrl.handler.restore is commands.rollback
    # The same window on this exact build runs a dummy send, then a rollback.
    native.typed(SEND)
    assert native.statuses[-1].endswith(messages.SENT)
    assert len(native.recorded.receipts) == 1
    if root.name == "typed":
        native.typed("Oldingi versiyaga qayt")
    else:
        native.voice("Oldingi versiyaga qayt")
    assert native.statuses[-1].endswith(commands.RESTORED)
    assert native.window._bolam_restart
    state = json.loads((root / "active.json").read_bytes())
    assert state == {"current": state["current"], "previous": None, "trial": False}
    assert state["current"]["id"] == "baseline"
    print("REAL_HANDLER", root.name, "B -> baseline", state["current"]["sha256"])
