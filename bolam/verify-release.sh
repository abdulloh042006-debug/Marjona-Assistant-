#!/usr/bin/env bash
# Offline, disposable Linux reproduction. No active installation or profile is mounted.
set -euo pipefail
umask 077
src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode=full
if [[ "${1:-}" == "--install-only" ]]; then mode=install; shift; fi
upstream="${1:?Pass a local Git checkout containing the pinned upstream version}"
venv="${2:?Pass an existing, trusted JARVIS venv directory}"
archive="${3:?Pass the reviewed local archive root}"
vision="${4:-$HOME/.local/share/jarvis-vision-eyes}"
[[ -d "$upstream/.git" && -x "$venv/bin/python" && -x /usr/bin/bwrap ]]
if [[ "$mode" == full ]]; then [[ -x /usr/bin/tesseract || -x "$vision/ocr/usr/bin/tesseract" ]]; fi
# Refuse remote mirrors before a path lookup could fetch their contents.
python3 -IB - "$src" "$archive" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/"jarvis"))
from ai_archive.catalog import _local_folder, directory
root = Path(sys.argv[2])
_local_folder(root)
with directory(root):
    pass
PY
stage="$(mktemp -d -t bolam-release-qa.XXXXXXXX)"
echo "Private QA evidence in $stage"
mkdir "$stage/home"
extra=()
if [[ "$mode" == full ]]; then
    if [[ -d "$vision/ocr" ]]; then
        extra+=(--ro-bind "$vision/ocr" /eyes/ocr)
    fi
    for item in face-env models/face_landmarker.task; do
        [[ "$(realpath "$vision/$item")" = "$vision/$item" ]]
        extra+=(--ro-bind "$vision/$item" "/eyes/$item")
    done
elif [[ -n "${5:-}" ]]; then
    pet="$5"
    [[ "$(realpath "$pet")" == "$pet" ]]
    for item in base.py animation.py pet.py mood.py extras.png spritesheet.png motion.png motion.json \
                voices/{manifest.json,hello.wav,cheer.wav,play.wav,focus.wav,grumpy.wav,return.wav}; do
        [[ -f "$pet/$item" && "$(realpath "$pet/$item")" == "$pet/$item" ]]
        extra+=(--ro-bind "$pet/$item" "/pet-input/$item")
    done
fi
for path in jarvis-integration/{JARVIS-AI-REGISTRY.json,REGISTRY-SHA256.txt} \
            universal-skills/{ALL-SKILL-INDEX.csv,CURATED-UNIVERSAL-SKILLS.csv} source-archives-index.csv; do
    [[ -f "$archive/$path" && ! -L "$archive/$path" && "$(realpath "$archive/$path")" = "$archive/$path" ]]
    extra+=(--ro-bind "$archive/$path" "/archive/$path")
done
systemd-run --user --quiet --wait --pipe --collect -p MemoryMax=640M -p MemoryHigh=480M \
    -p MemorySwapMax=0 -p CPUQuota=85% -p LimitCORE=0 -p RuntimeMaxSec=810 \
    /usr/bin/bwrap --unshare-user --unshare-ipc --unshare-pid --unshare-net --unshare-uts \
    --die-with-parent --new-session --ro-bind /usr /usr --symlink usr/lib /lib \
    --symlink usr/lib64 /lib64 --symlink usr/bin /bin --ro-bind /etc/fonts /etc/fonts \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /etc/ssl/certs /etc/ssl/certs \
    --ro-bind /sys/fs/cgroup /sys/fs/cgroup --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$venv" /opt/venv --ro-bind "$upstream/.git" /upstream/.git \
    --ro-bind "$src" /qa/bolam --bind "$stage" /lab "${extra[@]}" --chdir /lab \
    --clearenv --setenv HOME /lab/home --setenv USER qa --setenv LOGNAME qa --setenv DEBUG false \
    --setenv LANG C.UTF-8 --setenv PATH /usr/bin:/bin --setenv QT_QPA_PLATFORM offscreen \
    --setenv OPENBLAS_NUM_THREADS 1 --setenv MKL_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
    --setenv HF_HUB_OFFLINE 1 --setenv GIT_ALLOW_PROTOCOL file --setenv CUDA_VISIBLE_DEVICES '' \
    --setenv PYTHONDONTWRITEBYTECODE 1 --setenv JARVIS_AI_ARCHIVE_ROOT /archive \
    --setenv BOLAM_QA_MODE "$mode" --setenv JARVIS_VISION_ROOT /eyes /bin/bash -eu <<'QA' 2>&1 | tee "$stage/evidence.log"
umask 077
if [[ "$BOLAM_QA_MODE" == install ]]; then
    exec /bin/bash /qa/bolam/verify-install.sh
fi
git clone --quiet --no-checkout --no-hardlinks /upstream /lab/fixture/jarvis
cd /lab/fixture/jarvis
git checkout --detach a4d4c233a036d607a164e8eee0f9a4e95352ad40
git remote remove origin
bash /qa/bolam/prepare-jarvis.sh "$PWD"
ln -s /opt/venv .venv
cd /lab/fixture
bash /qa/bolam/prepare-launcher.sh "$PWD"
export JARVIS_PROFILE_DIR="$PWD/profile" JARVIS_DATA_DIR="$PWD/profile"
/opt/venv/bin/python -IBu /qa/bolam/verify-release.py seed B inputs C D errors typed spoken recovery
echo 'PASS. Isolated Linux source upgrade, automatic and user recovery, profile unchanged.'
QA
