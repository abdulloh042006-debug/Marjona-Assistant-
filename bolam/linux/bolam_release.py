"""Linux source releases. The trusted launcher and recovery live outside the builds.

Run with the installation's Python in isolated mode. No downloads, credentials,
archives, Git hooks or code from an unapproved source are involved in promotion.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import resource
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from xml.etree import ElementTree

BASE_REVISION = "a4d4c233a036d607a164e8eee0f9a4e95352ad40"
BASE_SOURCE_SHA = "4043b61058a954a54ee871aeb039f8719b578b669b3a37bc362672cfe9238175"
PROTECTED_SHA = "5c85a4f6012b0a9f77cac7f0c4c287fd416e0a7bd118e678f4094556619ecb41"
ARCHIVE_SHA = "190f8bc2b6740e073a118208811d7ad77c6c55da7d6258aa5105a07ccb73409d"
INDEXES = ("jarvis-integration/JARVIS-AI-REGISTRY.json", "jarvis-integration/REGISTRY-SHA256.txt",
           "universal-skills/ALL-SKILL-INDEX.csv", "universal-skills/CURATED-UNIVERSAL-SKILLS.csv",
           "source-archives-index.csv")
# Other changes, including permissions, sensors, tests, runtime and launcher,
# require a separately reviewed baseline. The whitelist alone grants no trust.
UPDATABLE = frozenset({"ai_archive/lookup.py", "ai_archive/panel.py", "locales/ui/en.json",
                        "locales/ui/uz.json", "locales/ui/ru.json"})
MIB = 1 << 20
MAX_FILES = 1500
MAX_MEMORY = 640 * MIB
HEALTH_TIMEOUT = 45
TEST_TIMEOUT = 180
TESTS = (
    "ai_archive", "bolam_inputs", "camera_alias", "standing_vision", "local_eyes",
    "local_eyes_gateway", "tool_policy", "screen_live", "camera_users", "tool_gateway",
    "camera_settings", "settings_components", "ui_facade", "voice_audio_page",
    "provider_registry_safety", "offline_provider_routing", "local_models", "approval_policy",
    "trust", "cursor_assistant_ui", "cursor_assistant_settings", "presence", "presence_action",
    "presence_config", "presence_resources", "update_service", "connected_apps_telegram_personal",
)
EXPECTED = {"passed": 409, "skips": ["Windows events", "requires opt-in local archive"]}
# 6 desktop + 7 inputs + 89 vision + 269 policy + 38 presence/update/Telegram.


class GateError(Exception):
    """Fixed diagnostic suitable for an owner-only audit record."""


def need(ok, reason):
    if not ok:
        raise GateError(reason)


def dump(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii") + b"\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def plain(path, limit=256 * 1024):
    fd = os.open(path, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, "unsafe file")
        raw = handle.read(limit + 1)
        need(len(raw) == info.st_size, "changed during read")
    return raw


def private(folder):
    info = folder.lstat()
    need(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
         and not info.st_mode & 0o022, "unsafe installation directory")


def sync_dir(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, payload, *, immutable=False):
    """Write a complete sibling before the rename, including the directory sync."""
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            if immutable:
                os.fchmod(stream.fileno(), 0o400)
            os.fsync(stream.fileno())
        if immutable:
            os.link(filename, path)
        else:
            os.replace(filename, path)
        sync_dir(path.parent)
    finally:
        Path(filename).unlink(missing_ok=True)


def build_id(value):
    need(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value),
         "invalid build identifier")
    return value


def checked_ref(ref):
    need(isinstance(ref, dict) and set(ref) == {"id", "sha256"}
         and isinstance(ref["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", ref["sha256"]),
         "bad version pointer")
    build_id(ref["id"])
    return ref


def inventory(source, *, checkout=False):
    """Bind a complete tree, never follow file or directory symlinks.

    During initial packaging ignore only Git, the separate runtime, upstream
    local patch backups and caches. All release runs reject unexpected files.
    """
    files = {}
    total = 0
    private(source)
    for top, dirs, entries in os.walk(source, onerror=lambda _: need(False, "unreadable source")):
        base = Path(top)
        if checkout:
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in dirs:
            private(base / name)
        for name in entries:
            if checkout and (name.startswith(".") or ".pre-" in name or name.endswith(".pyc")):
                continue
            path = base / name
            rel = path.relative_to(source).as_posix()
            need(len(files) < MAX_FILES and re.fullmatch(r"[A-Za-z0-9_+./-]{1,320}", rel),
                 "unrecognized source entry")
            info = path.lstat()
            need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size < 24 * MIB,
                 "unsafe source entry")
            total += info.st_size
            need(total <= 90 * MIB, "oversized source tree")
            files[rel] = sha(path.read_bytes()) if info.st_size else sha(b"")
    need("main.py" in files and "core/presence.py" in files, "incomplete source")
    return files


def describe(name, files):
    return {"schema": 1, "id": build_id(name), "upstream": BASE_REVISION,
            "source_sha256": sha(dump(files)), "files": files,
            "tests": list(TESTS), "expected": EXPECTED, "archive": ARCHIVE_SHA}


def reference(manifest):
    return {"id": manifest["id"], "sha256": sha(dump(manifest))}


def verify(folder, ref):
    checked_ref(ref)
    private(folder)
    manifest = plain(folder / "manifest.json")
    need(sha(manifest) == ref["sha256"], "manifest digest mismatch")
    expected = describe(ref["id"], inventory(folder / "source"))
    need(dump(expected) == manifest, "source digest mismatch")
    return expected


def materialize(source, dest, manifest):
    """Fresh package only. Never overlay a previous build or copy any profile."""
    dest.mkdir(mode=0o700)
    tree = dest / "source"
    tree.mkdir(mode=0o700)
    folders = {tree}
    for name, digest in manifest["files"].items():
        path = tree / name
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        folders.update(p for p in path.parents if tree in p.parents)
        incoming = source / name
        raw = plain(incoming, 24 * MIB) if digest != sha(b"") else b""
        need(sha(raw) == digest, "package changed while staging")
        with path.open("xb") as stream:
            stream.write(raw)
            os.fchmod(stream.fileno(), 0o400)
            os.fsync(stream.fileno())
    for folder in sorted(folders, key=lambda p: -len(p.parts)):
        folder.chmod(0o500)
        sync_dir(folder)
    atomic(dest / "manifest.json", dump(manifest), immutable=True)
    sync_dir(dest)
    sync_dir(dest.parent)
    verify(dest, reference(manifest))


def memory_free():
    try:
        lines = Path("/proc/meminfo").read_text().splitlines()
        return next(int(line.split()[1]) // 1024 for line in lines if line.startswith("MemAvailable:"))
    except (OSError, ValueError, IndexError, StopIteration):
        return 0


def capped():
    """An existing parent/scope can already impose the required aggregate limits."""
    try:
        group = next(line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines()
                     if line.startswith("0::"))
        base = Path("/sys/fs/cgroup") / group.lstrip("/")
        memory = int((base / "memory.max").read_text())
        swap = int((base / "memory.swap.max").read_text())
        quota, period = map(int, (base / "cpu.max").read_text().split())
        return 0 < memory <= MAX_MEMORY and swap == 0 and 0 < quota <= period
    except (OSError, ValueError, IndexError, StopIteration):
        return False

def inside(phase):
    """Run in a new network, PID, mount and IPC namespace, with a synthetic HOME."""
    need(os.getenv("BOLAM_SANDBOX") == "1" and Path.cwd() == Path("/app")
         and Path.home() == Path("/tmp/home") and capped(), "limits or namespace unavailable")
    result = {"phase": phase, "ok": False}
    started = time.monotonic()
    if phase == "regression":
        command = [sys.executable, "-EB", "-m", "pytest", "-p", "no:cacheprovider", "-q",
                   "--disable-warnings", "--tb=no", "--junitxml=/tmp/check.xml"]
        command.extend(f"tests/test_{test}.py" for test in TESTS)
        rc = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        if Path("/tmp/check.xml").exists():
            report = ElementTree.parse("/tmp/check.xml")
            cases = report.findall(".//testcase")
            failed = [case for case in cases
                      if case.find("failure") is not None or case.find("error") is not None]
            skips = sorted(elem.get("message", "") for elem in report.findall(".//skipped"))
            counts = {"passed": len(cases) - len(skips) - len(failed), "skips": skips}
            result["failed"] = [re.sub("[^a-zA-Z0-9_.-]", "", case.get("name", "").split("[")[0])[:90]
                                for case in failed[:10]]
            result["tests"] = {"passed": counts["passed"], "skip_count": len(skips)}
            result["ok"] = rc == 0 and not failed and counts == EXPECTED
    else:
        proc = subprocess.run([sys.executable, "-EB", "main.py", "--smoke-test"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        answers = [line[12:] for line in proc.stdout.splitlines() if line.startswith(b"BOLAM_READY ")]
        if proc.returncode == 0 and len(answers) == 1:
            info = json.loads(answers[0])
            if info == {"build": os.environ["BOLAM_BUILD_ID"], "sha256": os.environ["BOLAM_BUILD_SHA"],
                        "registry": ARCHIVE_SHA, "voice": "Aoede", "mode": "offline",
                        "camera": "fixture grant preserved", "mic": "not opened", "ui": "offscreen"}:
                result.update(ok=True, readiness=info)
        result["exit"] = proc.returncode
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    result["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(json.dumps(result), flush=True)


def gate(root, source, ref, phase, *, timeout=None):
    """Fail closed when containment or local archive metadata is unavailable."""
    need(memory_free() >= 1024, "insufficient available RAM")
    timeout = timeout or (TEST_TIMEOUT if phase == "regression" else HEALTH_TIMEOUT)
    archive = Path(os.getenv("JARVIS_AI_ARCHIVE_ROOT", Path.home() / "Downloads/Free-AI-Research-20270101"))
    need(archive.is_absolute() and ".." not in archive.parts
         and "teledrive" not in (part.casefold() for part in archive.parts), "need a local registry")
    for row in Path("/proc/self/mountinfo").read_text().splitlines():
        fields, _, tail = row.partition(" - ")
        fs = tail.split()[0]
        mount = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields.split()[4]))
        if fs.startswith("fuse") or fs in {"nfs", "nfs4", "cifs", "smb3", "9p", "ceph", "autofs"}:
            need(not archive.is_relative_to(mount) and not mount.is_relative_to(archive),
                 "mounted registry unavailable")
    cmd = []
    if not capped():
        cmd += ["/usr/bin/systemd-run", "--user", "--quiet", "--wait", "--pipe", "--collect",
                "-p", "MemoryMax=640M", "-p", "MemoryHigh=480M", "-p", "MemorySwapMax=0",
                "-p", "CPUQuota=85%", "-p", "LimitCORE=0", "-p", f"RuntimeMaxSec={timeout}"]
    cmd += ["/usr/bin/bwrap", "--unshare-user", "--unshare-ipc", "--unshare-pid",
            "--unshare-net", "--unshare-uts", "--new-session", "--die-with-parent",
            "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--dir", "/tmp/home",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--clearenv"]
    for path in ("/usr", "/etc/fonts", "/etc/ssl/certs", "/etc/ld.so.cache", "/sys/fs/cgroup"):
        cmd += ["--ro-bind", path, path]
    for name in INDEXES:
        src = archive / name
        need(src.resolve(strict=True) == src and src.is_file() and 0 < src.stat().st_size <= 2*MIB,
             "unsafe archive metadata")
        cmd += ["--ro-bind", str(src), "/archive/" + name]
    if phase == "regression" and not Path("/usr/bin/tesseract").is_file():
        ocr = Path(os.getenv("JARVIS_VISION_ROOT", Path.home() / ".local/share/jarvis-vision-eyes")) / "ocr"
        need(ocr.resolve(strict=True) == ocr, "local OCR directory unavailable")
        files = {}
        for entry in ocr.rglob("*"):
            name = entry.relative_to(ocr).as_posix()
            need(len(files) < 128, "unexpected OCR tree")
            if entry.is_symlink():
                # A pinned documentation link can be dangling. No link may point outside the tree.
                need(entry.resolve(strict=False).is_relative_to(ocr), "unexpected OCR link")
                files[name] = "link:" + str(entry.readlink())
            elif entry.is_file():
                need(entry.stat().st_size <= 24 * MIB, "unexpected OCR file")
                files[name] = sha(entry.read_bytes())
        need(sha(dump(files)) == "280dc1510f6d195b2be1a692efdc71dc94b520fc4eca0c8c4b5bb2d8e7ec7d6d",
             "unreviewed OCR installation")
        cmd += ["--ro-bind", str(ocr), "/eyes/ocr", "--setenv", "JARVIS_VISION_ROOT", "/eyes"]
    # Verified offline blank-face regression runtime. No home, camera,
    # network, SmolVLM weights or permission relaxation.
    if phase == "regression":
        vision = Path(os.getenv("JARVIS_VISION_ROOT", Path.home() / ".local/share/jarvis-vision-eyes"))
        face = vision / "face-env"
        model = vision / "models/face_landmarker.task"
        need(face.is_absolute() and face.resolve(strict=True) == face and face.is_dir(),
             "local face runtime unavailable")
        need(model.resolve(strict=True) == model and model.is_file() and model.stat().st_size == 3758596
             and sha(model.read_bytes()) == "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
             "unreviewed face model")
        face_files = {}
        face_bytes = 0
        expected_links = {"lib64": "lib", "bin/python3": "/usr/bin/python3",
                          "bin/python3.12": "python3", "bin/python": "python3"}
        for item in sorted(face.rglob("*")):
            name = item.relative_to(face).as_posix()
            need(len(face_files) < 7000, "unexpected face runtime tree")
            if item.is_symlink():
                need(expected_links.get(name) == str(item.readlink()), "unexpected face runtime link")
                face_files[name] = "link:" + str(item.readlink())
            elif item.is_file():
                n = item.stat().st_size
                face_bytes += n
                need(n <= 128*MIB and face_bytes <= 650*MIB, "unexpected face runtime size")
                with item.open("rb") as handle:
                    face_files[name] = hashlib.file_digest(handle, "sha256").hexdigest()
            else:
                need(item.is_dir(), "unexpected face runtime entry")
        need(sha(dump(face_files)) == "505e4776316608c0b3522cee4bad98dd714b109a5f9854d8cfd4aafe12e5d8c7", "unreviewed face runtime")
        cmd += ["--ro-bind", str(face), "/eyes/face-env", "--ro-bind", str(model),
                "/eyes/models/face_landmarker.task", "--setenv", "JARVIS_VISION_ROOT", "/eyes"]
    runtime = root / "jarvis/.venv"
    cmd += ["--ro-bind", str(runtime), "/opt/venv", "--ro-bind", str(source), "/app",
            "--ro-bind", str(root / "bolam_release.py"), "/gate.py", "--chdir", "/app"]
    env = {
        "HOME": "/tmp/home", "USER": "qa", "LOGNAME": "qa", "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8", "DEBUG": "false", "QT_QPA_PLATFORM": "offscreen",
        "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "JARVIS_PROFILE_DIR": "/tmp/home/profile", "JARVIS_DATA_DIR": "/tmp/home/profile",
        "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": "", "BOLAM_SANDBOX": "1",
        "BOLAM_BUILD_ID": ref["id"], "BOLAM_BUILD_SHA": ref["sha256"], "BOLAM_PHASE": phase,
    }
    for name, value in env.items():
        cmd.extend(["--setenv", name, value])
    cmd.extend(["/opt/venv/bin/python", "-IB", "/gate.py", "_gate", phase])
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, timeout=timeout, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        raise GateError("sandbox timeout") from None
    need(proc.returncode == 0 and len(proc.stdout) <= 4096, "sandbox unavailable or terminated")
    result = json.loads(proc.stdout)
    need(isinstance(result, dict) and result.get("phase") == phase, "unexpected health report")
    result["wall_ms"] = round((time.monotonic() - start) * 1000)
    return result


def changed(before, after):
    return {path: {"before": before.get(path), "after": after.get(path)}
            for path in sorted(set(before) | set(after)) if before.get(path) != after.get(path)}

class Manager:
    def __init__(self, root):
        self.root = Path(root).absolute()
        private(self.root)
        self.releases = self.root / "releases"
        self.history = self.root / "release-logs"
        self.pointer = self.root / "active.json"
        self.backup = self.root / "known-good.json"
        for folder in (self.releases, self.history):
            folder.mkdir(mode=0o700, exist_ok=True)
            private(folder)
        self.record = {}

    def _write(self, state):
        atomic(self.pointer, dump(state))
        self.record["after"] = state["current"]

    @contextlib.contextmanager
    def transaction(self, name):
        lock = os.open(self.root / "releases.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise GateError("another update or recovery is running") from None
            start = time.monotonic()
            self.record = {"operation": name, "time_ns": time.time_ns(), "checks": [],
                           "memory_max_mib": 640, "swap_mib": 0, "status": "failed"}
            try:
                yield
                self.record["status"] = "ok"
            except GateError as exc:
                self.record["error"] = str(exc)
                raise
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                self.record["error"] = type(exc).__name__
                raise GateError("invalid release data or filesystem error") from None
            finally:
                self.record["wall_ms"] = round((time.monotonic() - start) * 1000)
                if "after" not in self.record:
                    self.record["after"] = self.record.get("before")
                data = dump(self.record)
                logfile = self.history / f"{self.record['time_ns']}-{sha(data)}.json"
                atomic(logfile, data, immutable=True)
                print("BOLAM_AUDIT", logfile.name, flush=True)
        finally:
            os.close(lock)

    def _manifest(self, ref):
        return verify(self.releases / checked_ref(ref)["id"], ref)

    def _check(self, ref, phase):
        self._manifest(ref)
        entry = {"phase": phase, "build": ref, "ok": False}
        self.record["checks"].append(entry)
        result = gate(self.root, self.releases / ref["id"] / "source", ref, phase)
        entry.update(result)
        need(result["ok"] is True, phase + " failed")
        self._manifest(ref)

    def _load(self, path):
        state = json.loads(plain(path))
        need(set(state) == {"current", "previous", "trial"} and type(state["trial"]) is bool,
             "invalid release state")
        checked_ref(state["current"])
        if state["previous"] is not None:
            checked_ref(state["previous"])
            need(state["current"]["id"] != state["previous"]["id"], "invalid backup")
        return state

    def _state(self):
        try:
            state = self._load(self.pointer)
            if not state["trial"]:
                self.record["before"] = state["current"]
                return state
        except (OSError, TypeError, ValueError, KeyError, GateError, RecursionError):
            pass
        # No launcher can run a build that crashed mid-promotion.
        old = self._load(self.backup)
        need(not old["trial"], "no stable checkpoint")
        self._manifest(old["current"])
        self._write(old)
        self.record["recovered_interruption"] = True
        self.record["before"] = old["current"]
        return old

    def _stage(self, source, manifest):
        ref = reference(manifest)
        dest = self.releases / ref["id"]
        if dest.exists():
            verify(dest, ref)  # Same bytes only. Never replace a build ID.
        else:
            tmp = self.releases / (".staging-" + uuid.uuid4().hex)
            materialize(source, tmp, manifest)
            os.rename(tmp, dest)
            sync_dir(self.releases)
        return ref

    def initialize(self, source):
        """Enroll the pinned, clean installation before the first user launch."""
        with self.transaction("initialize"):
            need(not self.pointer.exists() and not self.backup.exists(), "already initialized")
            manifest = describe("baseline", inventory(source, checkout=True))
            need(manifest["source_sha256"] == BASE_SOURCE_SHA, "unreviewed installation")
            ref = self._stage(source, manifest)
            state = {"current": ref, "previous": None, "trial": False}
            self._check(ref, "initial")
            atomic(self.backup, dump(state))
            self._write(state)
            return ref

    def apply(self, package):
        with self.transaction("apply"):
            old = self._state()
            base = self._manifest(old["current"])
            # Trust comes only from the independently provisioned local policy.
            # No manifest, archive, URL or caller-supplied checksum grants it.
            raw = plain(package / "manifest.json")
            ident = build_id(json.loads(raw)["id"])
            ref = {"id": ident, "sha256": sha(raw)}
            self.record["candidate"] = ref
            approvals = self.root / "reviewed.json"
            private(package)
            info = approvals.lstat()
            need(info.st_uid == os.getuid() and not info.st_mode & 0o022, "unsafe review policy")
            approved = json.loads(plain(approvals, 16384))
            need(approved.get(ident) == ref["sha256"], "unreviewed manifest")
            manifest = verify(package, ref)
            if ref == old["current"]:
                return ref
            diff = changed(base["files"], manifest["files"])
            self.record["changed"] = diff
            need(diff and diff.keys() <= UPDATABLE and base["files"].keys() == manifest["files"].keys(),
                 "change outside reviewed update scope")
            need(memory_free() >= 1024, "insufficient available RAM")
            self._stage(package / "source", manifest)
            self._check(ref, "regression")
            self._check(ref, "staging")
            self._manifest(old["current"])
            # The lock excludes runs, updates and recovery until post-switch
            # health succeeds. On crash the next launcher restores this state.
            atomic(self.backup, dump(old))
            try:
                trial = {"current": ref, "previous": old["current"], "trial": True}
                self._write(trial)
                self.record["promoted"] = ref
                active = self._load(self.pointer)["current"]
                need(active == ref, "promotion verification failed")
                self._check(active, "post")
                self._write(dict(trial, trial=False))
            except BaseException:
                self._write(old)
                self.record["automatic_rollback"] = True
                self._check(old["current"], "recovered")
                raise
            return ref

    def _restore(self, state):
        prior = state["previous"]
        if not prior:
            self._manifest(state["current"])
            return state["current"], False
        self._check(prior, "recovery")
        stable = {"current": prior, "previous": None, "trial": False}
        # A later corrupt pointer must not resurrect the rejected version.
        atomic(self.backup, dump(stable))
        self._write(stable)
        return prior, True

    def recover(self, from_id=None):
        with self.transaction("recover"):
            state = self._state()
            if from_id is not None:
                need(state["current"]["id"] == build_id(from_id), "stale recovery request")
            return self._restore(state)

    def select(self):
        with self.transaction("select"):
            state = self._state()
            ref = state["current"]
            try:
                self._manifest(ref)
            except (GateError, OSError, ValueError):
                need(state["previous"], "active build damaged and no stable backup")
                self.record["automatic_rollback"] = True
                ref, _ = self._restore(state)
            return ref

    def run(self, *, smoke=False, owner_profile=False):
        profile = self.root / "profile"
        if owner_profile:
            # Only an explicitly selected existing launcher may opt into its
            # own fixed profile. Never inherit another path from the caller.
            profile = Path.home() / ".local/share/JARVIS"
            need(os.getenv("JARVIS_PROFILE_DIR") == str(profile)
                 and os.getenv("JARVIS_DATA_DIR", str(profile)) == str(profile)
                 and profile.resolve(strict=True) == profile and profile.is_dir()
                 and profile.stat().st_uid == os.getuid(), "owner profile unavailable")
        for attempt in range(2):
            ref = self.select()
            tree = self.releases / ref["id"] / "source"
            print("BOLAM_BUILD", ref["id"], ref["sha256"], flush=True)
            env = dict(os.environ, DEBUG="false", JARVIS_PROFILE_DIR=str(profile),
                       JARVIS_DATA_DIR=str(profile), BOLAM_BUILD_ID=ref["id"],
                       BOLAM_BUILD_SHA=ref["sha256"])
            start = time.monotonic()
            code = subprocess.run([sys.executable, "-EB", "main.py"] + (["--smoke-test"] if smoke else []),
                                  cwd=tree, env=env).returncode
            if not attempt and code == 74 and self.select() != ref:
                continue  # normal close after an explicit local rollback
            if not attempt and 0 < code < 74 and time.monotonic() - start < HEALTH_TIMEOUT:
                _, restored = self.recover(ref["id"])
                if restored:
                    continue
            return code
        return 1


def package(source, dest, name):
    """Prepare a local package for separate review. Packaging never grants trust."""
    base = inventory(source, checkout=True)
    protected = {k: ("approved separately" if k in UPDATABLE else v) for k, v in base.items()}
    need(sha(dump(protected)) == PROTECTED_SHA, "unexpected or private package contents")
    manifest = describe(name, base)
    materialize(source, dest, manifest)
    return reference(manifest)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("initialize")
    launch = modes.add_parser("run")
    launch.add_argument("--smoke-test", action="store_true")
    launch.add_argument("--owner-profile", action="store_true")
    modes.add_parser("recover").add_argument("--from-id")
    modes.add_parser("apply").add_argument("package", type=Path)
    export = modes.add_parser("package")
    export.add_argument("source", type=Path)
    export.add_argument("destination", type=Path)
    export.add_argument("id")
    modes.add_parser("_gate").add_argument("phase", choices=[
        "initial", "regression", "staging", "post", "recovery", "recovered"])
    args = parser.parse_args()
    if args.mode == "_gate":
        inside(args.phase)
        return 0
    if args.mode == "package":
        print(json.dumps(package(args.source, args.destination, args.id)))
        return 0
    manager = Manager(Path(__file__).resolve().parent)
    if args.mode == "initialize":
        ref = manager.initialize(manager.root / "jarvis")
    elif args.mode == "apply":
        ref = manager.apply(args.package.absolute())
    elif args.mode == "recover":
        ref, restored = manager.recover(args.from_id)
        if not restored and args.from_id:
            return 4
    else:
        return manager.run(smoke=args.smoke_test, owner_profile=args.owner_profile)
    print("BOLAM_BUILD", ref["id"], ref["sha256"], flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except GateError as exc:
        print("Release stopped:", exc, file=sys.stderr)
        raise SystemExit(1)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print("Release stopped:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
