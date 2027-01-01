"""Owner-controlled standing consent for explicit desktop vision requests.
Default off; no background, remote, recording, or cloud image permission.
"""
import os,json,stat,tempfile
from pathlib import Path
SOURCES=frozenset(("screen","camera"))
def consent_path():
    from core.runtime_paths import PATHS
    return PATHS.user_data_root/"config/local_vision_consent.json"
def read(path=None):
    p=Path(path) if path is not None else consent_path()
    try:
        fd=os.open(p,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
        with os.fdopen(fd,"r",encoding="utf-8") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size>4096 or st.st_mode&0o077:return set()
            if hasattr(os,"getuid") and st.st_uid!=os.getuid():return set()
            d=json.load(f)
        if d.get("version")!=1 or d.get("scope")!="explicit_desktop_local_visual_observation":return set()
        values=d.get("sources")
        if not isinstance(values,list) or not all(isinstance(v,str) and v in SOURCES for v in values):return set()
        return set(values)
    except (OSError,ValueError,TypeError,AttributeError):return set()
def enabled(source,path=None):return source in SOURCES and source in read(path)
def set_consent(sources,path=None):
    sources=set(sources)
    if not sources<=SOURCES:raise ValueError("Unknown source")
    p=Path(path) if path is not None else consent_path()
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".vision-",dir=p.parent)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump({"version":1,"scope":"explicit_desktop_local_visual_observation","sources":sorted(sources)},f)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return read(p)
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description="JARVIS local one-time persistent vision permission; explicit commands only.")
    p.add_argument("action",choices=("status","grant","revoke"));a=p.parse_args()
    if a.action=="grant":print("Granted:",sorted(set_consent(SOURCES)))
    elif a.action=="revoke":print("Revoked:",sorted(set_consent(())))
    else:print("Enabled:",sorted(read()))
