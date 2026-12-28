#!/usr/bin/env python3
"""Load reviewed upstream data, verify all hashes, and produce repeatable assets.
Never searches the current user's home for data or credentials.
"""
import argparse, hashlib, io, json, os, platform, shutil, subprocess, sys, tempfile
import urllib.parse, urllib.request, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build"
MODEL="vosk-model-small-uz-0.22"
SOURCE="https://alphacephei.com/vosk/models/"+MODEL+".zip"
WHEELS={
 "linux":("manylinux_2_12_x86_64.manylinux2010_x86_64","25e025093c4399d7278f543568ed8cc5460ac3a4bf48c23673ace1e25d26619f"),
 "windows":("win_amd64","6994ddc68556c7e5730c3b6f6bad13320e3519b13ce3ed2aa25a86724e7c10ac")}
DLL=("libwinpthread-1.dll","libgcc_s_seh-1.dll","libstdc++-6.dll","libvosk.dll")
def digest(path):
    with path.open("rb") as fp:return hashlib.file_digest(fp,"sha256").hexdigest()
def need(value,msg):
    if not value:raise RuntimeError(msg)
def download(url,path,limit):
    allowed={"files.pythonhosted.org","alphacephei.com"}
    with urllib.request.urlopen(url,timeout=70) as fp,tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        u=urllib.parse.urlparse(fp.geturl())
        need(u.scheme=="https" and u.hostname in allowed,"untrusted download location")
        for part in iter(lambda:fp.read(262144),b""):
            tmp.write(part)
            need(tmp.tell()<=limit,"oversized dependency")
    os.replace(tmp.name,path)
def wheel(key,cache):
    suffix,expected=WHEELS[key]
    name=f"vosk-0.3.45-py3-none-{suffix}.whl"
    file=cache/name
    if not file.exists():
        with urllib.request.urlopen("https://pypi.org/pypi/vosk/0.3.45/json",timeout=25) as resp:obj=json.load(resp)
        row=next(x for x in obj["urls"] if x["filename"]==name and x["digests"]["sha256"]==expected)
        need(row["url"].startswith("https://files.pythonhosted.org/"),"wheel host")
        download(row["url"],file,16000000)
    need(digest(file)==expected,"wheel digest mismatch")
    return file
def model(cache,local):
    hashes=json.loads((ROOT/"model-sha256.json").read_text())
    need(len(hashes)==14,"model file count")
    out=OUT/"runtime/model"
    for name in hashes:
        need(not name.startswith("/") and ".." not in Path(name).parts and "\\" not in name,"model path")
    if local is not None:
        for name,expected in hashes.items():
            src=local/name;need(src.is_file() and not src.is_symlink() and digest(src)==expected,"model mismatch "+name)
            target=out/name;target.parent.mkdir(exist_ok=True,parents=True)
            if src.resolve()!=target.resolve():shutil.copyfile(src,target)
    else:
        file=cache/(MODEL+".zip")
        if not file.is_file():download(SOURCE,file,62000000)
        with zipfile.ZipFile(file) as z:
            for name,expected in hashes.items():
                key=MODEL+"/"+name
                need(z.getinfo(key).file_size<=48000000,"model member too big")
                data=z.read(key);need(hashlib.sha256(data).hexdigest()==expected,"model digest "+key)
                dst=out/name;dst.parent.mkdir(exist_ok=True,parents=True);dst.write_bytes(data)
    return [out/n for n in sorted(hashes)]
def assets(cache,local):
    cache.mkdir(parents=True,exist_ok=True);OUT.mkdir(exist_ok=True)
    paths=model(cache,local);rt=OUT/"runtime"
    with zipfile.ZipFile(wheel("linux",cache)) as z:(rt/"libvosk.so").write_bytes(z.read("vosk/libvosk.so"))
    with zipfile.ZipFile(wheel("windows",cache)) as z:
        for n in DLL:(rt/n).write_bytes(z.read("vosk/"+n))
    demo=ROOT/"linux/demo-uz.wav"
    need(digest(demo)=="1b54e54f5f73c2898b8f783c03d9051fb72ce463e6cef181b10e0c8beec5b5e0","wrong synthetic demo")
    return rt,paths,demo
def windows(rt,paths,demo):
    win=ROOT/"windows";win.mkdir(exist_ok=True)
    files={"demo-uz.wav":demo}
    for n in DLL:files[n]=rt/n
    for p in paths:files[p.relative_to(rt).as_posix()]=p
    for p in [ROOT/"LICENSE",ROOT/"NOTICE",*sorted((ROOT/"LICENSES").glob("*.txt"))]:
        files["licenses/"+p.name]=p
    with zipfile.ZipFile(win/"runtime.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name,path in sorted(files.items()):
            entry=zipfile.ZipInfo(name,(2026,12,28,0,0,0));entry.external_attr=0o100644<<16
            z.writestr(entry,path.read_bytes(),zipfile.ZIP_DEFLATED,6)
def main():
    p=argparse.ArgumentParser();p.add_argument("--cache",type=Path,default=OUT/"cache")
    p.add_argument("--model-dir",type=Path);p.add_argument("--windows",action="store_true")
    args=p.parse_args();rt,paths,demo=assets(args.cache.resolve(),args.model_dir)
    print("Verified engine wheels, synthetic sample and",len(paths),"model files.")
    if args.windows:windows(rt,paths,demo)
if __name__=="__main__":main()
