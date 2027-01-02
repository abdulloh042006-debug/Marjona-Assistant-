"""Data-only Uzbek search, including the eight audit fixtures."""
import io
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from ai_archive import __main__ as cli, catalog as c, lookup, policy, review
from test_catalog import ArchiveCase


class LookupTests(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.cat = c.load(self.root)
        skill = self.cat.skills[0]
        self.priority = tuple(replace(skill, name=n) for n in (
            "requesting-code-review", "code-review", "systematic-debugging", "test-driven-development"))
        self.design = tuple(replace(skill, name=n, priority=False, source=src, member=member, digest=digest)
                            for n, (src, member, digest) in lookup.DESIGN.items())
        self.cat = replace(self.cat, skills=self.priority + self.design, models=(
            replace(self.cat.models[0], name="sample/media", role="video_generation"),))

    def test_audit_queries(self):
        for query, first in [
            ("kodni ko‘rib chiq", "code-review"), ("kodni ko'rib chiq", "code-review"),
            ("KODNI TEKSHIR", "code-review"), ("xatoni topish", "systematic-debugging"),
            ("xatoni tuzat", "systematic-debugging"), ("test yoz", "test-driven-development"),
            ("videoni yarat", "sample/media"), ("arkivda yo‘q", None),
        ]:
            with self.subTest(query=query):
                matches = lookup.search(self.cat, query)
                self.assertEqual(matches[0].name if matches else None, first)
                if matches and isinstance(matches[0], c.Model):
                    with self.assertRaises(c.Blocked):
                        policy.cpu_files(matches[0])

    def test_case_apostrophes_punctuation_and_exact_name(self):
        for mark in ("‘", "’", "ʻ", "ʼ", "'", chr(96), ""):
            matches = lookup.search(self.cat, f"Kodni  ko{mark}rib chiqing!")
            self.assertEqual(matches[0].name, "code-review")
        self.assertEqual(lookup.search(self.cat, "code-review"), [self.priority[1]])
        self.assertFalse(lookup.search(self.cat, "???"))

    def test_no_priority_or_no_source_no_suggestion(self):
        for change in (dict(priority=False), dict(present=False)):
            cat = replace(self.cat, skills=tuple(replace(s, **change) for s in self.priority))
            self.assertFalse(lookup.search(cat, "kodni tekshir"))

    def test_design_bound_by_source_member_and_digest(self):
        for query, name in [("veb dizayn", "frontend-design"), ("mobil ilova", "expo-ui"),
                            ("3D", "threejs-data-visualization")]:
            matches = lookup.search(self.cat, query)
            self.assertEqual(matches[0].name, name)
            self.assertTrue(all(not review.can_preview(s) for s in matches))
        for change in (dict(digest="c"*64), dict(member="other"), dict(source="other"), dict(present=False)):
            cat = replace(self.cat, skills=tuple(replace(s, **change) for s in self.design))
            self.assertFalse(lookup.search(cat, "3D"))
        self.assertLessEqual(len(lookup.search(self.cat, "", "design")), 5)

    def test_cli_find_never_calls_any_runtime(self):
        for query, status in [("videoni yarat", "CATALOG_ONLY_OR_SERVER_OPT_IN"),
                              ("test yoz", "CATALOG_ONLY"), ("mavjud emas", "NO_RESULT")]:
            with (patch("sys.argv", ["ai_archive", "--root", str(self.root), "--find", query]),
                  patch.object(c, "load", return_value=self.cat),
                  patch("sys.stdout", new_callable=io.StringIO) as stdout,
                  patch("subprocess.run") as run, patch("socket.create_connection") as connect):
                self.assertEqual(cli.main(), 0)
                self.assertEqual(json.loads(stdout.getvalue())["status"], status)
            run.assert_not_called()
            connect.assert_not_called()
