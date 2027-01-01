"""Pet-only playback for generated Gapiring Large f1 fixed lines, no JARVIS/ESpeak."""
import hashlib,json,os,pathlib,shutil,subprocess,threading,time
ROOT=pathlib.Path(__file__).resolve().parent
PHRASES={"hello","cheer","grumpy","play","focus","return"}
_lock=threading.Lock()
_last=-1e9
_proc=None
def request(phrase_id,root=None,now=None):
    global _last,_proc
    if not isinstance(phrase_id,str) or phrase_id not in PHRASES:return False
    root=ROOT/"voices" if root is None else pathlib.Path(root)
    now=time.monotonic() if now is None else now
    with _lock:
        if _dynamic or now-_last<10 or (_proc and _proc.poll() is None):return False
        try:
            path=root/(phrase_id+".wav")
            manifest=json.loads((root/"manifest.json").read_text())
            if path.is_symlink() or not path.is_file() or path.stat().st_size>960_100:return False
            actual=hashlib.sha256(path.read_bytes()).hexdigest()
            if manifest.get(phrase_id)!=actual:return False
            player=shutil.which("paplay") or shutil.which("aplay")
            if not player:return False
            _proc=subprocess.Popen([player,str(path.resolve())],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,shell=False)
            _last=now;return True
        except (ValueError,TypeError,OSError):return False

_dynamic=False
_generation=0
_synth_proc=None

def request_text(text, model_root, python_path, *, explicitly_requested=False):
    """On-demand arbitrary short Uzbek speech. Caller sets explicit user intent.
    No automatic model load; one worker at a time, then all model RAM released.
    """
    global _dynamic,_last,_generation
    from gapiring_local import text_ok,available_kib
    if explicitly_requested is not True or not text_ok(text) or available_kib()<1_572_864:return False
    root=pathlib.Path(model_root);python=pathlib.Path(python_path)
    if not root.is_absolute() or not python.is_absolute() or not python.is_file():return False
    if not shutil.which("paplay"):return False
    now=time.monotonic()
    with _lock:
        if _dynamic or now-_last<10 or (_proc and _proc.poll() is None):return False
        _last=now;_dynamic=True;_generation+=1;gen=_generation
    def work():
        global _dynamic,_proc,_synth_proc
        try:
            with _lock:
                if gen!=_generation:return
                _synth_proc=subprocess.Popen([str(python),str(ROOT/"gapiring_local.py"),str(root)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={**os.environ,"ORT_DISABLE_TELEMETRY":"1","HF_HUB_OFFLINE":"1"},shell=False)
                p=_synth_proc
            try:pcm,_=p.communicate(text.encode(),timeout=45)
            except subprocess.TimeoutExpired:p.kill();p.communicate();return
            if p.returncode or not pcm or len(pcm)>960_000 or len(pcm)%2:return
            with _lock:
                if gen!=_generation:return
                _proc=subprocess.Popen([shutil.which("paplay"),"--raw","--rate=24000","--format=s16le","--channels=1"],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,shell=False)
                p2=_proc
            try:p2.communicate(pcm,timeout=22)
            except subprocess.TimeoutExpired:p2.kill();p2.communicate()
        except (OSError,ValueError,TypeError):pass
        finally:
            with _lock:
                _dynamic=False;_synth_proc=None
    threading.Thread(target=work,daemon=True,name="gapiring-f1-one-shot").start()
    return True

def stop():
    global _proc,_generation
    with _lock:
        _generation+=1
        for p in (_proc,_synth_proc):
            if p and p.poll() is None:p.terminate()
        _proc=None
