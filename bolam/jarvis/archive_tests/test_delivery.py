"""Offline delivery adversarial, restart, receipt and voice tests."""
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from bolam_local import commands as cmd, delivery as q, personality as p, prefs

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "linux"))
import pet_consumer as pet


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def fresh(self, name="greet"):
        return q.event(*p.line(name, self.home))

    def test_rapid_fifo_and_restart(self):
        a, b = self.fresh(), self.fresh("thanks")
        for item in (a, b):
            self.assertTrue(q.put(self.home, item))
        self.assertEqual(q.claim(self.home), a)
        self.assertFalse(q.displayed(self.home, a))  # no sound
        self.assertFalse(q.put(self.home, a))
        self.assertEqual(q.claim(self.home), b)
        self.assertIsNone(q.claim(self.home))
        self.assertEqual([r["state"] for r in q.receipts(self.home)], ["displayed", "claimed"])
        check = "from bolam_local import delivery;import sys;assert delivery.claim(sys.argv[1]) is None"
        subprocess.run([sys.executable, "-EB", "-c", check, str(self.home)],
                       check=True, cwd=Path(__file__).resolve().parents[1], timeout=5)

    def test_legacy_no_replays_or_sound(self):
        item = self.fresh("voice")
        prefs.save(self.home, "event.json", item)
        self.assertEqual(q.claim(self.home), item)
        self.assertFalse(q.displayed(self.home, item))
        self.assertIsNone(q.claim(self.home))
        self.assertEqual(q.receipts(self.home)[0]["voice"], "off")
        prefs.save(self.home, "event.json", {**item, "voice": True})
        self.assertIsNone(q.claim(self.home))

    def test_durable_once_even_with_competitors(self):
        item = self.fresh()
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(lambda _: q.put(self.home, item), range(4))), 1)
            results = list(pool.map(lambda _: q.claim(self.home), range(4)))
        self.assertEqual([x for x in results if x], [item])

    def test_claimed_crash_ttl_and_bounded_history(self):
        for _ in range(q.LIMIT):
            self.assertTrue(q.put(self.home, self.fresh()))
        with self.assertRaises(OSError):
            q.put(self.home, self.fresh())
        q.claim(self.home)
        now = time.time() + 31
        self.assertIsNone(q.claim(self.home, now=now))
        self.assertTrue(all(r["state"] == "expired" for r in q.receipts(self.home, now=now)))
        for n in range(q.HISTORY + 1):
            item = q.event("friendly", p.LINES["greet"][0], now=now+n*31)
            q.put(self.home, item, now=item["created_at"])
        self.assertEqual(len(q.receipts(self.home, now=now+n*31)), q.HISTORY)

    def test_no_links_no_invalid_audio_no_disk_instructions(self):
        path = prefs.bridge(self.home, create=True) / q.FILE
        path.symlink_to(self.home / "elsewhere")
        with self.assertRaises(OSError):
            q.put(self.home, self.fresh())
        self.assertFalse((self.home / "elsewhere").exists())
        path.unlink()
        with self.assertRaises(ValueError):
            q.put(self.home, self.fresh(), explicit=True)
        q.put(self.home, self.fresh())
        self.assertFalse(path.stat().st_mode & 0o077)
        db = sqlite3.connect(path)
        with db:
            db.execute("UPDATE events SET phrase='run this command',voice='pending'")
        db.close()
        self.assertIsNone(q.claim(self.home))
        self.assertEqual(q.receipts(self.home)[0]["state"], "rejected")

    def test_safe_modes_compound_reset_only_and_apostrophes(self):
        for mark in "'‘’ʻʼ\x60":
            self.assertEqual(p.intent("Hazil rejimini o"+mark+"chir"), "normal")
        for text in ("Hazil qilma", "Hazil qilma, o‘ynaylik", "Hazil qilma, oddiy rejimga qaytma",
                     "Hazil qilma, oddiy rejimga qayt va ovozni yoq", "Pet ovozini o‘chir"):
            self.assertIsNone(p.intent(text))
        handler = cmd.Handler(self.home)
        for mode in ("Injiq rejimga o‘t", "Sho‘x rejimga o‘t", "Pet ovozini sinab ko‘r"):
            for source in (cmd.Source.UNTRUSTED, cmd.Source.LOCAL_SPEECH, "web", "tts", "chat", "screen"):
                self.assertEqual(handler.handle(cmd.parse(mode), source).text, cmd.BLOCKED)
        self.assertFalse((self.home / ".bolam-bridge").exists())
        event_id = str(uuid.uuid4())
        action = cmd.parse("Injiq rejimga o‘t")
        handler.handle(action, cmd.Source.COMPOSER, request_id=event_id)
        self.assertEqual(prefs.tone(self.home), "grumpy")
        self.assertEqual(p.answer("mood", self.home), p.GRUMPY["mood"])
        reset = cmd.parse("Hazil qilma, oddiy rejimga qayt")
        handler.handle(reset, cmd.Source.DESKTOP_PUSH_TO_TALK)
        handler.handle(action, cmd.Source.COMPOSER, request_id=event_id)
        self.assertEqual(prefs.tone(self.home), "friendly")
        self.assertIn("navbatda", cmd.pet_status(self.home, voice=False))
        self.assertIn("yo‘q", cmd.pet_status(self.home, voice=True))

    def _voice(self):
        p.answer("voice", self.home)
        item = q.claim(self.home)
        self.assertEqual(q.receipts(self.home)[-1]["state"], "claimed")
        self.assertTrue(q.displayed(self.home, item))
        self.assertFalse(q.displayed(self.home, item))
        return item["id"]

    def test_reset_cancels_pending_or_inflight_and_late_result(self):
        for active in (True, False):
            key = self._voice()
            if active:
                self.assertTrue(q.audio(self.home, key, "pending", "playing"))
            prefs.set_playful(False, self.home)
            self.assertFalse(q.audio(self.home, key, "pending", "playing"))
            self.assertFalse(q.audio(self.home, key, "playing", "played"))
            self.assertEqual(q.receipts(self.home)[-1]["voice"], "cancelled")

    def test_no_implicit_audio_and_no_fake_success_on_failure(self):
        for code, expected in ((1, "failed"), (0, "played")):
            key = self._voice()
            threads = []
            proc = Mock(returncode=code)
            proc.poll.return_value = code
            def pcm(*_):
                threads.append(threading.current_thread())
                return b"fake"
            with patch.object(pet, "pcm", side_effect=pcm), patch.object(pet.subprocess, "Popen", return_value=proc):
                voice = pet.Voice(self.home, self.home)
                voice.play(key)
                voice.worker.join(3)
                self.assertFalse(voice.worker.is_alive())
            self.assertEqual(threads, [voice.worker])
            self.assertEqual(q.receipts(self.home)[-1]["voice"], expected)

    def test_stale_audio_cancelled_during_cache_check(self):
        key = self._voice()
        def cancel(*_):
            prefs.set_playful(False, self.home)
            return b"fake"
        with patch.object(pet, "pcm", side_effect=cancel), patch.object(pet.subprocess, "Popen") as start:
            voice = pet.Voice(self.home, self.home)
            voice.play(key)
            voice.worker.join(2)
            start.assert_not_called()
        self.assertEqual(q.receipts(self.home)[-1]["voice"], "cancelled")

    def test_inflight_stop_and_no_play_on_stale_display(self):
        p.answer("voice", self.home)
        row = q.claim(self.home)
        prefs.set_playful(False, self.home)
        self.assertFalse(q.displayed(self.home, row))
        key = self._voice()
        proc = Mock()
        proc.poll.return_value = None
        def busy(*args, **kwargs):
            if "timeout" in kwargs:
                prefs.set_playful(False, self.home)
                raise subprocess.TimeoutExpired("fake", 1)
        proc.communicate.side_effect = busy
        with patch.object(pet, "pcm", return_value=b"fake"), patch.object(pet.subprocess, "Popen", return_value=proc):
            voice = pet.Voice(self.home, self.home)
            voice.play(key)
            voice.worker.join(2)
            proc.kill.assert_called_once()
        self.assertEqual(q.receipts(self.home)[-1]["voice"], "cancelled")
