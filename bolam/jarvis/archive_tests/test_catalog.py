"""Tiny synthetic v1 archive. Tests do not access the user's archive or provider."""
import csv
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_archive import catalog as c
from ai_archive import policy, review


def sha(value):
    return hashlib.sha256(value).hexdigest()


class ArchiveCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.index = {
            "path": c.SKILLS, "priority_path": c.PRIORITY, "unique_count": 2, "priority_count": 1,
            "automatic_activation": False, "candidates_require_review": True,
        }
        self.policy = {
            "auto_load": False, "local_memory_guard_required": True, "keep_default_voice": "Aoede",
            "camera_requires_consent": True, "remote_requires_explicit_config_and_budget": True,
            "max_concurrent_heavy_models": 1, "use_local_cache_for_inference": True,
        }
        self.model = self.make_model(policy.MINI)
        self.data = {
            "schema_version": 1, "skill_index": self.index, "runtime_policy": self.policy,
            "models_and_datasets": [self.model], "root_hint_local": "/unrelated",
            "root_hint_teledrive": "https://example.invalid",
        }
        self.registry()
        self.skill = dict(category="tools", skill="alpha", source_archive="sources/one.tar.gz",
                          upstream_path="alpha/SKILL.md", sha256=sha(b"alpha"), license_notice="LICENSE")
        self.curated = dict(self.skill, category="other", source_archive="sources/two.tar.gz")
        self.other = dict(self.skill, skill="beta", sha256=sha(b"beta"), source_archive="original user archive")
        self.csv(c.SKILLS, [self.skill, self.curated, self.other])
        self.csv(c.PRIORITY, [dict(self.curated, domain="review")])
        self.file("sources/two.tar.gz", b"not executable")
        self.code = dict(repo="org/code", category="tools", commit="a"*40, filename="code.tar.gz",
                         status="verified", sha256=sha(b"safe"), bytes=4)
        self.csv(c.SOURCES, [self.code, dict(self.code, repo="org/link", status="link_only_or_failed",
                                             filename="unavailable.tar.gz", sha256="", bytes="")])
        self.file("source-archives/code.tar.gz", b"safe")

    def file(self, name, content):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(content)
        return path

    def csv(self, name, rows):
        path = self.file(name, b"")
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def registry(self, payload=None):
        raw = json.dumps(self.data).encode() if payload is None else payload
        self.file(c.REGISTRY, raw)
        self.file(c.CHECKSUMS, f"{sha(raw)}  {c.REGISTRY}\n".encode())

    def make_model(self, name):
        pin = policy.CPU[name]
        prefix = f"models/{name.replace('/', '--')}/{pin.revision}/"
        paths = [prefix + pin.graph, prefix + "tokenizer.json"]
        for path in paths:
            self.file(path, b"tiny")
        return dict(id=name, kind="models", role=pin.role, revision=pin.revision, license=pin.license,
                    size_bytes=8, verified_files=2, paths=paths, auto_load=False, routing="candidate_cpu")


class CatalogTests(ArchiveCase):
    def test_inventory_is_metadata_only(self):
        with (patch("subprocess.run") as run, patch("socket.create_connection") as connect,
              patch.object(c, "read", wraps=c.read) as reader):
            data = c.load(self.root)
        run.assert_not_called()
        connect.assert_not_called()
        self.assertEqual({call.args[1] for call in reader.call_args_list},
                         {c.REGISTRY, c.CHECKSUMS, c.PRIORITY, c.SKILLS, c.SOURCES})
        self.assertEqual(data.warnings, ())
        self.assertEqual(data.summary()["code"], {"catalogued": 2, "present": 1})
        self.assertEqual(data.summary()["skills"], {"catalogued": 2, "present": 1})
        self.assertEqual(data.skills[0].source, "sources/two.tar.gz")
        self.assertEqual(data.skills[0].category, "review")
        bound = {name: sha((self.root / name).read_bytes())
                 for name in (c.REGISTRY, c.SKILLS, c.PRIORITY, c.SOURCES)}
        self.assertEqual(data.snapshot, sha(json.dumps(bound, sort_keys=True,
                                                       separators=(",", ":")).encode()))

    def test_bound_inputs_rejected_by_ui_and_worker(self):
        from ai_archive import worker
        original = c.load(self.root)
        request = dict(root=str(self.root), prompt="fixture", approved=True,
                       model=policy.MINI, snapshot=original.snapshot)
        for name in (c.REGISTRY, c.SKILLS, c.PRIORITY, c.SOURCES):
            with self.subTest(index=name):
                path = self.root / name
                before = path.read_bytes()
                if name == c.REGISTRY:
                    self.registry(before + b" ")
                else:
                    self.file(name, before + b"\n")
                current = c.load(self.root)
                self.assertNotEqual(current.snapshot, original.snapshot)
                self.assertEqual(current.warnings, ())
                with self.assertRaisesRegex(c.Blocked, "changed"):
                    c.check_current(original)
                with patch.object(worker, "check_cpu") as cpu, self.assertRaisesRegex(c.Blocked, "changed"):
                    worker.execute(request)
                cpu.assert_not_called()
                if name == c.REGISTRY:
                    self.registry(before)
                else:
                    self.file(name, before)
                c.check_current(original)

    def test_optional_missing_and_malformed_disable_only_their_tab(self):
        original = c.load(self.root)
        for name in (c.PRIORITY, c.SKILLS, c.SOURCES):
            path = self.root / name
            before = path.read_bytes()
            path.unlink()
            missing = c.load(self.root)
            self.file(name, b"invalid\n")
            malformed = c.load(self.root)
            self.assertEqual(len({original.snapshot, missing.snapshot, malformed.snapshot}), 3)
            for cat in (missing, malformed):
                self.assertEqual(cat.models, original.models)
                self.assertEqual(len(cat.warnings), 1)
                self.assertEqual(bool(cat.skills), name == c.SOURCES)
                self.assertEqual(bool(cat.sources), name != c.SOURCES)
            self.file(name, before)

    def test_partial_registry_and_duplicate_keys_fail_closed(self):
        for raw in (b'{"x":1,"x":2}', b'{"schema_version":', b"[]", b"\xff",
                    b'{"schema_version":true}', b'{"schema_version":2}'):
            with self.subTest(raw=raw):
                self.registry(raw)
                with self.assertRaises(c.Blocked):
                    c.load(self.root)
        self.registry(b"x" * (c.MIB+1))
        with self.assertRaisesRegex(c.Blocked, "size"):
            c.load(self.root)

    def test_checksum_is_required_unique_and_verified(self):
        path = self.root / c.CHECKSUMS
        content = path.read_bytes()
        for value in (b"broken", content * 2, b"0"*64 + content[64:]):
            path.write_bytes(value)
            with self.assertRaises(c.Blocked):
                c.load(self.root)
        path.unlink()
        with self.assertRaises(c.Blocked):
            c.load(self.root)

    def test_invalid_names_and_wrong_folders(self):
        for value in ("../elsewhere", "https://invalid/", "folder\\windows", "/absolute", "./a",
                      "a/../b", "a//b", "a/./b", "a%2F", "file\x00", "models/wrong/revision/graph"):
            self.model["paths"][0] = value
            self.registry()
            with self.subTest(value=value), self.assertRaises(c.Blocked):
                c.load(self.root)

    def test_refuse_mounts_and_non_absolute_roots(self):
        for root in ("relative", "/", "/a/../b", "/mock/TeleDrive/archive"):
            with self.subTest(root=root), self.assertRaises(c.Blocked):
                c.load(root)
        with patch.object(Path, "read_text", return_value="1 2 0:3 / /tmp rw - fuse.rclone other rw"):
            with self.assertRaisesRegex(c.Blocked, "cache"):
                c.load(self.root)

    def test_symlinks_cannot_reach_files_or_directories(self):
        original = self.root / self.model["paths"][0]
        original.unlink()
        original.symlink_to(self.root / self.model["paths"][1])
        self.assertFalse(c.load(self.root).models[0].present)
        with self.assertRaises(OSError):
            c.read(self.root, self.model["paths"][0], 20)
        folder = self.root / "jarvis-integration"
        alternate = self.root / "other"
        folder.rename(alternate)
        folder.symlink_to(alternate, target_is_directory=True)
        with self.assertRaises(c.Blocked):
            c.load(self.root)

    def test_fifo_never_blocks(self):
        path = self.root / c.REGISTRY
        path.unlink()
        os.mkfifo(path)
        with self.assertRaises(c.Blocked):
            c.load(self.root)

    def test_metadata_never_grants_auto_execution(self):
        for key, value in (("auto_load", True), ("max_concurrent_heavy_models", True),
                           ("max_concurrent_heavy_models", 2), ("keep_default_voice", "Other"),
                           ("camera_requires_consent", False), ("local_memory_guard_required", 1),
                           ("use_local_cache_for_inference", False),
                           ("remote_requires_explicit_config_and_budget", False)):
            with self.subTest(key=key), patch.dict(self.policy, {key: value}):
                self.registry()
                with self.assertRaises(c.Blocked):
                    c.load(self.root)

    def test_reject_inconsistent_entries(self):
        for key, value in (("size_bytes", True), ("kind", "datasets"), ("auto_load", 0),
                           ("routing", "auto"), ("verified_files", 7), ("revision", "unsafe"),
                           ("role", "dataset"), ("id", "a/b/c"), ("paths", self.model["paths"][:1]*2)):
            with self.subTest(key=key), patch.dict(self.model, {key: value}):
                self.registry()
                with self.assertRaises(c.Blocked):
                    c.load(self.root)
        self.data["models_and_datasets"].append(self.model)
        self.registry()
        with self.assertRaises(c.Blocked):
            c.load(self.root)

    def test_missing_and_size_mismatch_are_catalog_only(self):
        path = self.root / self.model["paths"][0]
        path.write_bytes(b"partial")
        self.assertFalse(c.load(self.root).models[0].present)
        path.unlink()
        data = c.load(self.root)
        self.assertFalse(data.models[0].present)
        with self.assertRaises(c.Blocked):
            policy.cpu_files(data.models[0])

    def test_untrusted_skill_shortlist_disables_only_skills(self):
        for key, value in (("automatic_activation", True), ("candidates_require_review", False),
                           ("unique_count", 1), ("priority_path", "../../secret"), ("priority_count", 2)):
            with self.subTest(key=key), patch.dict(self.index, {key: value}):
                self.registry()
                data = c.load(self.root)
                self.assertFalse(data.skills)
                self.assertTrue(data.warnings and data.models and data.sources)

    def test_priority_must_match_exact_source(self):
        self.csv(c.PRIORITY, [dict(self.curated, domain="test", source_archive="wrong.tar.gz")])
        self.assertFalse(c.load(self.root).skills)

    def test_malformed_csv_never_activates_anything(self):
        for path in (c.SOURCES, c.PRIORITY, c.SKILLS):
            original = (self.root / path).read_bytes()
            for raw in (b"a,a\nb,c\n", b"\xff\n", b"a,b\nunbalanced,\x00\n", b'"'*2500000):
                self.file(path, raw)
                data = c.load(self.root)
                self.assertTrue(data.warnings)
                self.assertTrue(data.models)
            self.file(path, original)

    def test_swapped_source_checksum_does_not_verify(self):
        data = c.load(self.root)
        source, missing = data.sources
        with self.assertRaises(c.Blocked):
            review.verify_source(data, source)
        self.assertEqual(review.verify_source(data, source, approved=True), sha(b"safe"))
        self.file("source-archives/code.tar.gz", b"evil")
        for row in (source, missing):
            with self.assertRaises(c.Blocked):
                review.verify_source(data, row, approved=True)

    def test_no_skill_preview_without_matching_allowlist_and_permission(self):
        data = c.load(self.root)
        with patch("tarfile.open") as unpack:
            for skill in data.skills:
                with self.assertRaises(c.Blocked):
                    review.preview(data, skill, approved=True)
            unpack.assert_not_called()
        allowed = c.Skill(review.NAME, "engineering", review.ARCHIVE, review.MEMBER, review.SKILL_SHA,
                          review.PREFIX + "LICENSE", True, True)
        self.file(review.ARCHIVE, b"untrusted")
        known = c.Catalog(self.root, "fixture", (), (allowed,), (), ())
        with patch("tarfile.open") as unpack:
            for approval in (1, False, True):
                with self.assertRaises(c.Blocked):
                    review.preview(known, allowed, approved=approval)
            unpack.assert_not_called()
