"""Patch only known input points in a clean, pinned Linux source installation."""
import shutil
import sys
from pathlib import Path

from install_archive import replace

ROOT = Path(__file__).resolve().parent
PACKAGE = ("__init__.py", "commands.py", "desktop.py", "messages.py", "personality.py", "prefs.py", "delivery.py", "health.py")


def window(text):
    text = replace(text, "        self._auth_lock_active = False\n        self.on_auth_lock",
                   '''        self._auth_lock_active = False
        from bolam_local.desktop import LocalInput
        self._bolam_input = LocalInput(self)
        self.on_auth_lock''')
    text = replace(text, "        self._auth_lock_active = True\n        archive =",
                   "        self._auth_lock_active = True\n        self._bolam_input.revoke()\n        archive =")
    text = replace(text, "        self._input.clear()\n        self._dispatch_text(self._with_composer_context(txt))",
                   '''        self._input.clear()
        if self._bolam_input.typed(txt):
            return
        self._dispatch_text(self._with_composer_context(txt))''')
    # The generic dispatch path also accepts web, screen and clipboard content.
    # It must never promote text into a direct user action.
    return replace(text, '        display_text = txt.replace("[[JARVIS_PLAN_MODE]]", "").strip()',
                   '''        from bolam_local.commands import parse
        local_action = parse(txt)
        if local_action and local_action[0] in ("message", "rollback"):
            return
        display_text = txt.replace("[[JARVIS_PLAN_MODE]]", "").strip()''')


def cli(text):
    return replace(text, '        print(f"JARVIS smoke test passed', '''        from os import getenv
        if getenv("BOLAM_SANDBOX") == "1":
            from bolam_local.health import check
            check()
        print(f"JARVIS smoke test passed''')


def main(text):
    text = replace(text, "        self._ptt_held = held\n        if held:", '''        if held:
            self._bolam_ptt = None
        elif (self._ptt_enabled and self._ptt_held and not self.ui.auth_locked
              and not self._is_speaking and not self._tail_active() and not self._phone_active):
            import uuid
            self._bolam_ptt = (time.monotonic(), str(uuid.uuid4()))
        self._ptt_held = held
        if held:''')
    text = replace(text, "    def _on_text_command(self, text: str, chat_id: str | None = None):",
                   '''    def _bolam_speech(self, text, *, local=True):
        from bolam_local.desktop import speech
        return speech(self, text, local=local)

    def _on_text_command(self, text: str, chat_id: str | None = None):''')
    text = replace(text, '        # Before the first connection the message waits in the queue below.',
                   '''        from bolam_local.commands import parse
        local_action = parse(text)
        if local_action and local_action[0] in ("message", "rollback"):
            return
        # Before the first connection the message waits in the queue below.''')
    text = replace(text, '        if self._live.pipeline is not None:\n            tasks.create_task(\n                jobs.once("Voice preparation",',
                   '''        if self._live.pipeline is not None:
            self._live.pipeline.bolam_speech = self._bolam_speech
            tasks.create_task(
                jobs.once("Voice preparation",''')
    text = replace(text, '                                full_in = " ".join(in_buf).strip()\n                                if full_in:',
                   '''                                full_in = " ".join(in_buf).strip()
                                if (full_in and self._live.pipeline is None
                                        and self._bolam_speech(full_in, local=False)):
                                    full_in = ""
                                    out_buf = []
                                if full_in:''')
    return replace(text, "        ui.root.mainloop()\n    finally:", '''        ui.root.mainloop()
        if getattr(ui._win, "_bolam_restart", False):
            raise SystemExit(74)
    finally:''')


def pipeline(text):
    return replace(text, '''        if text:
            # THIS is what the user said,''', '''        if text:
            local_input = getattr(self, "bolam_speech", None)
            if local_input is not None and local_input(text):
                return ""
            # THIS is what the user said,''')


def install(root):
    folder = root / "bolam_local"
    planned = {}
    for name, transform in (("main.py", main), ("cli/app.py", cli),
                            ("gui/app/main_window.py", window),
                            ("providers/engine_pipeline.py", pipeline)):
        path = root / name
        updated = transform(path.read_text(encoding="utf-8"))
        compile(updated, str(path), "exec")
        planned[path] = updated
    folder.mkdir()
    for name in PACKAGE:
        source = ROOT / "bolam_local" / name
        compile(source.read_bytes(), str(source), "exec")
        shutil.copyfile(source, folder / name)
    for path, data in planned.items():
        path.write_text(data, encoding="utf-8")
    print("BOLAM_LOCAL_INSTALLED", root)


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve())
