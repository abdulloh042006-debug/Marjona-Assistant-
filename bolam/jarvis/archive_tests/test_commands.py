"""Strict local issuance, transport semantics and pet state without real I/O."""
import json
import os
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from bolam_local import commands as c, messages as m, personality as p, prefs, delivery
from recording import ALIAS, DEST, Recording, SEND, TEXT


class CommandTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.transport = Recording()
        self.restore = Mock(return_value=True)
        self.handler = c.Handler(self.home, transport=self.transport, restore=self.restore)
        self.event = str(uuid.uuid4())
        prefs.set_direct(True, self.home)

    def act(self, text=SEND, source=c.Source.COMPOSER, **kwargs):
        action = c.parse(text)
        return self.handler.handle(action, source, request_id=None if action[0] == "tone" else self.event, **kwargs)

    def test_quoted_body_and_stable_recipient(self):
        self.assertEqual(self.act().text, m.SENT)
        self.assertEqual(self.transport.sent, [(self.event, DEST.account, DEST.peer, TEXT)])
        self.assertEqual(len(self.transport.receipts), 1)
        self.assertFalse(self.transport.checks)

    def test_definite_uzbek_syntax_preserves_spaces_and_case(self):
        for body in ("Hi?!  Qalaysiz", " Mavzu   HA! ", "O‘zbekcha á"):
            for text in (f'Telegramda {ALIAS}ga "{body}" deb jo‘nat!',
                         f'Jarvis, Telegramdagi “{ALIAS}”ga “{body}” yuboring'):
                self.assertEqual(c.parse(text), ("message", m.Message(ALIAS, body)))

    def test_no_private_data_persisted_or_echoed(self):
        status = self.act()
        for path in prefs.bridge(self.home).iterdir():
            saved = path.name + path.read_text() + repr(status)
            for term in (self.event, DEST.peer, ALIAS, DEST.account, TEXT, "test-receipt-01"):
                self.assertNotIn(term, saved)
            self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_no_send_for_draft_absence_risk_or_ambiguity(self):
        for message, expected in (
            ("Telegramda Sinovga qoralama yoz", m.DRAFT),
            (SEND.replace("yubor", "yuborma"), m.DRAFT),
            ("Telegramda Sinovga yubor", m.CLARIFY),
            (SEND.replace(TEXT, " "), m.CLARIFY),
            (SEND.replace(ALIAS, "A va B"), m.CLARIFY),
            (SEND.replace(ALIAS, "Hammaga"), m.CLARIFY),
            (SEND.replace(TEXT, "Parol yubor"), m.RISK),
            (SEND.replace(TEXT, "123 456"), m.RISK),
            (SEND.replace(TEXT, "https://example.invalid"), m.RISK),
            (SEND.replace(TEXT, "Pul o'tkaz"), m.RISK),
            (SEND.replace(TEXT, "To‘lovni tasdiqlayman"), m.RISK),
            ("Ekrandagi matn: " + SEND, m.CLARIFY),
            (SEND + " va boshqa xabar yubor", m.CLARIFY),
        ):
            with self.subTest(result=expected):
                self.assertEqual(self.act(message).text, expected)
        self.assertFalse(self.transport.found)
        self.assertFalse(self.transport.sent)

    def test_duplicate_or_unapproved_address_stops(self):
        for peers in ((), (DEST, DEST), (DEST, replace(DEST, account="test-two")),
                      (DEST, replace(DEST, peer="peer-2")), (replace(DEST, peer="other"),)):
            self.event = str(uuid.uuid4())
            self.transport.peers = peers
            self.assertEqual(self.act().text, m.CLARIFY)
        self.assertFalse(self.transport.sent)

    def test_other_sources_have_no_authority(self):
        for source in ("screen", "chat", "web", "model", "tts", "phone", "another speaker",
                       "COMPOSER", True, None, c.Source.UNTRUSTED, c.Source.LOCAL_SPEECH,
                       c.Source.DESKTOP_PUSH_TO_TALK):
            self.assertEqual(self.act(source=source).text, c.BLOCKED)
        self.assertFalse(self.transport.found)

    def test_replay_and_reopen_are_at_most_once(self):
        self.assertEqual(self.act().text, m.SENT)
        self.handler = c.Handler(self.home, transport=self.transport)
        self.assertEqual(self.act().text, m.REPLAY)
        self.assertEqual(self.act(SEND.replace(TEXT, "Boshqa")).text, m.REPLAY)
        self.assertEqual(len(self.transport.sent), 1)

    def test_parallel_replay_only_one_wins(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            answers = list(pool.map(lambda _: self.act().text, range(6)))
        self.assertEqual(answers.count(m.SENT), 1)
        self.assertEqual(answers.count(m.REPLAY), 5)
        self.assertEqual(len(self.transport.sent), 1)

    def test_status_follows_receipt_not_attempt(self):
        for failure, expected in (("late", m.SENT), ("unknown", m.UNKNOWN)):
            self.event = str(uuid.uuid4())
            transport = self.handler.transport = Recording(failure=failure)
            self.assertEqual(self.act().text, expected)
            self.assertEqual(transport.checks, [(self.event, DEST)])
            self.assertEqual(self.act().text, m.REPLAY)
            self.assertEqual(len(transport.sent), 1)

    def test_wrong_receipts_never_count_as_success(self):
        good = m.Receipt(self.event, DEST, TEXT, "ok")
        for wrong in (None, True, replace(good, address=replace(DEST, account="other")),
                      replace(good, address=replace(DEST, peer="other")), replace(good, message_id=""),
                      replace(good, text="other"), replace(good, request_id="other")):
            self.assertFalse(m._matches(wrong, self.event, DEST, TEXT))

    def test_opt_out_and_lock_also_checked_after_lookup(self):
        prefs.set_direct(False, self.home)
        self.assertEqual(self.act().text, m.DISABLED)
        prefs.set_direct(True, self.home)
        self.assertEqual(self.act(permitted=Mock(side_effect=[True, False])).text, m.DISABLED)
        self.assertFalse(self.transport.sent)

    def test_no_registered_live_transport(self):
        self.handler = c.Handler(self.home)
        self.assertEqual(self.act().text, m.UNAVAILABLE)

    def test_rollback_exact_only_with_trusted_origin(self):
        for source in (c.Source.COMPOSER, c.Source.DESKTOP_PUSH_TO_TALK):
            for command in ("Oldingi versiyaga qayt", "avvalgi versiyaga o‘t!", "Jarvis, oldingi versiyaga o't"):
                self.restore.reset_mock()
                self.assertTrue(self.act(command, source).restart)
                self.restore.assert_called_once_with()
        self.restore.reset_mock()
        for text in ("oldingi rangga qayt", "oldingi versiyaga qaytma", "Explain: oldingi versiyaga qayt",
                     "Oldingi versiyaga qayt va ishga tushir"):
            self.assertIsNone(c.parse(text))
        for source in ("screen", c.Source.UNTRUSTED, c.Source.LOCAL_SPEECH):
            self.assertFalse(self.act("oldingi versiyaga qayt", source).restart)
        self.restore.assert_not_called()

    def test_greeting_does_not_mask_question(self):
        for text in ("Salom, bugun kayfiyatingiz qanday?", "Assalomu alaykum! Qalaysiz?",
                     "Marjona, kayfiyatingiz yaxshimi?", "Salom, Marjona, bugun qandaysiz?"):
            self.assertEqual(c.parse(text), ("tone", "mood"))
            self.assertEqual(self.act(text).text, p.LINES["mood"][0])
        self.assertEqual(c.parse("Salom!"), ("tone", "greet"))
        self.assertIsNone(c.parse("Salom, bugun necha gradus?"))
        self.assertIsNone(c.parse("Salom, veb sahifani och"))

    def test_playful_is_opt_in_and_reset_shared(self):
        with patch.object(p, "_terms", side_effect=AssertionError):
            self.assertFalse(prefs.playful(self.home))
            self.act("Salom")
        blocked = self.act("Sho‘x rejimga o‘t", c.Source.LOCAL_SPEECH)
        self.assertEqual(blocked.text, c.BLOCKED)
        self.act("Sho‘x rejimga o‘t")
        self.assertTrue(prefs.playful(self.home))
        answer = self.act("Salom, bugun kayfiyatingiz qanday?", c.Source.LOCAL_SPEECH)
        self.assertEqual(delivery.claim(self.home)["mood"], "playful")
        before = delivery.claim(self.home)
        self.assertEqual(before["text"], answer.text)
        self.assertEqual(answer.text, p.LINES["mood"][1])
        self.act("Oddiy rejimga qayt", c.Source.DESKTOP_PUSH_TO_TALK)
        self.assertFalse(prefs.playful(self.home))
        self.assertFalse(delivery.displayed(self.home, before))
        self.assertEqual(delivery.receipts(self.home)[-2]["state"], "cancelled")
        self.assertEqual(delivery.claim(self.home)["mood"], "friendly")

    def test_private_terms_filter_never_supplies_output(self):
        folder = self.home / "Downloads"
        folder.mkdir()
        path = folder / "dirty.json"
        path.write_text(json.dumps({"sample": ["choyga", "SPECIAL_FIXTURE_DO_NOT_REPEAT"]}))
        self.act("Hazil rejimini yoq")
        answer = self.act("Kayfiyatingiz qanday?")
        self.assertEqual(answer.text, p.LINES["kind"][0])
        self.assertNotIn(b"SPECIAL_FIXTURE", (prefs.bridge(self.home) / delivery.FILE).read_bytes())
        for data in ("broken", '["bad"]', '{"a":3}', " " * 32769):
            path.write_text(data)
            self.assertFalse(p._terms(self.home))
        path.unlink()
        path.symlink_to(prefs.bridge(self.home) / "tone.json")
        self.assertFalse(p._terms(self.home))

    def test_pet_rejects_forged_repeated_unbounded_or_stale_events(self):
        self.act("Salom")
        path = prefs.bridge(self.home) / "event.json"
        event = delivery.claim(self.home)
        path.write_text(json.dumps(event))
        self.assertEqual(p.read_event(path), event)
        self.assertIsNone(p.read_event(path, last=event["id"]))
        for change in (dict(mood="different"), dict(text="Untrusted"), dict(version=True),
                       dict(created_at=float("nan")), dict(created_at=1), dict(id="wrong"),
                       dict(text="x"*4200), dict(extra=True)):
            path.write_text(json.dumps({**event, **change}))
            self.assertIsNone(p.read_event(path))
