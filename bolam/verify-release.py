"""Reproducible versioned launcher QA. Run only using verify-release.sh."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "linux"))
import bolam_release as release

ROOT = Path("/lab/fixture")
BASE = ROOT / "releases/baseline/source"
PROFILE = ROOT / "profile"
SOURCE = ROOT / "jarvis"
ALIAS = "ai_archive/lookup.py"
PYTHON = Path("/opt/venv/bin/python")


def command(*args, cwd=ROOT, env=None, expected=0, timeout=240):
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    data = result.stdout.decode("utf-8", "replace")
    if result.returncode != expected:
        print(data[-2200:], flush=True)
        raise AssertionError(f"unexpected return code {result.returncode}")
    return data


def state(root=ROOT):
    return json.loads((root / "active.json").read_bytes())


def display(root, expected):
    ref = state(root)["current"]
    assert ref["id"] == expected and not state(root)["trial"]
    output = command(root / "launch-jarvis", "--smoke-test", cwd=root)
    assert "JARVIS smoke test passed (source," in output
    assert f"BOLAM_BUILD {expected} {ref['sha256']}" in output
    release.verify(root / "releases" / expected, ref)
    print("LAUNCH", root.name, expected, ref["sha256"], flush=True)


def audit(root, operation):
    for path in sorted((root / "release-logs").glob("*.json"), reverse=True):
        data = path.read_bytes()
        assert path.stem.endswith(release.sha(data)) and not path.stat().st_mode & 0o222
        row = json.loads(data)
        if row["operation"] == operation:
            print("LOG", path.name, row["status"], row.get("error", ""), row["wall_ms"], flush=True)
            for check in row["checks"]:
                print(check["phase"], check["build"]["id"], check["ok"], check.get("tests", ""),
                      check.get("failed", ""), check.get("exit", ""), check.get("wall_ms", 0), "ms",
                      check.get("peak_rss_kib", 0), "KiB", flush=True)
            return row
    raise AssertionError("No validation log")


def fingerprint(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file() and "logs" not in p.parts}


def seed():
    assert SOURCE.is_dir() and not (ROOT / "reviewed.json").exists()
    display(ROOT, "baseline")
    output = command(PYTHON, "-EB", "-c", """
from core.runtime_paths import initialize_user_data
from memory import config_manager as m
from actions.vision_local import consent
initialize_user_data()
m.save_voice('Aoede')
m.save_provider_selection('offline')
m.save_computer_control('ask')
assert m.get_voice() == 'Aoede' and m.get_provider_selection() == 'offline'
assert consent.set_consent({'camera', 'screen'}) == {'camera', 'screen'}
""", cwd=BASE, env=dict(os.environ, JARVIS_PROFILE_DIR=str(PROFILE), JARVIS_DATA_DIR=str(PROFILE)))
    (PROFILE / "memory" / "qa-data.txt").write_text("synthetic profile data")
    (PROFILE / "config" / "qa-credential.bin").write_bytes(os.urandom(32))
    before = fingerprint(PROFILE)
    assert "config/qa-credential.bin" in before and "config/local_vision_consent.json" in before
    (ROOT / "profile-before.json").write_bytes(release.dump(before))
    print("PROFILE fixture SHA", release.sha(release.dump(before)), "files", len(before), flush=True)
    initial = audit(ROOT, "initialize")
    assert initial["checks"][0]["readiness"]["registry"] == release.ARCHIVE_SHA


def unchanged(root=ROOT):
    before = json.loads((root / "profile-before.json").read_bytes())
    after = fingerprint(root / "profile")
    assert after == before, sorted(release.changed(before, after))
    print("UNCHANGED", root.name, "data, config, grant, credential", release.sha(release.dump(after)),
          flush=True)


def recipe(name):
    # Only this public, inert catalog lookup changes. No skills are executed.
    original = (BASE / ALIAS).read_text()
    good = original.replace('"test yoz": ("test-driven-development",)',
                            '"test tuz": ("test-driven-development",), "test yoz": ("test-driven-development",)')
    assert good != original
    if name == "B":
        return good
    if name == "C":
        # Regression breaks an existing real desktop fixture in test_ai_archive.py.
        return good.replace('"kodni tekshir": _REVIEW', '"mini orb request": _REVIEW')
    if name == "D":
        # A reviewed, deliberately broken readiness fixture, never shipped as an active module.
        return good + '\nimport os\nif os.environ.get("BOLAM_PHASE") == "post":\n    raise RuntimeError("QA")\n'
    raise ValueError("unknown fixture")


def build(name):
    candidate = Path("/lab") / ("package-" + name)
    assert not candidate.exists()
    # The disposable bootstrap checkout is distinct from the running release tree.
    path = SOURCE / ALIAS
    original = path.read_bytes()
    try:
        path.write_text(recipe(name))
        ref = release.package(SOURCE, candidate, name)
    finally:
        path.write_bytes(original)
    manifest = release.verify(candidate, ref)
    old = release.inventory(BASE)
    delta = release.changed(old, manifest["files"])
    assert list(delta) == [ALIAS] and delta[ALIAS]["after"] == release.sha(recipe(name).encode())
    # Trusted fixture recipe above reviewed independently of the package.
    known = release.describe(name, {**old, ALIAS: release.sha(recipe(name).encode())})
    assert ref == release.reference(known)
    policy = ROOT / "reviewed.json"
    approved = json.loads(policy.read_bytes()) if policy.exists() else {}
    approved[name] = ref["sha256"]
    release.atomic(policy, release.dump(approved))
    print("REVIEWED", name, ref["sha256"], ALIAS, delta[ALIAS], flush=True)
    return candidate


def apply(name, *, reuse=False):
    candidate = Path("/lab/package-" + name) if reuse else build(name)
    before = state()
    rc = 0 if name == "B" else 1
    command(PYTHON, "-IB", ROOT / "bolam_release.py", "apply", candidate, expected=rc, timeout=340)
    row = audit(ROOT, "apply")
    after = state()
    assert row["candidate"]["id"] == name and list(row["changed"]) == [ALIAS]
    if name == "B":
        assert before["current"]["id"] == "baseline" and after["previous"] == before["current"]
        assert [x["phase"] for x in row["checks"]] == ["regression", "staging", "post"]
        assert row["status"] == "ok" and all(x["ok"] for x in row["checks"])
        assert row["checks"][1]["readiness"] == row["checks"][2]["readiness"]
        assert json.loads((ROOT / "known-good.json").read_bytes()) == before
        assert b'"test tuz":' in (ROOT / "releases/B/source" / ALIAS).read_bytes()
    else:
        assert after == before and row["status"] == "failed"
        if name == "C":
            assert len(row["checks"]) == 1 and row["checks"][0]["failed"]
            assert "promoted" not in row
        if name == "D":
            assert row["promoted"]["id"] == "D" and row["automatic_rollback"]
            assert [x["ok"] for x in row["checks"]] == [True, True, False, True]
    display(ROOT, "B")
    unchanged()


def errors():
    manager = release.Manager(ROOT)
    stable = state()
    assert stable["current"]["id"] == "B" and stable["previous"]["id"] == "baseline"
    ref = stable["current"]
    folder = Path("/lab/package-B")
    expected_log = ROOT / "release-logs"
    saved = (ROOT / "active.json").read_bytes()

    def did_not_change(label, operation, phrase=None):
        try:
            operation()
        except (release.GateError, OSError) as exc:
            assert phrase is None or phrase in str(exc), str(exc)
        else:
            raise AssertionError(label + " did not fail")
        assert (ROOT / "active.json").read_bytes() == saved
        manager._manifest(ref)
        print("BLOCKED", label, "B unchanged", flush=True)

    # The anchor is in the independent review policy, not the bundle.
    manifest = folder / "manifest.json"
    old = manifest.read_bytes()
    try:
        release.atomic(manifest, old + b" ")
        did_not_change("manifest tamper", lambda: manager.apply(folder), "unreviewed manifest")
    finally:
        release.atomic(manifest, old)
    target = folder / "source" / ALIAS
    contents = target.read_bytes()
    try:
        target.chmod(0o600)
        target.write_bytes(contents + b"\n")
        did_not_change("content mismatch", lambda: manager.apply(folder), "source digest")
    finally:
        target.write_bytes(contents)
        target.chmod(0o400)
    with patch.object(release, "memory_free", return_value=1):
        did_not_change("low memory", lambda: release.gate(ROOT, ROOT / "releases/B/source", ref, "staging"), "RAM")
    with manager.transaction("test-lock"):
        did_not_change("competing recovery", lambda: release.Manager(ROOT).recover(), "another update")
    # Kill an actual sandboxed child just after launch, before it can become healthy.
    with patch.object(release, "HEALTH_TIMEOUT", 0.01):
        did_not_change("timeout", lambda: manager.recover(), "sandbox timeout")
    # A failed fsync/rename must keep the old reference and clean its temporary file.
    with patch.object(release.os, "replace", side_effect=OSError):
        did_not_change("interrupted pointer write", lambda: release.atomic(ROOT / "active.json", b"x"))
    assert not list(ROOT.glob(".pending-*"))
    # Simulate loss of power after a trial rename. Do not launch the trial.
    backup = manager.backup.read_bytes()
    release.atomic(manager.backup, saved)
    release.atomic(manager.pointer, release.dump({"current": stable["previous"], "previous": ref, "trial": True}))
    assert manager.select() == ref
    assert audit(ROOT, "select").get("recovered_interruption") is True and state() == stable
    release.atomic(manager.backup, backup)
    print("INTERRUPTED promotion -> selected B from known-good state")
    assert all(path.stem.endswith(release.sha(path.read_bytes())) for path in expected_log.glob("*.json"))
    display(ROOT, "B")
    unchanged()


def fork_install(mode):
    """Branch the exact validated B checkpoint for independent recovery exercises."""
    root = ROOT.parent / mode
    root.mkdir(mode=0o700)
    for filename in ("launch-jarvis", "recover-jarvis", "active.json", "known-good.json",
                     "profile-before.json", "bolam_release.py", "reviewed.json"):
        shutil.copy2(ROOT / filename, root / filename)
    (root / "jarvis").mkdir()
    (root / "jarvis/.venv").symlink_to("/opt/venv", target_is_directory=True)
    shutil.copytree(ROOT / "profile", root / "profile")
    (root / "releases").mkdir()
    for build in ("baseline", "B"):
        shutil.copytree(ROOT / "releases" / build, root / "releases" / build)
    assert state(root) == state()
    return root


def rollback(mode):
    root = fork_install(mode)
    display(root, "B")
    ref = state(root)["current"]
    source = root / "releases/B/source"
    env = dict(os.environ, BOLAM_BUILD_ID="B", BOLAM_BUILD_SHA=ref["sha256"], HOME="/tmp/qa-home",
               JARVIS_PROFILE_DIR="/tmp/qa-home/profile", JARVIS_DATA_DIR="/tmp/qa-home/profile",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    if mode in ("typed", "spoken"):
        result = command(PYTHON, "-EB", "-m", "pytest", "-p", "no:cacheprovider",
                         "--disable-warnings", "--tb=short", "-qs",
                         HERE / "jarvis/archive_tests/rollback_native.py", cwd=source, env=env, timeout=110)
        assert f"REAL_HANDLER {mode} B -> baseline" in result and "1 passed" in result
        print(result[-250:].strip(), flush=True)
    elif mode == "recovery":
        # The running version cannot start. An independent launcher must be
        # able to restore A without importing or attempting its broken main.
        (source / "main.py").chmod(0o600)
        (source / "main.py").write_text("raise SystemExit(99)\n")
        command(root / "recover-jarvis", cwd=root)
        assert state(root)["current"]["id"] == "baseline"
        command(root / "recover-jarvis", cwd=root)
        print("INDEPENDENT recovery retained baseline twice", flush=True)
    row = audit(root, "recover")
    assert row["status"] == "ok"
    display(root, "baseline")
    assert state(root)["previous"] is None
    unchanged(root)
    assert state()["current"] == ref


def check_inputs():
    display(ROOT, "B")
    ref = state()["current"]
    source = ROOT / "releases/B/source"
    result = command(PYTHON, "-EB", "-m", "pytest", "-p", "no:cacheprovider", "--disable-warnings",
                     "--tb=short", "-qs", "tests/test_bolam_inputs.py", cwd=source,
                     env=dict(os.environ, BOLAM_BUILD_ID=ref["id"], BOLAM_BUILD_SHA=ref["sha256"],
                              PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"))
    assert "7 passed" in result and "Installed command build B" in result
    print(result[-1400:], flush=True)
    unchanged()


if __name__ == "__main__":
    os.umask(0o077)
    if ROOT != Path.cwd() or not release.capped() or PYTHON != Path(sys.executable):
        raise SystemExit("Use the disposable QA launcher.")
    for mode in sys.argv[1:]:
        if mode == "seed":
            seed()
        elif mode in ("B", "C", "D"):
            apply(mode)
        elif mode in ("typed", "spoken", "recovery"):
            rollback(mode)
        elif mode == "errors":
            errors()
        elif mode == "inputs":
            check_inputs()
        elif mode == "retryB":
            apply("B", reuse=True)
        else:
            raise SystemExit("Unknown QA step")
