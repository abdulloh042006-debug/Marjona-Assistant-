#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
target="$HOME/.local/share/bolam-1.1.1"
if [[ -e "$target" ]]; then echo "Existing candidate retained: $target"; exit 1; fi
umask 077
mkdir -p "$target/pet"
cp "$src/linux/"{base.py,pet.py,mood.py,spritesheet.png,extras.png,voice_request.py,gapiring_local.py,render_catalog.py} "$target/pet/"
/usr/bin/python3 "$target/pet/pet.py" --self-test
git clone --depth 1 --branch v2.0.4 https://github.com/RustamovAkrom/JARVIS.git "$target/jarvis"
cd "$target/jarvis"
test "$(git rev-parse HEAD)" = a4d4c233a036d607a164e8eee0f9a4e95352ad40
git apply --check "$src/jarvis/bolam.patch"
git apply "$src/jarvis/bolam.patch"
python3 "$src/jarvis/vision/install_vision.py" "$target/jarvis"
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
cp "$src/jarvis/gapiring_runtime/LICENSE" "$target/pet/GAPIRING-LICENSE.txt"
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
.venv/bin/python -m pip check
export DEBUG=false JARVIS_PROFILE_DIR="$target/profile"
.venv/bin/python - <<'PY'
from pathlib import Path
from core.runtime_paths import initialize_user_data
from memory.config_manager import update_config, save_computer_control, save_updates_wanted
initialize_user_data()
plugins={p.stem:False for p in Path('plugins').glob('*.py') if p.stem!='__init__'}
plugins['bolam_pet']=True
update_config(assistant_name='Bolam',user_name='',wake_word_enabled=False,plugins_enabled=plugins,plugins_subsystem_enabled=True,microphone_during_screen_actions=False)
save_computer_control('ask')
save_updates_wanted('off')
PY
.venv/bin/python main.py --smoke-test
cat > "$target/launch-jarvis" <<'SH'
#!/bin/sh
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export DEBUG=false JARVIS_PROFILE_DIR="$root/profile"
cd "$root/jarvis" || exit 1
exec .venv/bin/python main.py
SH
cat > "$target/launch-pet" <<'SH'
#!/bin/sh
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$HOME/.config/bolam"
printf '%s\n' "$root/launch-jarvis" > "$HOME/.config/bolam/jarvis-path.txt"
exec /usr/bin/python3 "$root/pet/pet.py"
SH
chmod 700 "$target/launch-jarvis" "$target/launch-pet"
echo "Installed isolated candidate in $target. Start manually."
