#!/usr/bin/env python3
"""Package from staged assets. Does not modify the host package database."""
import os,subprocess,shutil,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from dependencies import need,digest
P=ROOT/"build/deb-root";D=ROOT/"dist"
version=(ROOT/"VERSION").read_text().strip()
assert version=="0.3.1"
if P.exists():
    need(not P.is_symlink() and (P/".marjona-build").is_file(),"unrecognized staging folder")
    shutil.rmtree(P)
P.mkdir(parents=True);D.mkdir(exist_ok=True)
(P/".marjona-build").touch()
def copy(f,t):
    t.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(f,t);t.chmod(0o644)
def write(t,s,mode=0o644):
    t.parent.mkdir(parents=True,exist_ok=True)
    t.write_text(s);t.chmod(mode)
app=P/"usr/lib/marjona-assistant"
runtime=ROOT/"build/runtime"
for name in ("base.py","voicecore.py","uzbek.py","composer.py","marjona.py","panel.py","marjona.css","marjona-light.css","marjona.svg","demo-uz.wav","vosk.py"):
    copy(ROOT/"linux"/name,app/name)
copy(runtime/"libvosk.so",app/"runtime/libvosk.so")
need(digest(app/"runtime/libvosk.so")=="85c4654de3acdeb99abab86eeb2a6e603927d37089597c0fcc33d8638dc2ccaf","engine mismatch")
import json
for k,h in json.loads((ROOT/"model-sha256.json").read_text()).items():
    need(digest(runtime/"model"/k)==h,"model mismatch")
    copy(runtime/"model"/k,app/"runtime/model"/k)
copy(ROOT/"linux/marjona.svg",P/"usr/share/icons/hicolor/scalable/apps/marjona-assistant.svg")
copy(ROOT/"marjona-assistant.desktop",P/"usr/share/applications/marjona-assistant.desktop")
write(P/"usr/bin/marjona-assistant",'''#!/bin/sh
set -eu
base=$(dirname "$(readlink -f "$0")")/../lib/marjona-assistant
exec /usr/bin/python3 -EsB "$base/marjona.py" "$@"
''',0o755)
docs=P/"usr/share/doc/marjona-assistant";copy(ROOT/"NOTICE",docs/"copyright")
for f in [ROOT/"LICENSE",*sorted((ROOT/"LICENSES").glob("*.txt"))]:copy(f,docs/f.name)
write(docs/"QOLLANMA.txt","Marjona Assistant — Linux Mint / Ubuntu, X11\nIlova boshida mikrofon o‘chiq. Mikrofonsiz sinov uchun marjona-assistant --self-test\nTinglash uchun tugmani bir marta bosing. Yordamchi, kalkulyatorni och.\nYordamchi to‘xta — mikrofonni o‘chirish. Tashqi yozish, yopish va rejalar uchun ekrandagi tasdiq kerak.\n")
data=sorted(p for p in (P/"usr").rglob("*") if p.is_file())
size=sum((f.stat().st_size+1023)//1024 for f in data)
write(P/"DEBIAN/control",f"""Package: marjona-assistant
Version: {version}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Marjona Assistant contributors <maintainers@example.invalid>
Depends: libc6 (>= 2.31), libgcc-s1, libstdc++6, python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-atspi-2.0, pulseaudio-utils, xdotool, wmctrl, x11-utils, galculator
Recommends: mousepad, thunar, firefox, xfce4-screenshooter
Installed-Size: {size}
Description: Local Uzbek voice assistant for X11 desktops
 Uses the small Vosk Uzbek model. Microphone off at launch.
 Dictation, app actions and a synthetic offline check are provided.
""")
write(P/"DEBIAN/md5sums","".join(hashlib.md5(f.read_bytes(),usedforsecurity=False).hexdigest()+"  "+str(f.relative_to(P))+"\n" for f in data))
for d in (P,*P.rglob("*")):
    if d.is_dir():d.chmod(0o755)
(P/".marjona-build").unlink()
archive=D/("marjona-assistant_"+version+"_amd64.deb")
env=dict(os.environ,SOURCE_DATE_EPOCH="1798416000")
try:
    subprocess.run(["dpkg-deb","--root-owner-group","--threads-max=1","-Zxz","-z2","--build",str(P),str(archive)],check=True,env=env)
finally:(P/".marjona-build").touch()
print(archive.name,archive.stat().st_size,digest(archive))
