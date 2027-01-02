#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
target="$HOME/.local/share/bolam-1.1.1"
if (( $# )); then
    [[ $# == 3 && "$1" == "--offline" && "$2" == /* && -d "$2/.git" && "$3" == /* && -x "$3/bin/python" ]] ||
        { echo "Usage: install-linux.sh [--offline /trusted/jarvis /trusted/venv]" >&2; exit 2; }
    export GIT_ALLOW_PROTOCOL=file HF_HUB_OFFLINE=1
fi
export PYTHONDONTWRITEBYTECODE=1
if [[ -e "$target" || -L "$target" ]]; then echo "Existing candidate retained: $target"; exit 1; fi
umask 077
mkdir -p "$target"
python3 -IB "$src/prepare-pet-tone.py" "$src/linux/mood.py" "$target/pet"
cp "$src/linux/"{base.py,spritesheet.png,extras.png,voice_request.py,gapiring_local.py,render_catalog.py} "$target/pet/"
/usr/bin/python3 "$target/pet/pet.py" --self-test
if (( $# )); then
    git clone --no-checkout --no-hardlinks --quiet "$2" "$target/jarvis"
    git -C "$target/jarvis" checkout --detach a4d4c233a036d607a164e8eee0f9a4e95352ad40
    git -C "$target/jarvis" remote remove origin
else
    git clone --depth 1 --branch v2.0.4 https://github.com/RustamovAkrom/JARVIS.git "$target/jarvis"
fi
cd "$target/jarvis"
bash "$src/prepare-jarvis.sh" "$target/jarvis"
cp "$src/jarvis/gapiring_runtime/LICENSE" "$target/pet/GAPIRING-LICENSE.txt"
if (( $# )); then
    ln -s "$3" .venv
else
    python3 -m venv .venv
    .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
    .venv/bin/python -m pip check
fi
export DEBUG=false JARVIS_PROFILE_DIR="$target/profile"
.venv/bin/python - <<'PY'
from pathlib import Path
from core.runtime_paths import initialize_user_data
from memory.config_manager import update_config, save_computer_control, save_updates_wanted
initialize_user_data()
plugins={p.stem:False for p in Path('plugins').glob('*.py') if p.stem!='__init__'}
plugins['bolam_pet']=True
update_config(assistant_name='Bolam',voice_name='Aoede',user_name='',wake_word_enabled=False,plugins_enabled=plugins,plugins_subsystem_enabled=True,microphone_during_screen_actions=False)
save_computer_control('ask')
save_updates_wanted('off')
PY
.venv/bin/python main.py --smoke-test
bash "$src/prepare-launcher.sh" "$target"
cat > "$target/launch-pet" <<'SH'
#!/bin/sh
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$HOME/.config/bolam"
printf '%s\n' "$root/launch-jarvis" > "$HOME/.config/bolam/jarvis-path.txt"
exec /usr/bin/python3 "$root/pet/pet.py"
SH
chmod 700 "$target/launch-pet"
echo "Installed isolated candidate in $target. Start manually."
