"""Build a new pet tone adapter from a reviewed mood module. No UI assets."""
from __future__ import annotations

import hashlib
import re
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
KNOWN = {
    "405b9cd1f5b40f3900181cf6c540637921aa313afec2c3cd4fc00f7831d60bc6",
    "ac59a3bb087f52be73807e9e15653571f9a13a849d64eb9436147ed35efbb0ec",
}


PET = {
    "9e197ea34c232746da7f9ffffb20926945366c4f249b0188fcdf888b6de3ea74": False,
    "8867f205d451a6c15b17ae774d1a53905b5c003b73d73f51fd49215718e6b440": True,
}


def adapt(source):
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 65536:
        raise ValueError("Expected a reviewed desktop pet.")
    raw = source.read_bytes()
    enhanced = PET.get(hashlib.sha256(raw).hexdigest())
    if enhanced is None:
        raise ValueError("Unexpected pet version. Original retained.")
    data = raw.decode("utf-8")

    def splice(start, end, replacement):
        nonlocal data
        left = data.index(start)
        data = data[:left] + replacement + data[data.index(end, left):]

    data = data.replace("class Adventure(Pet):", """from pet_consumer import Consumer, enqueue_test


class Adventure(Pet):
    def draw(self, window, context):
        result = super().draw(window, context)
        self.delivery.painted(self)
        return result
""")
    stop = "voice_request.stop" if enhanced else "gapiring_voice.stop"
    data = data.replace("        super().__init__(atlas,",
                        f"        self.delivery=Consumer(ROOT, enhanced={enhanced}, stop_dynamic={stop})\n"
                        "        super().__init__(atlas,")
    data = data.replace("        self.mode='adventure';", """        self.win.connect('destroy', lambda *_: self.delivery.voice.cancel.set())
        self.mode='adventure';""", 1)
    splice("        if self.bridge_enabled and now-", "        self.advance_behavior(now,dt)",
           "        self.delivery.tick(self,now)\n")
    if enhanced:
        splice("    def voice_test(self):", "    def begin_sleep(", "    def voice_test(self):enqueue_test(self)\n")
        splice("                if self.mood.mode!='roast':", "        elif moved:", "")
        splice("            try:voice_request.request('hello')", "        return True", "")
    else:
        splice("        phrase={'hello':", "    def toggle_gapiring", "")
        data = data.replace("if self.gapiring_enabled:gapiring_voice.request('hello')",
                            "if self.gapiring_enabled:enqueue_test(self)")
        data = data.replace("if not self.gapiring_enabled:gapiring_voice.stop()",
                            "if not self.gapiring_enabled:gapiring_voice.stop();self.delivery.voice.cancel.set()")
    data = data.replace("Dag‘al hazil faqat shu rejimda yoqildi.", "Injiq rejim yoqildi.")
    data = data.replace("Jahldor / dag‘al hazil (ixtiyoriy)", "Injiq hazil (ixtiyoriy)")
    data = data.replace("        add('Lug‘at faylini ochish',self.open_vocabulary)\n", "")
    data = data.replace("        self.bridge_enabled=not self.bridge_enabled",
                        """        self.bridge_enabled=not self.bridge_enabled
        if not self.bridge_enabled:self.delivery.voice.cancel.set()""")
    if ("event.json" in data or ".request(" in data or data.count("self.delivery=Consumer(") != 1
            or data.count("self.delivery.tick(") != 1 or data.count("enqueue_test(self)") != 1):
        raise ValueError("Unsupported bridge")
    compile(data, "pet.py", "exec")
    return data


def prepare(module, output):
    if module.is_symlink() or not module.is_file() or module.stat().st_size > 8192:
        raise ValueError("Expected the reviewed mood module.")
    pet = adapt(module.with_name("pet.py"))
    raw = module.read_bytes()
    if hashlib.sha256(raw).hexdigest() not in KNOWN:
        raise ValueError("Unreviewed pet version. Original retained.")
    text = re.sub(r"(?m)^STRONG=.*\n", "", raw.decode("utf-8"))
    # Preserve the original local motion table and all visual state names.
    # Existing gesture and idle code consumes the same Mood API.
    text = text[:text.index("class Mood:")] + '''from bolam_local import personality, prefs


class Mood:
    def __init__(self, root=None, rng=None):
        self.root = Path(root or os.environ.get("XDG_CONFIG_HOME", Path.home()/".config")) / "bolam"
        self.rng = rng or random

    @property
    def mode(self):
        return prefs.tone()

    @mode.setter
    def mode(self, value):
        # Both former joke menu options are limited to the reviewed lines.
        prefs.set_tone("grumpy" if value == "roast" else value)

    def prepare_vocabulary(self):
        raise OSError("Free-form phrases disabled for shared replies")

    def pick(self, kind, fallback):
        if kind == "return":
            return self.rng.choice(RETURN)
        if kind == "grumpy":
            return personality.line("kind", Path.home())[1] if prefs.playful() else self.rng.choice(SOFT)
        if kind in ("click", "hello") and prefs.playful():
            return personality.line("play" if kind == "click" else "greet", Path.home())[1]
        if kind in ("click", "hello", "idle") and self.rng.random() < .55:
            return self.rng.choice(AFFECTION)
        return self.rng.choice(fallback)


read_bridge = personality.read_event
'''
    compile(text, "mood.py", "exec")
    output.mkdir(mode=0o700, exist_ok=False)
    package = output / "bolam_local"
    package.mkdir()
    for name in ("__init__.py", "prefs.py", "personality.py", "delivery.py"):
        shutil.copyfile(SRC / "jarvis" / "bolam_local" / name, package / name)
    shutil.copyfile(SRC / "linux" / "pet_consumer.py", output / "pet_consumer.py")
    (output / "pet.py").write_text(pet, encoding="utf-8")
    (output / "mood.py").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
