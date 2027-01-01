"""One-shot local Gapiring Large v2 f1 operator/neutral speech worker.
No network after setup, no mic, no output logging, reads bounded text from stdin.
Emits raw 24kHz mono signed little-endian PCM to stdout then releases all weights.
"""
import hashlib, os, pathlib, re, sys
PIN={
"large/flow_lm_main_int8.onnx":"ecb7ec7d46baae92ba494ee118cf703814a5f44cdd1fb31c055e2a8cefde4eee",
"large/flow_lm_flow_int8.onnx":"7baffd61cf0e6e75995756526749e09c1a751aa6b254ca031c5c677408cc4703",
"large/mimi_decoder_int8.onnx":"7008df92f364372980819258bae820427ffb7ec6cf8c5b5f61e7be69e76a2af6",
"large/text_conditioner_int8.onnx":"01db37318b2e4fb48718a200455683133f4799d8a60ba6b57f7632fb47ac9327",
"large/voices/f1.npy":"f9ffdd3b3e278dc2355839cd451b91fc0e30e70030fd4b7a23e3bf482b1e5015",
"large/bundle.json":"8414bed89acefd9b5ac4404d277d858a38a98360e1e8bd8f25d20a2c9cbcfc07",
"large/tokenizer.json":"7f210615ab309434b398f8b0323d68215b244ecca692a81652ea0c67cd1c2b44",
"runtime/pocket_onnx.py":"e849e8cd785bba39caa9a43a9f10172ef54f6800ba6e327a52aa7e48788a1b80",
}
def text_ok(text):
    return isinstance(text,str) and 1<=len(text)<=140 and bool(re.search(r"[A-Za-z]",text)) and bool(re.fullmatch(r"[A-Za-z'ʻʼ‘’ ,.!?;:\-]+",text))
def available_kib():
    # Fail closed on systems without a reliable Linux memory reading.
    try:
        for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):return int(line.split()[1])
    except (OSError,ValueError):pass
    return 0
def verify(root):
    root=pathlib.Path(root).resolve(strict=True)
    for n,digest in PIN.items():
        p=root/n
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root):
            raise ValueError("missing or unsafe model file")
        with p.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
        if actual!=digest:raise ValueError("model checksum mismatch")
    return root
def synth(root,text):
    if not text_ok(text):raise ValueError("expected 1–140 Uzbek Latin letters with punctuation")
    if available_kib()<1_572_864:raise RuntimeError("not enough free RAM (1.5 GiB minimum)")
    root=verify(root)
    os.environ["ORT_DISABLE_TELEMETRY"]="1";os.environ["HF_HUB_OFFLINE"]="1"
    sys.path.insert(0,str(root/"runtime"))
    from pocket_onnx import PocketONNX
    import numpy as np
    tts=PocketONNX(root/"large",threads=2,suffix="_int8",normalize=None)
    if tts.meta["sample_rate"]!=24000:raise ValueError("unexpected sample rate")
    chunks=[];n=0
    for a in tts.speak(text,voice="f1",role="operator",manner="neutral",seed=42):
        a=np.asarray(a,dtype=np.float32).reshape(-1);n+=len(a)
        if n>20*24000 or not np.isfinite(a).all():raise ValueError("invalid or overlong audio")
        chunks.append(a)
    if not n:raise ValueError("silent result")
    v=np.concatenate(chunks);peak=float(np.max(abs(v)))
    if peak<=0:raise ValueError("silent result")
    if peak>.98:v=v*(.98/peak)
    return (v*32767).astype("<i2").tobytes()
def main():
    if len(sys.argv)!=2:return 2
    raw=sys.stdin.buffer.read(1025)
    if len(raw)>1024:return 2
    try:
        pcm=synth(sys.argv[1],raw.decode("utf-8").strip())
    except Exception as e:
        print("Gapiring: "+type(e).__name__,file=sys.stderr);return 1
    sys.stdout.buffer.write(pcm);return 0
if __name__=="__main__":raise SystemExit(main())
