#!/usr/bin/env bash
# Stable launch and recovery entry points for the new isolated installation.
set -euo pipefail
umask 077
src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${1:?Supply a fresh Bolam installation}" && pwd)"
cd "$root"
for file in active.json known-good.json launch-jarvis recover-jarvis bolam_release.py; do
    if [[ -e "$file" || -L "$file" ]]; then
        echo "Existing installation retained. Use its apply or recovery command." >&2
        exit 1
    fi
done
install -m 500 "$src/linux/bolam_release.py" "$root/bolam_release.py"
"$root/jarvis/.venv/bin/python" -IB "$root/bolam_release.py" initialize
cat > "$root/launch-jarvis" <<'SH'
#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "$root/jarvis/.venv/bin/python" -IB "$root/bolam_release.py" run "$@"
SH
cat > "$root/recover-jarvis" <<'SH'
#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "$root/jarvis/.venv/bin/python" -IB "$root/bolam_release.py" recover
SH
chmod 700 "$root/launch-jarvis" "$root/recover-jarvis"
"$root/launch-jarvis" --smoke-test
