"""A lazy desktop-only Settings page. No conversation, sensor or provider hooks."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
    QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from gui.themes.tokens import C
from memory.config_manager import get_provider_selection, get_ui_language
from memory.translations import translate

from bolam_local import prefs
from . import catalog, local, lookup, policy, review, server


def tr(text, **values):
    return translate(text, get_ui_language(), **values)


def _label(message=""):
    widget = QLabel(message)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    return widget


def _button(text):
    button = QPushButton(tr(text))
    button.setAutoDefault(False)
    return button


def _output(name, height):
    box = QPlainTextEdit()
    box.setObjectName(name)
    box.setReadOnly(True)
    box.setFixedHeight(height)
    box.setStyleSheet(f"background:{C.PANEL2};color:{C.TEXT};border:1px solid {C.BORDER};"
                      "border-radius:6px;padding:5px;")
    return box


def _row(layout, *widgets):
    line = QHBoxLayout()
    for widget in widgets:
        line.addWidget(widget, int(isinstance(widget, QLineEdit)))
    layout.addLayout(line)


class ArchivePanel(QWidget):
    finished = pyqtSignal(object, object, object)

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.catalog = None
        self.job = None
        self.rows = []
        self.best = None
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.playful = QCheckBox(tr("Playful replies with the local pet"))
        self.direct = QCheckBox(tr("Direct messages via an approved connection"))
        _row(layout, self.playful, self.direct)
        self.playful.clicked.connect(lambda enabled: self._save(prefs.set_playful, enabled))
        self.direct.clicked.connect(lambda enabled: self._save(prefs.set_direct, enabled))

        self.folder = QLineEdit()
        self.folder.setObjectName("archive_root")
        self.folder.setPlaceholderText(tr("Local archive folder"))
        self.folder.setText(os.environ.get("JARVIS_AI_ARCHIVE_ROOT", ""))
        self.browse = _button("Browse")
        self.refresh = _button("Read catalog")
        _row(layout, self.folder, self.browse, self.refresh)
        self.status = _label()
        layout.addWidget(self.status)

        self.group = QComboBox()
        self.group.setObjectName("archive_group")
        for key, name in (
            ("cpu", "CPU models"), ("models", "All models"), ("remote", "Server candidates"),
            ("priority", "Priority skills"), ("design", "Design shortlist"), ("skills", "All skills"), ("code", "Source code"),
            ("datasets", "Datasets"),
        ):
            self.group.addItem(tr(name), key)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("Filter by name or category"))
        self.query.setMaxLength(100)
        _row(layout, self.group, self.query)
        self.items = QListWidget()
        self.items.setObjectName("archive_items")
        self.items.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        layout.addWidget(self.items)
        self.details = _output("archive_details", 87)
        layout.addWidget(self.details)
        self.prompt = QLineEdit()
        self.prompt.setObjectName("archive_prompt")
        self.prompt.setMaxLength(512)
        self.prompt.setClearButtonEnabled(True)
        self.query.setClearButtonEnabled(True)
        self.prompt.setPlaceholderText(tr("Type one short request"))
        self.action = _button("Run once on CPU")
        self.action.setObjectName("archive_action")
        _row(layout, self.prompt, self.action)
        self.result = _output("archive_result", 122)
        layout.addWidget(self.result)
        self.inspect = _button("Show top match in the catalog")
        self.inspect.clicked.connect(self._match)
        self.inspect.hide()
        layout.addWidget(self.inspect)
        layout.addWidget(_label(tr("Results stay here. Check model answers. Skills and source code never run.")))

        self.browse.clicked.connect(self._browse)
        self.folder.textChanged.connect(self._reset)
        self.refresh.clicked.connect(self._load)
        self.group.currentIndexChanged.connect(self._filter)
        self.query.textChanged.connect(self._filter)
        self.items.currentRowChanged.connect(self._describe)
        self.action.clicked.connect(self._act)
        self.finished.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._reset()

    def _sync_preferences(self):
        self.playful.setChecked(prefs.playful())
        self.direct.setChecked(prefs.direct())
        if self.owner._bolam_input.handler.transport is None:
            self.direct.setToolTip(tr("No message transport connected."))

    def showEvent(self, event):
        self._sync_preferences()
        super().showEvent(event)

    def _save(self, setter, enabled):
        if not self.owner._auth_lock_active and self.isVisible():
            try:
                setter(enabled)
                if setter is prefs.set_direct and enabled and self.owner._bolam_input.handler.transport is None:
                    self.result.setPlainText(tr("No message transport connected."))
            except OSError:
                self.result.setPlainText(tr("Could not save local preferences."))
        self._sync_preferences()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, tr("Local archive folder"), str(Path.home()))
        if path:
            self.folder.setText(path)

    def _reset(self):
        self.catalog = None
        self.status.setText(tr("Select a local folder, then read its catalog. No automatic downloads."))
        self._filter()

    def _load(self):
        if self.job is None and self.folder.text().strip():
            root = self.folder.text().strip()
            self._reset()
            self._start(lambda: catalog.load(root))

    def prefill(self, prompt):
        if self.job is not None:
            return
        self.group.setCurrentIndex(0)
        self.query.clear()
        self.result.clear()
        if len(prompt) > 512 or not prompt.isprintable():
            self.prompt.clear()
            self.status.setText(tr("Enter one line of text, up to 512 characters."))
            return
        self.prompt.setText(prompt)
        group, names = lookup.route(prompt)
        if names:
            self.group.setCurrentIndex(self.group.findData(group))
            self.query.setText(prompt)
            self.prompt.clear()
        self.inspect.hide()
        self.best = None
        (self.prompt if self.catalog else self.folder).setFocus()

    def _filter(self):
        current = self.group.currentData()
        self.rows = []
        if self.catalog:
            c = self.catalog
            if current == "code":
                rows = c.sources
            elif current in ("skills", "priority", "design"):
                rows = lookup.search(c, self.query.text(), current)
            elif current == "cpu":
                rows = [m for m in c.models if m.name in policy.CPU]
            elif current == "remote":
                rows = [m for m in c.models if server.eligible(m)]
            else:
                rows = [m for m in c.models if m.kind == current]
            key = self.query.text().strip().casefold()
            if current in ("skills", "priority", "design"):
                self.rows = rows
            elif current == "models" and lookup.route(key)[0] == "models":
                self.rows = lookup.search(c, key)
            else:
                self.rows = [r for r in rows if key in f"{r.name} {_category(r)}".casefold()]
        self.items.clear()
        self.items.addItems([
            f"{r.name}   ·   {_category(r)}" + ("" if r.present else "   ·   " + tr("Missing locally"))
            for r in self.rows
        ])
        self.items.setFixedHeight(max(42, min(116, len(self.rows) * 36 + 6)))
        self.items.setCurrentRow(0 if self.rows else -1)
        self._describe()

    def _current(self):
        index = self.items.currentRow()
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def _describe(self):
        row = self._current()
        self.details.clear()
        self.result.clear()
        self.inspect.hide()
        self.best = None
        self.prompt.setVisible(isinstance(row, catalog.Model) and row.kind == "models")
        self.action.setEnabled(False)
        self.action.setText(tr("Catalog only"))
        if not row:
            if self.catalog:
                self.details.setPlainText(tr("No matches. Try another name or category."))
            return
        if self.group.currentData() == "models" and lookup.route(self.query.text())[0] == "models":
            self.result.setPlainText(tr("Media stays in the catalog until you approve a suitable server."))
        label = tr("Present") if row.present else tr("Missing locally")
        action = None
        if isinstance(row, catalog.Model):
            detail = f"{label}  ·  {row.license}  ·  {tr('Snapshot')} {row.size / catalog.MIB:,.1f} MiB"
            if row.name in policy.CPU:
                try:
                    policy.check_shortlist(row, self.catalog)
                    pin, _, _ = policy.cpu_files(row)
                    if pin.role == "embeddings":
                        action = "Find skills on CPU"
                        detail += "\n" + tr("Rank priority skills by name and category.")
                    else:
                        action = "Answer on CPU"
                        detail += "\n" + tr("Short text only. The model may be wrong.")
                    detail += f"\n{tr('File')} {pin.graph_bytes / catalog.MIB:.1f} MiB"
                    detail += "  ·  " + tr("Available RAM required") + f" ≥ {pin.min_free_mib} MiB"
                except catalog.Blocked as exc:
                    detail += "\n" + str(exc)
            elif server.eligible(row):
                action = "Check server…"
                detail += "\n" + tr("Requires an approved, free server. No local execution.")
            else:
                detail += "\n" + tr("No reviewed runtime for this entry.")
            detail += "\n" + row.revision
        elif isinstance(row, catalog.Skill):
            detail = f"{label}  ·  {row.source}\n{row.member}\nSHA-256  {row.digest}\n{row.license_notice}"
            if review.can_preview(row):
                action = "Review text…"
        else:
            detail = f"{label}  ·  {row.revision}\n{row.path}\nSHA-256  {row.digest or '—'}"
            if row.present:
                action = "Verify SHA-256"
        self.details.setPlainText(detail)
        if action:
            self.action.setText(tr(action))
            self.action.setEnabled(self.job is None)

    def _match(self):
        if self.best and self.catalog and not self.job:
            digest, name = self.best["sha256"], self.best["skill"]
            self.group.setCurrentIndex(self.group.findData("priority"))
            self.query.setText(name)
            for i, row in enumerate(self.rows):
                if row.digest == digest:
                    self.items.setCurrentRow(i)
                    break

    def _confirm(self, text):
        box = QMessageBox(self)
        box.setWindowTitle(tr("AI Archive"))
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text)
        box.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        return box.exec() == QMessageBox.StandardButton.Ok

    def _act(self):
        if self.job or not self.isVisible() or self.owner._auth_lock_active:
            return
        row, cat, text = self._current(), self.catalog, self.prompt.text()
        if not row or not cat:
            return
        self.result.clear()
        try:
            if isinstance(row, catalog.Source):
                self._start(lambda: review.verify_source(cat, row, approved=True))
            elif isinstance(row, catalog.Skill):
                if self._confirm(tr("Display one verified MIT document as untrusted plain text?") + "\n" + row.name):
                    self._start(lambda: review.preview(cat, row, approved=True))
            elif row.name in policy.CPU:
                self._start(lambda: local.run(cat, row.name, text, approved=True))
            elif server.eligible(row):
                if get_provider_selection() != "online":
                    raise catalog.Blocked(tr("Server requests require Online mode."))
                request = server.prepare(row, text)
                message = tr("Send only this text once to the approved free server?") + "\n\n"
                message += f"{request.origin}\n{row.name} @ {row.revision}\n\n{request.prompt}"
                if self._confirm(message):
                    ticket = threading.Event()

                    def permitted():
                        if ticket.is_set() or get_provider_selection() != "online":
                            return False
                        catalog.check_current(cat)
                        return not ticket.is_set() and get_provider_selection() == "online"

                    self._start(lambda: server.send(row, request, approved=True, permitted=permitted), ticket)
        except catalog.Blocked as exc:
            self.result.setPlainText(tr(str(exc)))

    def _start(self, operation, ticket=None):
        if self.job or self.owner._auth_lock_active or not self.isVisible():
            return
        ticket = ticket or threading.Event()
        self.job = ticket
        self.setEnabled(False)
        self.inspect.hide()
        self.best = None
        self.result.setPlainText(tr("Working…"))

        selected = self.catalog

        def work():
            value, error = None, ""
            try:
                if selected is not None:
                    catalog.check_current(selected)
                if not ticket.is_set():
                    value = operation()
                    if selected is not None:
                        catalog.check_current(selected)
            except catalog.Blocked as exc:
                error = str(exc)
            except Exception:
                error = "Operation unavailable. No automatic retry."
            try:
                self.finished.emit(ticket, value, error)
            except RuntimeError:
                pass  # Application closed.

        threading.Thread(target=work, name="bolam-archive", daemon=True).start()

    def _done(self, ticket, value, error):
        if self.job is not ticket:
            return
        self.job = None
        self.setEnabled(True)
        self.result.clear()
        if ticket.is_set() or self.owner._auth_lock_active:
            return
        if error:
            if error == "Registry changed. Please refresh.":
                self._reset()
            self.result.setPlainText(tr(error))
        elif isinstance(value, catalog.Catalog):
            self.catalog = value
            counts = value.summary()
            self.status.setText("   ·   ".join(
                f"{counts[k]['present']}/{counts[k]['catalogued']} {tr(label)}"
                for k, label in (("models", "models"), ("datasets", "datasets"),
                                 ("skills", "skills"), ("priority", "priority"), ("code", "code"))
            ) + "  " + tr("present locally"))
            self._filter()
            self.result.setPlainText("\n".join(value.warnings))
        elif isinstance(value, dict):
            self.result.setPlainText(_format(value))
            if value.get("ranked"):
                self.best = value["ranked"][0]
                self.inspect.show()
        else:
            self.result.setPlainText(value)

    def clear_sensitive(self):
        if self.job:
            self.job.set()
        self.query.clear()
        self.prompt.clear()
        self.result.clear()
        self.inspect.hide()
        self.best = None

    def hideEvent(self, event):
        self.clear_sensitive()
        super().hideEvent(event)


def _category(row):
    return row.role.replace("_", " ") if isinstance(row, catalog.Model) else row.category


def _format(result):
    if "ranked" in result:
        body = "\n".join(f"{s['cosine']:.3f}   {s['skill']}" for s in result["ranked"])
    elif "job_id" in result:
        return tr("Server receipt") + "  " + result["job_id"]
    else:
        body = result["answer"]
        if result.get("truncated"):
            body += " …"
    if "device" in result:
        body += f"\nCPU  ·  {result['elapsed_ms']} ms  ·  {result['peak_rss_kib'] / 1024:.1f} MiB"
    return body
