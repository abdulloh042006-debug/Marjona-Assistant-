"""Offline permission, resource, worker and server-contract tests."""
import fcntl
import io
import json
import os
import subprocess
import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from ai_archive import __main__ as cli
from ai_archive import catalog as c
from ai_archive import local, policy, server, worker
from test_catalog import ArchiveCase


class LocalTests(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.cat = c.load(self.root)
        self.row = self.cat.models[0]

    def test_no_approval_means_no_worker(self):
        with patch("subprocess.run") as proc:
            for value in (None, False, "yes", 1, {}):
                with self.assertRaises(c.Blocked):
                    local.run(self.cat, self.row.name, "prompt", approved=value)
            proc.assert_not_called()

    def test_pins_are_independent_of_data(self):
        for change in ({"license": "mit"}, {"revision": "0" * 40}, {"routing": "manual_only"},
                       {"kind": "datasets"}, {"role": "image_generation"}, {"role": "video_generation"},
                       {"paths": ("unverified.onnx",)}, {"present": False}, {"name": "arbitrary/mini"}):
            with self.subTest(change=change), self.assertRaises(c.Blocked):
                policy.cpu_files(replace(self.row, **change))
        with self.assertRaises(c.Blocked):
            self.cat.model("absent/name")
        self.assertEqual(len(policy.CPU), 3)
        self.assertFalse({"image_generation", "video_generation"} & {p.role for p in policy.CPU.values()})

    def test_insufficient_memory_never_starts(self):
        for host, group in [(0, 9999), (9999, 0), (1279, 9999), (1800, 383)]:
            with (patch.object(policy, "available_mib", return_value=host),
                  patch.object(policy, "cgroup_mib", return_value=group),
                  patch("subprocess.run") as proc, self.assertRaises(c.Blocked)):
                local.run(self.cat, self.row.name, "prompt", approved=True)
            proc.assert_not_called()

    def test_missing_memory_probe_or_avx2(self):
        with patch.object(policy.Path, "read_text", side_effect=OSError):
            self.assertEqual(policy.available_mib(), 0)
        with (patch.object(policy, "available_mib", return_value=4096),
              patch.object(policy, "cgroup_mib", return_value=4096),
              patch.object(policy.Path, "read_text", return_value="no flags")):
            with self.assertRaisesRegex(c.Blocked, "AVX2"):
                policy.check_cpu(self.row)

    def test_empty_shortlist_does_not_load_model(self):
        with patch("subprocess.run") as run, self.assertRaisesRegex(c.Blocked, "shortlist"):
            local.run(replace(self.cat, skills=()), self.row.name, "test", approved=True)
        run.assert_not_called()

    def test_missing_runtime(self):
        with (patch.object(policy, "available_mib", return_value=4096),
              patch.object(policy, "cgroup_mib", return_value=4096),
              patch.object(policy.Path, "read_text", return_value="avx2"),
              patch.object(policy.importlib.util, "find_spec", return_value=None),
              self.assertRaisesRegex(c.Blocked, "dependency")):
            policy.check_cpu(self.row)

    def test_request_limit_and_control_characters(self):
        for value in ("", " ", "a\nb", "a\0b", "x" * 513, "\u202ebad", 3):
            with self.assertRaises(c.Blocked):
                policy.prompt_text(value)
        self.assertEqual(policy.prompt_text("  Salom  "), "Salom")

    def test_no_prompt_in_argv_and_no_credential_inheritance(self):
        response = json.dumps({"model": self.row.name, "answer": "fixture"}).encode()
        with (patch.dict(os.environ, {"TEST_SECRET": "dummy", "PYTHONPATH": "unsafe"}),
              patch.object(local, "check_cpu"), patch("subprocess.run") as proc):
            proc.return_value = subprocess.CompletedProcess([], 0, response)
            answer = local.run(self.cat, self.row.name, "private QA", approved=True)
        self.assertEqual(answer["answer"], "fixture")
        argv, options = proc.call_args.args[0], proc.call_args.kwargs
        self.assertIn("-I", argv)
        self.assertNotIn("private QA", str(argv))
        self.assertNotIn("TEST_SECRET", options["env"])
        self.assertNotIn("PYTHONPATH", options["env"])
        self.assertEqual(options["env"]["CUDA_VISIBLE_DEVICES"], "")
        self.assertEqual(options["env"]["OPENBLAS_NUM_THREADS"], "1")
        self.assertFalse(options.get("shell"))
        self.assertEqual(json.loads(options["input"])["prompt"], "private QA")
        self.assertLessEqual(options["timeout"], 30)

    def test_worker_failure_never_falls_back(self):
        cases = [subprocess.TimeoutExpired("worker", 30), OSError(),
                 subprocess.CompletedProcess([], -9, b""),
                 subprocess.CompletedProcess([], 0, b"[]"),
                 subprocess.CompletedProcess([], 0, b'{"model":"wrong"}'),
                 subprocess.CompletedProcess([], 0, b"x"*16385)]
        for failure in cases:
            with (patch.object(local, "check_cpu"), patch("subprocess.run", side_effect=[failure]),
                  patch.object(server, "send") as remote, self.assertRaises(c.Blocked)):
                local.run(self.cat, self.row.name, "test", approved=True)
            remote.assert_not_called()

    def test_worker_rechecks_snapshot_and_lock(self):
        req = dict(approved=True, root=str(self.root), model=self.row.name, prompt="QA", snapshot="changed")
        with self.assertRaisesRegex(c.Blocked, "changed"):
            worker.execute(req)
        with c.directory(self.root) as fd:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(c.Blocked, "busy"):
                worker.execute(req)

    def test_tampered_bytes_never_reach_model_loader(self):
        req = dict(approved=True, root=str(self.root), model=self.row.name,
                   prompt="QA", snapshot=self.cat.snapshot)
        with (patch.object(worker, "check_cpu", side_effect=policy.cpu_files),
              patch.object(worker.resource, "setrlimit"), patch.object(worker, "rank") as rank,
              patch.dict("sys.modules", {"tokenizers": Mock()}), self.assertRaisesRegex(c.Blocked, "digest")):
            worker.execute(req)
        rank.assert_not_called()

    def test_summary_command_never_runs_inference(self):
        with (patch("sys.argv", ["ai_archive", "--root", str(self.root)]),
              patch("sys.stdout", new_callable=io.StringIO) as stdout,
              patch.object(local, "run") as run, patch.object(server, "send") as send):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(json.loads(stdout.getvalue())["counts"]["skills"]["catalogued"], 2)
        run.assert_not_called()
        send.assert_not_called()


class Response:
    def __init__(self, data, status=200, kind="application/json"):
        self.status = status
        self.data = json.dumps(data).encode()
        self.kind = kind

    def getheader(self, key, default):
        return self.kind

    def read(self, size):
        return self.data[:size]


class ServerTests(unittest.TestCase):
    def setUp(self):
        name = "THUDM/CogVideoX-2b"
        role, revision = server.SERVER_MODELS[name]
        self.row = c.Model(name, "models", role, revision, "apache-2.0",
                           "remote_compute_or_manual", (), 1, False)
        self.health = dict(loaded=True, resources_ok=True, idle=True, free_only=True, cost_micros=0,
                           model=name, revision=revision, role=role)
        self.config = {"JARVIS_AI_SERVER_MODEL": name+"@"+revision, "JARVIS_AI_SERVER_BUDGET": "0",
                       "JARVIS_AI_SERVER_ORIGIN": "https://private.test:8443",
                       "JARVIS_AI_SERVER_REVIEWED_ORIGIN": "https://private.test:8443"}
        self.enterContext(patch.dict(os.environ, self.config, clear=True))
        self.conn = self.enterContext(patch.object(server.http.client, "HTTPSConnection"))
        self.request = server.prepare(self.row, "synthetic sample")

    def send(self, responses, permission=lambda: True):
        self.conn.return_value.getresponse.side_effect = responses
        return server.send(self.row, self.request, approved=True, permitted=permission)

    def test_default_denied_no_network(self):
        for name in self.config:
            with patch.dict(os.environ, {name: ""}), self.assertRaises(c.Blocked):
                server.prepare(self.row, "test")
        with self.assertRaises(c.Blocked):
            server.send(self.row, self.request, permitted=lambda: True)
        with self.assertRaises(c.Blocked):
            self.send([], lambda: False)
        self.conn.assert_not_called()

    def test_paid_wrong_license_and_unreviewed_revision(self):
        for value in ("1", "0.1", "-1", "true"):
            with patch.dict(os.environ, {"JARVIS_AI_SERVER_BUDGET": value}), self.assertRaises(c.Blocked):
                server.prepare(self.row, "test")
        for change in ({"revision": "c"*40}, {"license": "other"}, {"kind": "datasets"},
                       {"role": "text"}, {"routing": "candidate_cpu"}):
            self.assertFalse(server.eligible(replace(self.row, **change)))
        self.conn.assert_not_called()

    def test_no_schemes_credentials_addresses_redirects_or_swaps(self):
        for bad in ("http://private.test", "https://user:key@private.test", "https://private.test/go",
                    "https://127.0.0.1:1234", "https://localhost", "https://private.test:99999",
                    "https://other.test?query=1", "https://private.test#frag", "https://foo.localhost",
                    "https://private.test:0", "https://bad..test", "https://example.test\n"):
            with patch.dict(os.environ, {"JARVIS_AI_SERVER_ORIGIN": bad,
                                         "JARVIS_AI_SERVER_REVIEWED_ORIGIN": bad}), self.assertRaises(c.Blocked):
                server.prepare(self.row, "test")
        with patch.dict(os.environ, {"JARVIS_AI_SERVER_ORIGIN": "https://other.test"}), self.assertRaises(c.Blocked):
            self.send([])
        self.conn.assert_not_called()
        with self.assertRaises(c.Blocked):
            self.send([Response({}, 302)])
        self.assertEqual(self.conn.return_value.request.call_count, 1)

    def test_health_gate_does_not_leak_prompt(self):
        for invalid in ({"loaded": 1}, {"idle": False}, {"resources_ok": False}, {"cost_micros": False},
                        {"cost_micros": 2}, {"free_only": False}, {"revision": "x"}, {"role": "other"}):
            with self.subTest(invalid=invalid), self.assertRaises(c.Blocked):
                self.send([Response({**self.health, **invalid})])
        for request in self.conn.return_value.request.call_args_list:
            self.assertEqual(request.args[:3], ("GET", "/v1/bolam/health", None))
            self.assertNotIn("synthetic sample", str(request))
        self.assertEqual(self.conn.return_value.close.call_count, 8)

    def test_ambiguous_cost_or_dropped_tls_never_receives_prompt(self):
        bad = Response({})
        bad.data = b'{"cost_micros":7,"cost_micros":0}'
        with self.assertRaises(c.Blocked):
            self.send([bad])
        self.conn.return_value.sock = None
        with self.assertRaisesRegex(c.Blocked, "closed after preflight"):
            self.send([Response(self.health)])
        self.assertTrue(all(r.args[0] == "GET" for r in self.conn.return_value.request.call_args_list))

    def test_permission_revoked_before_post(self):
        with self.assertRaises(c.Blocked):
            self.send([Response(self.health)], Mock(side_effect=[True, False]))
        self.assertEqual(self.conn.return_value.request.call_count, 1)

    def test_exact_prompt_only_mock_job(self):
        response = self.send([Response(self.health), Response({"job_id": "test_01", "cost_micros": 0})])
        self.assertEqual(response, {"job_id": "test_01"})
        calls = self.conn.return_value.request.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1].args[:2], ("POST", "/v1/bolam/run"))
        self.assertEqual(json.loads(calls[1].args[2]),
                         dict(model=self.row.name, revision=self.row.revision, role=self.row.role,
                              prompt="synthetic sample", max_cost_micros=0))

    def test_wall_clock_deadline_stops_slow_health_and_forbids_late_post(self):
        release = threading.Event()
        slow = Response(self.health)
        slow.read = lambda n: (release.wait(3), slow.data)[1]
        start = time.monotonic()
        try:
            with patch.object(server, "DEADLINE_SECONDS", 0.12), self.assertRaisesRegex(c.Blocked, "timed out"):
                self.send([slow])
            self.assertLess(time.monotonic() - start, 2)
            with self.assertRaisesRegex(c.Blocked, "still active"):
                self.send([])
        finally:
            release.set()
            self.assertTrue(server._BUSY.acquire(timeout=2))
            server._BUSY.release()
        self.assertEqual(self.conn.return_value.request.call_count, 1)

    def test_slow_post_is_unknown_and_never_retried(self):
        release = threading.Event()
        slow = Response({"cost_micros": 0, "job_id": "test"})
        slow.read = lambda n: (release.wait(3), slow.data)[1]
        try:
            with patch.object(server, "DEADLINE_SECONDS", 0.2), self.assertRaisesRegex(c.Blocked, "unknown"):
                self.send([Response(self.health), slow])
        finally:
            release.set()
            self.assertTrue(server._BUSY.acquire(timeout=2))
            server._BUSY.release()
        self.assertEqual(self.conn.return_value.request.call_count, 2)

    def test_text_contract_returns_plain_answer(self):
        name = "Qwen/Qwen3-0.6B"
        role, revision = server.SERVER_MODELS[name]
        self.row = replace(self.row, name=name, role=role, revision=revision, routing="candidate_cpu")
        self.health.update(model=name, role=role, revision=revision)
        with patch.dict(os.environ, {"JARVIS_AI_SERVER_MODEL": name + "@" + revision}):
            self.request = server.prepare(self.row, "synthetic")
            value = self.send([Response(self.health), Response({"answer": "fixture", "cost_micros": 0})])
            self.assertEqual(value, {"answer": "fixture"})

    def test_unknown_outcome_is_never_retried_or_fetched(self):
        for result in (Response({"job_id": "https://invalid/", "cost_micros": 0}),
                       Response({}, 500), Response({"payload": "a"*17000}), TimeoutError()):
            self.conn.reset_mock()
            with self.assertRaisesRegex(c.Blocked, "unknown"):
                self.send([Response(self.health), result])
            self.assertEqual(self.conn.return_value.request.call_count, 2)
