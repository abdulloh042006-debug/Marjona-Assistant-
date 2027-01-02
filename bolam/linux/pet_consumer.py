"""GTK bridge for the reviewed Bolam / local Marjona pet.

The user can explicitly request a cached f1 test. No audio for ordinary
bubbles, startup, gestures, a legacy plugin event or a received message.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import threading
import time
import wave
from pathlib import Path

from bolam_local import delivery, personality, prefs

CACHE_SHA = "59989d18a6f8d198ed94753bea48046bf6605b2ee414830ab3ceb9f4ec5e66f7"


def pcm(root, key):
    """Read the approved bytes once. Never send a mutable path to a player."""
    root = Path(root)
    manifest = root / "manifest.json"
    if (key not in ("hello", "cheer", "play", "grumpy", "focus", "return")
            or root.resolve(strict=True) != root or manifest.is_symlink()
            or not manifest.is_file() or manifest.stat().st_size > 2048):
        raise ValueError("Invalid f1 cache")
    index = manifest.read_bytes()
    if hashlib.sha256(index).hexdigest() != CACHE_SHA:
        raise ValueError("Unexpected f1 manifest")
    path = root / (key + ".wav")
    if path.is_symlink() or not path.is_file() or not 44 < path.stat().st_size <= 960100:
        raise ValueError("Invalid f1 file")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != json.loads(index)[key]:
        raise ValueError("Unexpected f1 file")
    with wave.open(io.BytesIO(data)) as f:
        if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getcomptype()) != (1, 2, 24000, "NONE"):
            raise ValueError("Unexpected f1 format")
        frames = f.readframes(f.getnframes())
        if not frames or len(frames) != 2 * f.getnframes():
            raise ValueError("Incomplete f1 file")
        return frames


def player():
    if Path("/usr/bin/paplay").is_file():
        return ["/usr/bin/paplay", "--raw", "--rate=24000", "--format=s16le", "--channels=1"]
    return ["/usr/bin/aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", "24000", "-c", "1"]


class Voice:
    def __init__(self, home, root):
        self.home, self.root = home, root
        self.worker = None
        self.last = float("-inf")
        self.cancel = threading.Event()

    def play(self, key):
        if (self.worker and self.worker.is_alive()) or time.monotonic() - self.last < 10:
            delivery.audio(self.home, key, "pending", "failed")
            return
        self.last = time.monotonic()
        self.cancel.clear()
        self.worker = threading.Thread(target=self._run, args=(key,), name="pet-f1-test", daemon=True)
        self.worker.start()

    def _run(self, key):
        proc, state, outcome = None, "pending", "failed"
        try:
            data = pcm(self.root, "hello")
            if self.cancel.is_set() or not delivery.audio(self.home, key, state, "playing"):
                return
            state = "playing"
            proc = subprocess.Popen(player(), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, shell=False)
            deadline = time.monotonic() + 22
            while time.monotonic() < deadline:
                if self.cancel.is_set() or not delivery.audio(self.home, key, state, state):
                    return
                try:
                    proc.communicate(data, timeout=.12)
                    if proc.returncode == 0 and not self.cancel.is_set():
                        outcome = "played"
                    return
                except subprocess.TimeoutExpired:
                    data = None  # continue the same player; never resend PCM
        except (OSError, ValueError, EOFError, wave.Error, subprocess.SubprocessError):
            pass
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.communicate()
            try:
                delivery.audio(self.home, key, state, outcome)
            except OSError:
                pass  # A missing receipt must never cause an automatic retry.


def enqueue_test(pet):
    if not pet.bridge_enabled:
        pet.say("Avval JARVIS ko‘prigini yoqing.")
        return
    try:
        personality.answer("voice", Path.home())
    except (OSError, ValueError):
        pet.say("Ovoz sinovini navbatga qo‘yib bo‘lmadi.")


class Consumer:
    def __init__(self, root, *, enhanced, stop_dynamic=None):
        self.home = Path.home()
        self.enhanced = enhanced
        self.voice = Voice(self.home, root / "voices")
        self.pending = None
        self.next_poll = 0
        self.stop_dynamic = stop_dynamic
        self.preference = self._stamp(self.home / ".bolam-bridge/tone.json")
        self.idle = None

    @staticmethod
    def _stamp(path):
        try:
            record = path.lstat()
            return record.st_ino, record.st_mtime_ns, record.st_size
        except OSError:
            return None

    def tick(self, pet, now):
        if now < self.next_poll:
            return
        self.next_poll = now + .5
        try:
            folder = prefs.bridge(self.home)
            stamp = self._stamp(folder / "tone.json")
            if stamp != self.preference:
                self.preference = stamp
                if self.stop_dynamic and prefs.tone(self.home) == "friendly":
                    self.stop_dynamic()
            if (not pet.bridge_enabled or pet.hidden or pet.phase == "hidden"
                    or not pet.screen.is_composited()):
                return
            # Avoid opening SQLite or taking a write lock on every idle tick.
            stamp = self._stamp(folder / delivery.FILE), self._stamp(folder / "event.json")
            if not any(stamp) or stamp == self.idle:
                return
            item = delivery.claim(self.home)
            self.idle = None if item else stamp
        except (OSError, ValueError):
            return
        if not item:
            return
        if self.enhanced and pet.phase in ("sleep", "doze"):
            pet.wake(now)
        phrase = item["text"].replace("Bolam", "Marjona") if self.enhanced else item["text"]
        self.pending = item, phrase
        self.next_poll = now + 1.5
        pet.say(phrase, 4)
        if self.enhanced and pet.phase == "ground" and not pet.drag:
            pet.act({"friendly": "wave", "playful": "proud", "grumpy": "annoyed"}[item["mood"]], 1.5)

    def painted(self, pet):
        if not self.pending:
            return
        item, phrase = self.pending
        self.pending = None
        if (not pet.bridge_enabled or pet.hidden or not pet.screen.is_composited()
                or pet.text != phrase or time.monotonic() >= pet.text_until):
            return
        try:
            if delivery.displayed(self.home, item):
                self.voice.play(item["id"])
        except OSError:
            pass
