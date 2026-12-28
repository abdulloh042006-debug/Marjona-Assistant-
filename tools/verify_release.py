#!/usr/bin/env python3
"""Check both artifacts from a clean release build without installation or audio."""
import io, json, mmap, struct, subprocess, tarfile, zipfile, hashlib
from pathlib import Path
from dependencies import digest, need, ROOT, DLL

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def verify_windows(exe,model,assets):
    zpath=ROOT/"windows/runtime.zip"
    required={**model,**assets,"demo-uz.wav":digest(ROOT/"linux/demo-uz.wav")}
    for f in (ROOT/"LICENSE",ROOT/"NOTICE",*(ROOT/"LICENSES").glob("*.txt")):
        required["licenses/"+f.name]=digest(f)
    with exe.open("rb") as src,mmap.mmap(src.fileno(),0,access=mmap.ACCESS_READ) as pe:
        need(pe[:2]==b"MZ","MZ signature")
        offset=struct.unpack_from("<I",pe,60)[0]
        need(pe[offset:offset+6]==b"PE\0\0\x64\x86","Windows AMD64 PE signature")
        need(struct.unpack_from("<H",pe,offset+24)[0]==0x20b,"PE32+")
        need(struct.unpack_from("<H",pe,offset+24+68)[0]==2,"Windows GUI")
        with zpath.open("rb") as blob:
            start=pe.find(blob.read(2048))
            need(start>=0,"missing runtime")
            view=memoryview(pe)[start:start+zpath.stat().st_size]
            try:need(hashlib.sha256(view).hexdigest()==digest(zpath),"PE runtime mismatch")
            finally:view.release()
        need(pe.find((ROOT/"windows/commands.json").read_bytes())>=0,"grammar was not embedded")
    with zipfile.ZipFile(zpath) as z:
        need(len(z.infolist())==len(required) and set(z.namelist())==set(required),"unexpected runtime member")
        need(sum(f.file_size for f in z.infolist())<=195000000,"runtime too big")
        for f in z.infolist():
            need(f.file_size<=64000000 and f.external_attr>>16==0o100644,"runtime zip mode or size")
            with z.open(f) as src:need(hashlib.file_digest(src,"sha256").hexdigest()==required[f.filename],f.filename)
    for name in DLL:
        info=run("objdump","-p",str(ROOT/"build/runtime"/name))
        deps={l.split("DLL Name:",1)[1].strip().lower() for l in info.splitlines() if "DLL Name:" in l}
        need("pei-x86-64" in info and deps<=set(DLL)|{"kernel32.dll","msvcrt.dll"},"unknown import "+name)
        if name=="libvosk.dll":
            for proc in ("set_log_level","model_new","model_free","recognizer_new","recognizer_new_grm","recognizer_set_words","recognizer_accept_waveform","recognizer_final_result","recognizer_free"):
                need("vosk_"+proc in info,"missing Vosk API "+proc)
    print("PASS PE32+ x64 GUI, embedded grammar, DLLs, model, licenses and synthetic demo")

def verify_deb(deb,model):
    for k,v in (("Version","0.3.1"),("Architecture","amd64"),("Package","marjona-assistant")):
        need(run("dpkg-deb","--field",str(deb),k)==v,"Debian "+k)
    ctl=subprocess.check_output(["dpkg-deb","--ctrl-tarfile",str(deb)])
    with tarfile.open(fileobj=io.BytesIO(ctl)) as archive:
        need({t.name for t in archive if t.isfile()}=={"./control","./md5sums"},"Unexpected control script")
    runtime="usr/lib/marjona-assistant/runtime/"
    expected={runtime+k:h for k,h in model.items()}
    expected[runtime+"libvosk.so"]="85c4654de3acdeb99abab86eeb2a6e603927d37089597c0fcc33d8638dc2ccaf"
    for name in ("base.py","voicecore.py","uzbek.py","composer.py","marjona.py","panel.py","marjona.css","marjona-light.css","marjona.svg","demo-uz.wav","vosk.py"):
        expected["usr/lib/marjona-assistant/"+name]=digest(ROOT/"linux"/name)
    expected["usr/share/applications/marjona-assistant.desktop"]=digest(ROOT/"marjona-assistant.desktop")
    expected["usr/share/icons/hicolor/scalable/apps/marjona-assistant.svg"]=digest(ROOT/"linux/marjona.svg")
    for f in (ROOT/"LICENSE",ROOT/"NOTICE",*(ROOT/"LICENSES").glob("*.txt")):
        expected["usr/share/doc/marjona-assistant/"+("copyright" if f.name=="NOTICE" else f.name)]=digest(f)
    for name in ["usr/bin/marjona-assistant","usr/share/doc/marjona-assistant/QOLLANMA.txt"]:
        expected[name]=digest(ROOT/"build/deb-root"/name)
    entries={}
    with subprocess.Popen(["dpkg-deb","--fsys-tarfile",str(deb)],stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout,mode="r|") as archive:
            for t in archive:
                need(t.uid==t.gid==0 and t.mode&0o7022==0,"unsafe permissions")
                need(not t.name.startswith("/") and ".." not in Path(t.name).parts,"unsafe path")
                if t.isdir():continue
                name=t.name.removeprefix("./")
                need(t.isfile() and name not in entries,"invalid member")
                need(t.mode==(0o755 if name=="usr/bin/marjona-assistant" else 0o644),"mode "+name)
                src=archive.extractfile(t);h=hashlib.sha256()
                for block in iter(lambda:src.read(262144),b""):h.update(block)
                entries[name]=h.hexdigest()
        need(p.wait()==0,"dpkg-deb read")
    need(entries==expected,"contents differ")
    print("PASS Debian amd64,",len(entries),"files, no maintainer scripts, correct permissions and contents")

if __name__=="__main__":
    model={"model/"+k:h for k,h in json.loads((ROOT/"model-sha256.json").read_text()).items()}
    need(len(model)==14,"model count")
    assets={
        "libgcc_s_seh-1.dll":"201bf8a54ebb490f93ea4beb20740a483bf67036b90b5720f32d0c746a72d1e9",
        "libstdc++-6.dll":"a1d96a848a567d7657e152cfe92e2fd62da412968cc11ec8bdb04bf20ebc5747",
        "libvosk.dll":"9331c2f6a32cf77141af27c9750e79532718f51bbc2e3cea3c60f14ca4251e4e",
        "libwinpthread-1.dll":"92caeb8a4ea281c674003462a233f3b445b685b0a6f93eb11254feda2dda9cde"}
    verify_windows(ROOT/"dist/Marjona-Assistant-0.3.1-win-x64.exe",model,assets)
    verify_deb(ROOT/"dist/marjona-assistant_0.3.1_amd64.deb",model)
