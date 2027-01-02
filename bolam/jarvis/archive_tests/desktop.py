"""Run inside a disposable prepared JARVIS tree as tests/test_ai_archive.py.

The upstream pytest configuration creates a separate profile and denies public
DNS. Regular tests use no archive. The named opt-in test uses public QA prompts
and the local catalog only. See ARCHIVE.md for the exact invocation.
"""
import os
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.qt_app import qt_app


def forbidden(*args, **kwargs):
    pytest.fail("Unexpected sensor, cloud or conversation request")


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    app = qt_app()
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from gui.app import main_window
    from memory import config_manager as config
    from actions.vision_local import consent
    from ai_archive import panel, server

    # Exercise real Settings, the main composer, and the existing signal wiring.
    # Never construct the Gemini runner, a webcam, microphone, tray or onboarding.
    monkeypatch.setattr(main_window, "HAVE_VIDEO", False)
    monkeypatch.setattr(main_window, "_read_full_config", lambda: {"ui_language": "uz"})
    monkeypatch.setattr(config, "get_ui_language", lambda: "uz")
    monkeypatch.setattr(panel, "get_ui_language", lambda: "uz")
    window_type = main_window.MainWindow
    monkeypatch.setattr(window_type, "_check_config", lambda self: True)
    monkeypatch.setattr(window_type, "_init_system_tray", lambda self: None)
    monkeypatch.setattr(window_type, "_show_initial_language_picker", lambda self: None)
    monkeypatch.setattr(window_type, "_warm_wake_state", lambda self: None)
    monkeypatch.setattr(window_type, "_update_metrics", lambda self: None)
    monkeypatch.setattr(window_type, "_check_autostart", lambda self: False)
    monkeypatch.setattr(window_type, "_show_setup", forbidden)
    monkeypatch.setattr("core.cameras.open_index", forbidden)
    monkeypatch.setattr("plugins._screen_eyes.capture", forbidden)
    monkeypatch.setattr("core.audio_devices.list_devices", forbidden)
    monkeypatch.setattr(server.http.client, "HTTPSConnection", forbidden)
    monkeypatch.setattr(consent, "consent_path", lambda: tmp_path / "test-grant.json")
    monkeypatch.delenv("JARVIS_AI_ARCHIVE_ROOT", raising=False)
    config.save_voice("Aoede")
    assert consent.set_consent({"camera", "screen"}) == {"camera", "screen"}
    previous_grant = consent.consent_path().read_bytes()
    window = window_type("")
    window.on_text_command = Mock()
    window.show()
    app.processEvents()

    def click(widget):
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
        app.processEvents()

    click(window._drawer_btn)
    center = window._settings_center
    assert center.isVisible() and "ai_archive" not in center._built_categories
    category = center._category_rows["ai_archive"]
    assert category.text() == "AI arxivi"
    nav = center.navigation
    nav.scrollToItem(category)
    QTest.mouseClick(nav.viewport(), Qt.MouseButton.LeftButton, pos=nav.visualItemRect(category).center())
    app.processEvents()
    page = window._archive_panel
    assert page.isVisible() and page.catalog is None and page.job is None

    def wait():
        deadline = time.monotonic() + 35
        while page.job is not None and time.monotonic() < deadline:
            QTest.qWait(20)
        assert page.job is None and page.isEnabled()

    try:
        yield SimpleNamespace(page=page, window=window, app=app, click=click, wait=wait, center=center)
    finally:
        assert config.get_voice() == "Aoede"
        assert consent.consent_path().read_bytes() == previous_grant
        assert window._cam_thread is None
        window.on_text_command.assert_not_called()
        center.close()
        window.close()
        app.processEvents()


def test_composer_and_archive_are_isolated(desktop, monkeypatch):
    from ai_archive import catalog, policy, local

    d, page = desktop, desktop.page
    d.window._active_chat_goal = "PRIVATE GOAL"
    d.window._chat_plan_mode = True
    d.window._pending_chat_image = b"NOT IMAGE INPUT"
    d.window._input.setText("/arxiv Synthetic request")
    d.click(d.window._chat_send_btn)
    assert page.prompt.text() == "Synthetic request" and page.job is None
    assert d.window._pending_chat_image == b"NOT IMAGE INPUT"
    assert not d.window._input.text()
    d.window._dispatch_text("/archive Mini orb request")
    assert page.prompt.text() == "Mini orb request"
    d.window._auth_lock_active = True
    d.window._dispatch_text("/archive Locked request")
    assert page.prompt.text() == "Mini orb request"
    d.window._auth_lock_active = False
    pin = policy.CPU[policy.MINI]
    prefix = "models/" + policy.MINI.replace("/", "--") + "/" + pin.revision + "/"
    row = catalog.Model(policy.MINI, "models", pin.role, pin.revision, pin.license,
                        "candidate_cpu", (prefix + pin.graph, prefix + "tokenizer.json"), 20, True)
    skill = catalog.Skill("sample", "review", "unused", "unused", "a"*64, "", True, True)
    data = catalog.Catalog(None, "fixture", (row,), (skill,), (), ())
    loader = Mock(return_value=data)
    execute = Mock(return_value={"answer": "<img src='file:///fake'>plain only"})
    monkeypatch.setattr(catalog, "load", loader)
    monkeypatch.setattr(local, "run", execute)
    page.folder.setText("/synthetic")
    loader.assert_not_called()
    d.click(page.refresh)
    d.wait()
    assert page.action.isEnabled()
    execute.assert_not_called()
    d.click(page.action)
    d.wait()
    execute.assert_called_once_with(data, policy.MINI, "Mini orb request", approved=True)
    assert page.result.toPlainText() == "<img src='file:///fake'>plain only"
    page.folder.setText("/other")
    assert not page.action.isEnabled() and page.catalog is None
    d.center.show_category("general")
    assert not page.result.toPlainText() and not page.prompt.text()


def test_refresh_required_before_stale_action(desktop, monkeypatch):
    from ai_archive import catalog, review
    d, page = desktop, desktop.page
    row = catalog.Source("test/source", "tools", "b"*40, "test.tar.gz", "a"*64, True)
    page.catalog = catalog.Catalog(None, "previous", (), (), (row,), ())
    page.group.setCurrentIndex(page.group.findData("code"))
    monkeypatch.setattr(catalog, "load", lambda _: catalog.Catalog(None, "new", (), (), (row,), ()))
    verify = Mock()
    monkeypatch.setattr(review, "verify_source", verify)
    d.click(page.action)
    d.wait()
    verify.assert_not_called()
    assert page.catalog is None and not page.action.isEnabled() and page.result.toPlainText()


def test_bad_catalog_cannot_break_existing_settings(desktop):
    d, page = desktop, desktop.page
    page.folder.setText("/no/such/bolam/archive")
    d.click(page.refresh)
    d.wait()
    assert page.result.toPlainText() and not page.action.isEnabled()
    assert d.center.show_category("general")
    assert d.center.show_category("ai_archive") and page.isVisible()


def test_ordinary_chat_keeps_its_context(desktop, monkeypatch):
    d = desktop
    normal = Mock()
    monkeypatch.setattr(d.window, "_dispatch_text", normal)
    d.window._chat_plan_mode = True
    d.window._active_chat_goal = "existing QA goal"
    d.window._input.setText("ordinary message")
    d.click(d.window._chat_send_btn)
    normal.assert_called_once()
    sent = normal.call_args.args[0]
    assert "existing QA goal" in sent and "ordinary message" in sent
    assert "[[JARVIS_PLAN_MODE]]" in sent


def test_server_needs_online_mode_and_native_approval(desktop, monkeypatch):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from ai_archive import catalog, panel, server

    page, d = desktop.page, desktop
    name = "Qwen/Qwen3-0.6B"
    role, revision = server.SERVER_MODELS[name]
    model = catalog.Model(name, "models", role, revision, "apache-2.0",
                          "candidate_cpu", (), 0, False)
    page.catalog = catalog.Catalog(None, "fixture", (model,), (), (), ())
    monkeypatch.setattr(catalog, "load", lambda _: page.catalog)
    page.group.setCurrentIndex(page.group.findData("remote"))
    page.prompt.setText("Only this synthetic prompt")
    monkeypatch.setenv("JARVIS_AI_SERVER_ORIGIN", "https://private.test")
    monkeypatch.setenv("JARVIS_AI_SERVER_REVIEWED_ORIGIN", "https://private.test")
    monkeypatch.setenv("JARVIS_AI_SERVER_MODEL", name + "@" + revision)
    monkeypatch.setenv("JARVIS_AI_SERVER_BUDGET", "0")
    send = Mock(return_value={"answer": "fixture"})
    monkeypatch.setattr(server, "send", send)
    for mode in ("offline", "auto"):
        monkeypatch.setattr(panel, "get_provider_selection", lambda: mode)
        d.click(page.action)
        assert page.job is None and page.result.toPlainText()
        send.assert_not_called()
    monkeypatch.setattr(panel, "get_provider_selection", lambda: "online")
    seen = []

    def answer(button):
        box = QApplication.activeModalWidget()
        if isinstance(box, QMessageBox):
            seen.append((box.text(), box.defaultButton() == box.button(QMessageBox.StandardButton.Cancel)))
            box.button(button).click()

    QTimer.singleShot(30, lambda: answer(QMessageBox.StandardButton.Cancel))
    d.click(page.action)
    assert seen[0][1] and "https://private.test" in seen[0][0]
    assert page.prompt.text() in seen[0][0] and revision in seen[0][0]
    send.assert_not_called()
    QTimer.singleShot(30, lambda: answer(QMessageBox.StandardButton.Ok))
    d.click(page.action)
    d.wait()
    send.assert_called_once()
    assert page.result.toPlainText() == "fixture"
    assert send.call_args.kwargs["approved"] is True


def test_hiding_page_discards_late_answers(desktop):
    import threading
    d, page = desktop, desktop.page
    release = threading.Event()
    page.prompt.setText("Clear when hidden")
    page._start(lambda: release.wait(2) and {"answer": "discarded"})
    d.center.show_category("general")
    release.set()
    d.wait()
    d.center.show_category("ai_archive")
    assert not page.result.toPlainText() and not page.prompt.text()


@pytest.mark.skipif(not os.environ.get("BOLAM_TEST_ARCHIVE"), reason="requires opt-in local archive")
def test_real_archive_through_settings(desktop, monkeypatch):
    from ai_archive import policy, review
    d, page = desktop, desktop.page
    page.folder.setText(os.environ["BOLAM_TEST_ARCHIVE"])
    d.click(page.refresh)
    d.wait()
    assert page.catalog, page.result.toPlainText()
    assert not page.catalog.warnings
    print("Archive read", page.catalog.summary())
    assert page.group.currentData() == "cpu"
    assert page.items.count() == 3
    page.query.setText("MiniLM")
    assert page.items.count() == 1 and page._current().name == policy.MINI
    assert not page.result.toPlainText()
    page.prompt.setText("I want to review code and investigate a test failure.")
    print("CPU guard", policy.available_mib(), policy.cgroup_mib())
    d.click(page.action)
    d.wait()
    result = page.result.toPlainText()
    print("Native CPU result", result)
    assert "CPU" in result and "code-review" in result
    if os.environ.get("BOLAM_TEST_SCREENSHOT"):
        # Offscreen, test-owned Settings widget only. Hide the path.
        page.folder.setEchoMode(page.folder.EchoMode.NoEcho)
        page.prompt.setCursorPosition(0)
        d.center.resize(998, 805)
        d.app.processEvents()
        assert d.center.grab().save(os.environ["BOLAM_TEST_SCREENSHOT"])
    chosen = page.best["sha256"]
    d.click(page.inspect)
    assert page.group.currentData() == "priority"
    assert page._current().digest == chosen
    assert page.job is None and not page.action.isEnabled()
    page.query.clear()
    assert page.items.count() == 58
    page.query.setText(review.NAME)
    assert page.items.count() == 1 and page.action.isEnabled()
    decline = Mock(return_value=False)
    monkeypatch.setattr(page, "_confirm", decline)
    d.click(page.action)
    decline.assert_called_once()
    assert not page.result.toPlainText() and not page.job
    monkeypatch.setattr(page, "_confirm", lambda _: True)
    d.click(page.action)
    d.wait()
    assert "MIT License" in page.result.toPlainText()
    page.query.clear()
    page.group.setCurrentIndex(page.group.findData("code"))
    page.query.setText("nanoGPT")
    assert page.items.count() == 1 and page.action.isEnabled()
    d.click(page.action)
    d.wait()
    assert page.result.toPlainText() == page._current().digest
    page.query.clear()
    page.group.setCurrentIndex(page.group.findData("models"))
    page.query.setText("animatediff")
    assert not page.action.isEnabled()
    page.query.setText("CogVideo")
    assert page.action.isEnabled()
    page.prompt.setText("Synthetic test")
    d.click(page.action)
    assert page.job is None and page.result.toPlainText()
    print("Verified one inert review, code checksum and media refusal")
    for query, match in (("kodni ko‘rib chiq", "code-review"), ("kodni ko'rib chiq", "code-review"),
                         ("TEST YOZ", "test-driven-development"), ("xatoni topish", "systematic-debugging"),
                         ("web dizayn", "frontend-design"), ("mobil ilova", "expo-ui"),
                         ("3d dizayn", "threejs-data-visualization")):
        d.window._input.setText("/arxiv " + query)
        d.click(d.window._chat_send_btn)
        assert page._current().name == match and not page.job and not page.action.isEnabled(), query
    page.query.clear()
    assert page.items.count() == 5
    page.query.setText("arxivda yo‘q")
    assert page.items.count() == 0 and page.details.toPlainText() and not page.action.isEnabled()
    page.prefill("Videoni yarat")
    assert page.rows and all(r.role == "video_generation" for r in page.rows)
    assert not page.prompt.text() and not page.job and page.result.toPlainText()
    print("Uzbek search, five design entries, no-result and media deferral passed")
