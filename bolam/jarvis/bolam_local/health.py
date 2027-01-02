"""Offline readiness in a disposable launcher namespace only."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace


def check():
    from core.runtime_paths import PATHS
    if (os.getenv("BOLAM_SANDBOX") != "1" or PATHS.user_data_root != Path("/tmp/home/profile")
            or Path.home() != Path("/tmp/home") or Path.cwd() != Path("/app")
            or PATHS.mode != "source" or os.getenv("QT_QPA_PLATFORM") != "offscreen"):
        raise SystemExit("Health checks require the disposable source launcher.")
    from PyQt6.QtWidgets import QApplication
    from memory import config_manager as config
    from actions.vision_local import consent
    from ai_archive import catalog, lookup, panel, policy
    from gui.app.main_window import MainWindow
    from .commands import Handler, parse

    # Exercise persistence, including an existing one-shot grant, only in the
    # empty sandbox profile. An update never reads or migrates the live profile.
    if consent.read():
        raise SystemExit("Unexpected standing consent.")
    config.save_voice("Aoede")
    config.save_computer_control("ask")
    config.save_provider_selection("offline")
    consent.set_consent({"camera"})
    before = consent.consent_path().read_bytes()
    app = QApplication.instance() or QApplication([])
    helper = Handler()
    owner = SimpleNamespace(_auth_lock_active=False, _bolam_input=SimpleNamespace(handler=helper))
    page = panel.ArchivePanel(owner)
    page.catalog = catalog.load("/archive")
    page._filter()
    app.processEvents()
    data = page.catalog
    catalog.check_current(data)
    ok = (
        not data.warnings and page.items.count() == len(policy.CPU) == 3
        and page.job is None and not page.prompt.text() and callable(MainWindow._send)
        and parse("Salom, bugun kayfiyatingiz qanday?") == ("tone", "mood")
        and lookup.route("kodni tekshir") == ("priority", ("code-review", "requesting-code-review"))
        and helper.transport is None and config.get_voice() == "Aoede"
        and config.get_computer_control()["choice"] == "ask"
        and config.get_provider_selection() == "offline"
        and consent.read() == {"camera"} and consent.consent_path().read_bytes() == before
    )
    if not ok:
        raise SystemExit("Local readiness failed.")
    page.close()
    print("BOLAM_READY " + json.dumps({
        "build": os.environ["BOLAM_BUILD_ID"], "sha256": os.environ["BOLAM_BUILD_SHA"],
        "registry": data.snapshot, "voice": config.get_voice(), "mode": "offline",
        "camera": "fixture grant preserved", "mic": "not opened", "ui": "offscreen",
    }), flush=True)
