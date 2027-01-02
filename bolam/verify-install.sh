#!/usr/bin/env bash
# Invoked only inside verify-release.sh --install-only.
set -euo pipefail
umask 077
[[ "$HOME" == /lab/home && "$PWD" == /lab && "$BOLAM_QA_MODE" == install && ! -e /dev/snd ]]
src=/qa/bolam
target="$HOME/.local/share/bolam-1.1.1"
bash "$src/install-linux.sh" --offline /upstream /opt/venv
before="$(sha256sum "$target/active.json" "$target/known-good.json")"
if bash "$src/install-linux.sh" --offline /upstream /opt/venv; then exit 1; fi
"$target/recover-jarvis"
"$target/launch-jarvis" --smoke-test
[[ "$before" == "$(sha256sum "$target/active.json" "$target/known-good.json")" ]]
export BOLAM_BUILD_ID=baseline
BOLAM_BUILD_SHA="$(sha256sum "$target/releases/baseline/manifest.json" |cut -d' ' -f1)"
export BOLAM_BUILD_SHA PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export JARVIS_PROFILE_DIR=/tmp/test-profile JARVIS_DATA_DIR=/tmp/test-profile
export BOLAM_PET_ROOT="$target/pet"
cd "$target/releases/baseline/source"
run_tests() {
    /opt/venv/bin/python -EB -m pytest -p no:cacheprovider --disable-warnings --tb=short -qs "$@"
}
run_tests tests/test_bolam_inputs.py "$src/verify-bridge.py"
if [[ -d /pet-input ]]; then
    cd /pet-input
    echo '23afc16cd8bb986cb1602af8c9c4b5f291a9281d026bcdf439e74745ca123183  base.py
114cc33ba9f7534d321cfc102a2e62b79c36c9f51202d36605631455e0b2e6a8  animation.py' | sha256sum -c -
    export BOLAM_PET_ROOT=/lab/local-pet
    python3 -IB "$src/prepare-pet-tone.py" /pet-input/mood.py "$BOLAM_PET_ROOT"
    cp base.py animation.py extras.png spritesheet.png motion.png motion.json "$BOLAM_PET_ROOT/"
    cp "$src/linux/"{voice_request.py,gapiring_local.py} "$BOLAM_PET_ROOT/"
    cp -r voices "$BOLAM_PET_ROOT/"
    python3 "$BOLAM_PET_ROOT/pet.py" --self-test
    cd "$target/releases/baseline/source"
    run_tests "$src/verify-bridge.py"
fi
echo "PASS: offline install, protected second install, launcher, recovery and installed commands"
