"""Exercise the actual Bolam source installer in a disposable, offline JARVIS clone."""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

BASE = Path(__file__).resolve().parent
PIN = "a4d4c233a036d607a164e8eee0f9a4e95352ad40"
VISION = ("camera_alias", "standing_vision", "local_eyes", "local_eyes_gateway",
          "tool_policy", "screen_live", "camera_users")
EXTRA = ("tool_gateway", "camera_settings", "settings_components", "ui_facade", "voice_audio_page",
         "provider_registry_safety", "offline_provider_routing", "local_models", "approval_policy",
         "trust", "cursor_assistant_ui", "cursor_assistant_settings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="local Git checkout containing the pinned JARVIS commit")
    parser.add_argument("--vision-root", type=Path, default=Path.home()/".local/share/jarvis-vision-eyes")
    parser.add_argument("--demo-archive", type=Path,
                        help="Opt into one real MiniLM run, a read-only text review and a code checksum")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    if not (source / ".git").exists() or sys.platform != "linux":
        parser.error("Use a local JARVIS Git checkout and Linux.")
    os.nice(12)
    with tempfile.TemporaryDirectory(prefix="bolam-source-qa-") as tmp:
        work = Path(tmp)
        target, home, runtime = work/"jarvis", work/"home", work/"runtime"
        home.mkdir(mode=0o700)
        runtime.mkdir(mode=0o700)
        env = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", USER="qa", LOGNAME="qa", HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                   DEBUG="false", JARVIS_PROFILE_DIR=str(home/"profile"), QT_QPA_PLATFORM="offscreen",
                   JARVIS_VISION_ROOT=str(args.vision_root.absolute()), PYTHONDONTWRITEBYTECODE="1",
                   OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1",
                   TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1", GIT_TERMINAL_PROMPT="0",
                   GIT_ALLOW_PROTOCOL="file", CUDA_VISIBLE_DEVICES="")

        def run(*cmd, cwd=target, timeout=90, expect=0):
            result = subprocess.run(cmd, cwd=cwd, env=env, timeout=timeout, check=False)
            if result.returncode != expect:
                raise SystemExit(f"Stage failed ({result.returncode}). No installation was activated.")

        def suite(name, tests, required=None, allowed_skips=()):
            report = work/(name+".xml")
            print(f"\n{name}", flush=True)
            run(sys.executable, "-B", "-m", "pytest", "-q", "-rs", *(["-s"] if name in ("desktop", "input") else []),
                "--tb=short", "--disable-warnings", f"--junitxml={report}",
                *(f"tests/test_{test}.py" for test in tests), timeout=180)
            xml = ElementTree.parse(report)
            failed = xml.findall(".//failure") + xml.findall(".//error")
            skipped = xml.findall(".//skipped")
            count = len(xml.findall(".//testcase")) - len(skipped)
            if (failed or (required is not None and count != required)
                    or any(skip.get("message") not in allowed_skips for skip in skipped)):
                raise SystemExit(f"{name} incomplete. Review the log. No installation was activated.")
            print(f"{name} passed {count}, skipped {len(skipped)}", flush=True)

        print("Offline source stage", PIN, flush=True)
        run("git", "clone", "--local", "--no-hardlinks", "--quiet", "--no-checkout",
            str(source), str(target), cwd=work)
        run("git", "checkout", "--detach", PIN)
        run("git", "remote", "remove", "origin")
        run("bash", BASE/"prepare-jarvis.sh", target)
        installed = target/"ai_archive"
        for path in sorted(installed.glob("*.py")):
            if path.read_bytes() != (BASE/"jarvis/ai_archive"/path.name).read_bytes():
                raise SystemExit("Staged source mismatch.")
            print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name, flush=True)
        # A second pass must refuse the existing copy and leave it byte-identical.
        window = target/"gui/app/main_window.py"
        initial = window.read_bytes()
        run("bash", BASE/"prepare-jarvis.sh", target, expect=1)
        if window.read_bytes() != initial:
            raise SystemExit("A rejected stage modified the installer target.")
        # Exercise optional inference in a fresh group before other test suites
        # accumulate page cache. Its host and cgroup checks stay unchanged.
        if args.demo_archive:
            env["BOLAM_TEST_ARCHIVE"] = str(args.demo_archive.absolute())
        suite("desktop", ["ai_archive"], required=7 if args.demo_archive else 6,
              allowed_skips=() if args.demo_archive else ("requires opt-in local archive",))
        env.pop("BOLAM_TEST_ARCHIVE", None)
        env["BOLAM_BUILD_ID"] = "prepared-" + PIN[:10]
        suite("input", ["bolam_inputs"], required=7)
        run(sys.executable, "-B", "main.py", "--smoke-test")
        run(sys.executable, "-B", "-m", "unittest", "discover", "-s", "archive_tests",
            "-p", "test_*.py", "-q", cwd=BASE/"jarvis")
        suite("vision", VISION, required=89)
        suite("settings-and-policy", EXTRA, required=269, allowed_skips=("Windows events",))
        suite("presence-and-baseline", ("presence", "presence_action", "presence_config",
                                       "presence_resources", "update_service", "connected_apps_telegram_personal"),
              required=38)
    print("Offline staging passed. Temporary copy removed. No activation, switch or deployment.")


if __name__ == "__main__":
    main()
