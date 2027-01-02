"""Only locally initiated input can authorize a local command.

There is intentionally no tool registration, open text callback or provider
fallback. A model, plugin, browser selection or chat message has no route here.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from . import delivery, messages, personality


class Source(Enum):
    COMPOSER = auto()
    VERIFIED_OWNER_SPEECH = auto()
    DESKTOP_PUSH_TO_TALK = auto()
    LOCAL_SPEECH = auto()
    UNTRUSTED = auto()


@dataclass(frozen=True)
class Result:
    text: str
    restart: bool = False


BLOCKED = "Bu amal uchun bevosita foydalanuvchi buyrug‘i kerak."
FAILED = "Mahalliy amal bajarilmadi. Avvalgi sozlamalarni tekshiring."
RESTORED = "Oldingi barqaror versiya tekshirildi. JARVIS qayta ochiladi."
NO_BACKUP = "Mos zaxira yo‘q yoki tekshiruvdan o‘tmadi. Versiya almashtirilmadi."


def rollback():
    """Invoke only the separate, fixed recovery entry point for this release."""
    tree = Path(__file__).resolve().parents[1]
    release = tree.parent
    root = release.parent.parent
    if (tree.name != "source" or release.parent.name != "releases"
            or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", release.name)
            or os.getenv("BOLAM_BUILD_ID") != release.name):
        return False
    try:
        result = subprocess.run(
            [sys.executable, "-IB", str(root / "bolam_release.py"), "recover", "--from-id", release.name],
            cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=100, check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def parse(text):
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    command = messages.parse(text)
    if command is not None:
        return "message", command
    if not text.isprintable() or len(text) > 240:
        return None
    key = personality.normalized(text)
    if re.fullmatch(r"(?:(?:jarvis|marjona|bolam) )?(?:iltimos )?"
                    r"(?:oldingi|avvalgi) (?:barqaror )?versiyaga (?:qayt|qayting|ot|oting)", key):
        return "rollback", None
    if key in ("pet holati", "pet xabari holati", "pet ovozi holati"):
        return "receipt", key == "pet ovozi holati"
    name = personality.intent(text)
    return ("tone", name) if name else None


def pet_status(home, *, voice):
    records = delivery.receipts(home)
    if voice:
        records = [row for row in records if row["voice"] != "off"]
    if not records:
        return "Hozircha pet kvitansiyasi yo‘q."
    row = records[-1]
    bubble = {
        "queued": "Xabar navbatda.", "claimed": "Pet xabarni oldi. Chizish hali tasdiqlanmadi.",
        "displayed": "Pet xabarni chizdi.", "cancelled": "Xabar bekor qilindi.",
        "expired": "Xabar muddati tugadi.", "rejected": "Xabar rad etildi.",
    }
    playback = {
        "off": "Ovoz so‘ralmadi.", "pending": "Ovoz navbatda.", "playing": "Ijro boshlandi.",
        "played": "Pleyer f1 ijrosini muvaffaqiyatli yakunladi.",
        "cancelled": "Ovoz bekor qilindi.", "failed": "Ovoz ijrosi bajarilmadi.",
    }
    return bubble.get(row["state"], "Holat noma’lum.") + " " + playback.get(row["voice"], "Ovoz noma’lum.")


class Handler:
    def __init__(self, home=None, *, transport=None, restore=rollback):
        self.home = Path.home() if home is None else Path(home)
        self.transport = transport
        self.restore = restore

    def handle(self, action, source, *, request_id=None, permitted=lambda: True):
        kind, value = action
        if source not in (Source.COMPOSER, Source.VERIFIED_OWNER_SPEECH, Source.DESKTOP_PUSH_TO_TALK,
                          Source.LOCAL_SPEECH) or permitted() is not True:
            return Result(BLOCKED)
        if kind == "message":
            if source not in (Source.COMPOSER, Source.VERIFIED_OWNER_SPEECH):
                return Result(BLOCKED)
            if isinstance(value, messages.Message):
                return Result(messages.deliver(value, self.home, request_id or str(uuid.uuid4()),
                                               self.transport, permitted))
            return Result(value)
        if kind == "rollback":
            if source is Source.LOCAL_SPEECH:
                return Result(BLOCKED)
            changed = self.restore()
            return Result(RESTORED if changed else NO_BACKUP, restart=changed)
        if kind == "receipt":
            try:
                return Result(pet_status(self.home, voice=value))
            except OSError:
                return Result(FAILED)
        if kind == "tone":
            if value in ("playful", "grumpy", "normal", "voice") and source is Source.LOCAL_SPEECH:
                return Result(BLOCKED)
            try:
                return Result(personality.answer(value, self.home, request_id=request_id))
            except (OSError, ValueError):
                return Result(FAILED)
        return Result(BLOCKED)
