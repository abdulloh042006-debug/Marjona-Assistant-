#!/usr/bin/env bash
# Source-only phase, shared by the clean installer and the offline test harness.
set -euo pipefail
src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${1:?Pass a clean JARVIS v2.0.4 checkout}"
if [[ -n "$(git status --porcelain)" || -e ai_archive ]]; then
    echo "Existing work retained. Supply a fresh, clean JARVIS checkout." >&2
    exit 1
fi
if [[ "$(git rev-parse HEAD)" != a4d4c233a036d607a164e8eee0f9a4e95352ad40 ]]; then
    echo "Unsupported upstream revision." >&2
    exit 1
fi
git apply --check "$src/jarvis/bolam.patch" "$src/jarvis/presence-x11-leak.patch"
git apply "$src/jarvis/bolam.patch" "$src/jarvis/presence-x11-leak.patch"
echo '4a72080b11e4e4966d6e09e20af7fe2db367bbca49f15a9e2918d2d7622fae72  core/presence.py' | sha256sum -c -
install -m 644 "$src/jarvis/archive_tests/presence.py" tests/test_presence_resources.py
python3 "$src/jarvis/vision/install_vision.py" "$PWD"
install -m 644 "$src/jarvis/bolam_pet.py" plugins/bolam_pet.py
install -m 644 "$src/jarvis/tts_gapiring.py" providers/tts_gapiring.py
install -m 644 "$src/linux/gapiring_local.py" providers/gapiring_local.py
mkdir -p providers/gapiring_runtime
cp "$src/jarvis/gapiring_runtime/"{pocket_onnx.py,LICENSE} providers/gapiring_runtime/
python3 - <<'PY'
from pathlib import Path
p=Path('providers/registry.py')
s=p.read_text()
assert '"tts_elevenlabs"),' in s
p.write_text(s.replace('"tts_elevenlabs"),','"tts_elevenlabs", "tts_gapiring"),',1))
PY
python3 "$src/jarvis/install_archive.py" "$PWD"
python3 -B "$src/jarvis/install_local.py" "$PWD"
install -m 644 "$src/jarvis/archive_tests/desktop.py" tests/test_ai_archive.py
install -m 644 "$src/jarvis/archive_tests/inputs.py" tests/test_bolam_inputs.py
install -m 644 "$src/jarvis/archive_tests/recording.py" tests/bolam_recording.py
