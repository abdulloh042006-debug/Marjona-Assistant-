"""Offline fixed phrase generation. All phrases use Large v2 f1, not Nano."""
import os, sys, pathlib, time, wave, hashlib, json, resource
os.environ["ORT_DISABLE_TELEMETRY"]="1"
ROOT=pathlib.Path(__file__).resolve().parent
from gapiring_local import verify,available_kib
MODEL=verify(pathlib.Path(os.environ["GAPIRING_MODEL_ROOT"]))
if available_kib()<1_572_864:raise RuntimeError("Not enough RAM")
sys.path.insert(0,str(MODEL/"runtime"))
from pocket_onnx import PocketONNX
import numpy as np
PHRASES={
"hello": ("Salom! Men Bolam. Bugun kayfiyatingiz qanday?", "operator", "neutral"),
"cheer": ("Charchadingizmi? Biroz dam oling, men shu yerdaman!", "operator", "neutral"),
"grumpy": ("Voy, yana uloqtirdingizmi? Hozir biroz arazlab turaman!", "operator", "neutral"),
"play": ("Keling, bir oz o'ynaymiz!", "operator", "neutral"),
"focus": ("Mayli, ishlashingizga xalal bermayman.", "operator", "neutral"),
"return": ("Bo'ldi, qaytib keldim!", "operator", "neutral"),
}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,a,rate,max_duration=20):
    peak=float(np.max(np.abs(a)))
    assert np.isfinite(a).all() and 0<peak<=1.1 and 0.25<=len(a)/rate<=max_duration
    # Prevent clipping only when model exceeds full-scale; preserve natural dynamics.
    if peak>0.98:a=a*(0.98/peak)
    with wave.open(str(path),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate)
        w.writeframes((a*32767).astype('<i2').tobytes())
    return peak
def main():
    t=time.monotonic()
    model=PocketONNX(MODEL/"large",threads=2,suffix="_int8",normalize=None)
    model.voice_state("f1")
    setup=time.monotonic()-t
    print("setup(s)",setup,"RSS KiB peak",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
    rate=model.meta['sample_rate']
    folder=ROOT/"voices";folder.mkdir(exist_ok=True)
    metrics={"model":"islomov/gapi-uz-gapiring-v2 Large INT8 f1","revision":"6d66dbee4024c3a04b0ef7c74f035ff06251d758","license":"CC BY 4.0","setup_seconds":setup,"sample_rate":rate,"phrases":{}}
    all=[]
    for key,(text,role,manner) in PHRASES.items():
        begin=time.monotonic();first=None;chunks=[]
        for chunk in model.speak(text,voice="f1",role=role,manner=manner,seed=42):
            if first is None:first=time.monotonic()-begin
            chunks.append(chunk)
        elapsed=time.monotonic()-begin
        a=np.concatenate(chunks).astype(np.float32);dur=len(a)/rate;out=folder/(key+".wav")
        peak=write(out,a,rate)
        record=dict(text=text,role=role,manner=manner,duration=dur,first_audio_seconds=first,synthesis_seconds=elapsed,rtf=elapsed/dur,rms=float(np.sqrt(np.mean(a*a))),peak_before_limit=peak,file=out.name,sha256=sha(out),max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        metrics['phrases'][key]=record
        print(key,json.dumps(record,ensure_ascii=False),flush=True)
        all.extend([a,np.zeros(int(rate*.5),np.float32)])
    demo=np.concatenate(all);write(ROOT/"Bolam-Gapiring-Large-f1-Test.wav",demo,rate,max_duration=60)
    metrics["peak_rss_kib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    (ROOT/"render-metrics.json").write_text(json.dumps(metrics,ensure_ascii=False,indent=2))
    (folder/"manifest.json").write_text(json.dumps({k:v["sha256"] for k,v in metrics["phrases"].items()},indent=2))
if __name__=="__main__":main()
