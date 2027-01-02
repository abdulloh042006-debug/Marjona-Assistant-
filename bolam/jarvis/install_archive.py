"""Add the lazy archive page to a fresh, pinned Bolam JARVIS source tree."""
import json
import shutil
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
PACKAGE = (
    "__init__.py", "__main__.py", "catalog.py", "policy.py", "local.py", "worker.py",
    "numpy_models.py", "review.py", "server.py", "panel.py", "lookup.py",
)


def replace(text, before, after):
    if text.count(before) != 1:
        raise SystemExit(f"Expected one JARVIS source anchor: {before!r}")
    return text.replace(before, after, 1)


def registry(text):
    text = replace(text, '    SettingsCategory(\n        "plugins",', '''    SettingsCategory(
        "ai_archive",
        "AI Archive",
        "Choose a model for one request. Voice and camera permissions stay unchanged.",
    ),
    SettingsCategory(
        "plugins",''')
    return replace(text, "ENTRIES = (\n", '''ENTRIES = (
    SettingEntry(
        "archive_root",
        "ai_archive",
        "Local archive folder",
        "Browse models, source code and skills.",
        ("arxiv", "archive", "model", "skills", "katalog", "offline", "архив"),
        "ai_archive",
    ),
''')


def window(text):
    text = replace(text, '                    "plugins": self._build_plugins_settings_page,',
                   '''                    "ai_archive": self._build_archive_page,
                    "plugins": self._build_plugins_settings_page,''')
    text = replace(text, "    def _build_plugins_settings_page(self):", '''    def _build_archive_page(self):
        from ai_archive.panel import ArchivePanel

        self._archive_panel = ArchivePanel(self)
        return self._archive_panel

    def _archive_command(self, text):
        # Handle typed commands before attachments, chat history, active goals
        # and normal text dispatch. This never runs a model or tool.
        parts = text.strip().split(maxsplit=1)
        if not parts or parts[0].casefold() not in ("/archive", "/arxiv"):
            return False
        if self._auth_lock_active:
            return True
        self._open_settings_center()
        self._settings_center.show_category("ai_archive")
        self._archive_panel.prefill(parts[1] if len(parts) == 2 else "")
        return True

    def _build_plugins_settings_page(self):''')
    text = replace(text, "    def _send(self):\n        if self._pending_chat_image is not None:",
                   '''    def _send(self):
        if self._input.text().lstrip().startswith("/") and self._archive_command(self._input.text()):
            self._input.clear()
            return
        if self._pending_chat_image is not None:''')
    text = replace(text, '        display_text = txt.replace("[[JARVIS_PLAN_MODE]]", "").strip()',
                   '''        if txt.startswith("/") and self._archive_command(txt):
            return
        display_text = txt.replace("[[JARVIS_PLAN_MODE]]", "").strip()''')
    return replace(text, "        self._auth_lock_active = True\n        if callable(self.on_auth_lock):",
                   '''        self._auth_lock_active = True
        archive = getattr(self, "_archive_panel", None)
        if archive is not None:
            archive.clear_sensitive()
        if callable(self.on_auth_lock):''')


def install(root):
    target = root / "ai_archive"
    if target.exists():
        raise SystemExit("Existing archive integration retained. Use a clean JARVIS copy.")
    planned = {}
    for name, transform in (("gui/settings/registry.py", registry), ("gui/app/main_window.py", window)):
        path = root / name
        updated = transform(path.read_text(encoding="utf-8"))
        compile(updated, str(path), "exec")
        planned[path] = updated
    translations = json.loads((SOURCE / "archive_strings.json").read_text(encoding="utf-8"))
    for language in ("en", "uz", "ru"):
        path = root / "locales/ui" / (language + ".json")
        payload = json.loads(path.read_text(encoding="utf-8"))
        for key, pair in translations.items():
            value = key if language == "en" else pair[0 if language == "uz" else 1]
            payload["translations"].setdefault(key, value)
        planned[path] = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    for name in PACKAGE:
        file = SOURCE / "ai_archive" / name
        compile(file.read_bytes(), str(file), "exec")
    target.mkdir()
    for name in PACKAGE:
        shutil.copyfile(SOURCE / "ai_archive" / name, target / name)
    for path, text in planned.items():
        path.write_text(text, encoding="utf-8")
    print("AI_ARCHIVE_INSTALLED", root)


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve())
