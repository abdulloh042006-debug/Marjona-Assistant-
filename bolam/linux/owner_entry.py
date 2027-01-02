"""Entry adapter for the stock Linux launcher, staged only after separate review.

The installer never writes this file to a running checkout. The offline QA
mounts it over the launcher's main.py in its own private filesystem namespace.
"""
import os
from pathlib import Path
import sys


def main():
    home = Path.home()
    launch = home / ".local/share/bolam-1.1.1/launch-jarvis"
    if (os.getenv("JARVIS_PROFILE_DIR") != str(home / ".local/share/JARVIS")
            or Path.cwd() != home / ".local/share/bolam-candidate/jarvis-src"
            or launch.resolve(strict=True) != launch or launch.stat().st_uid != os.getuid()
            or launch.stat().st_mode & 0o022):
        raise SystemExit("Unexpected launcher, install or profile")
    os.execv(launch, [str(launch), "--owner-profile", *sys.argv[1:]])


if __name__ == "__main__":
    main()
