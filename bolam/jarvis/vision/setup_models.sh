#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${JARVIS_VISION_ROOT:-$HOME/.local/share/jarvis-vision-eyes}"
umask 077
mkdir -p "$root"/{models,apt,ocr}
# No sudo; Linux Mint/Ubuntu amd64. Only official package sources.
cd "$root/apt"
apt-get download tesseract-ocr libtesseract5 tesseract-ocr-eng tesseract-ocr-uzb liblept5
for file in ./*.deb; do dpkg-deb -x "$file" "$root/ocr"; done
python3 -m venv "$root/face-env"
"$root/face-env/bin/python" -m pip install --disable-pip-version-check --no-cache-dir 'mediapipe==0.10.35' pillow
python3 -m venv "$root/vlm-env"
"$root/vlm-env/bin/python" -m pip install --disable-pip-version-check --no-cache-dir --index-url https://download.pytorch.org/whl/cpu 'torch==2.8.0' 'torchvision==0.23.0'
"$root/vlm-env/bin/python" -m pip install --disable-pip-version-check --no-cache-dir 'transformers==4.57.6' pillow 'onnxruntime==1.25.1'
face="$root/models/face_landmarker.task"
if [ ! -e "$face" ]; then
  curl --fail --location --max-time 120 https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task -o "$face.partial"
  printf '%s  %s\n' 64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff "$face.partial" | sha256sum -c -
  mv "$face.partial" "$face"
fi
printf '%s  %s\n' 64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff "$face" | sha256sum -c -
"$root/vlm-env/bin/python" - "$here/VLM-MANIFEST.json" "$root/models/smolvlm-256m" <<'PY'
import sys,json,hashlib
from pathlib import Path
from huggingface_hub import snapshot_download
manifest=json.loads(Path(sys.argv[1]).read_text());p=Path(sys.argv[2])
snapshot_download(repo_id='HuggingFaceTB/SmolVLM-256M-Instruct',revision=manifest['revision'],local_dir=p,allow_patterns=list(manifest['files']),max_workers=2,token=False)
for name,digest in manifest['files'].items():
    with (p/name).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest,name
print('All pinned model files verified.')
PY
echo 'Local eyes ready. No camera was opened.'
