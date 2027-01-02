"""Tiny owner-only files shared with the optional local pet. No API keys."""
from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path


def bridge(home=None, *, create=False):
    folder = (Path.home() if home is None else Path(home)) / ".bolam-bridge"
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise OSError("Unsafe local bridge")
    return folder


def read_json(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with open(fd, "rb") as handle:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or not 0 < info.st_size <= limit):
            raise ValueError("Unsafe data file")
        raw = handle.read(limit + 1)
        if len(raw) != info.st_size:
            raise ValueError("Unstable data file")
    return json.loads(raw.decode("utf-8-sig"))


def save(home, name, data):
    folder = bridge(home, create=True)
    with tempfile.NamedTemporaryFile(dir=folder, mode="w", encoding="utf-8", delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(data, out, ensure_ascii=False, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp, folder / name)
            parent = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        finally:
            tmp.unlink(missing_ok=True)


def tone(home=None):
    try:
        value = read_json(bridge(home) / "tone.json", 128)
        for name in ("playful", "grumpy"):
            if value == {"tone": name}:
                return name
    except (OSError, ValueError, RecursionError):
        pass
    return "friendly"


def playful(home=None):
    return tone(home) != "friendly"


def set_tone(mode, home=None):
    from . import delivery
    if mode not in ("friendly", "playful", "grumpy"):
        raise ValueError("Unknown pet mode")
    delivery.set_tone(home, mode)


def set_playful(enabled, home=None):
    set_tone("playful" if enabled is True else "friendly", home)


def direct(home=None):
    try:
        return read_json(bridge(home) / "direct.json", 128) == {"messages": "enabled"}
    except (OSError, ValueError, RecursionError):
        return False


def set_direct(enabled, home=None):
    save(home, "direct.json", {"messages": "enabled" if enabled is True else "disabled"})
