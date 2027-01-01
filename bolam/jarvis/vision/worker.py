"""One short-lived, offline model worker; no image writes/retention."""
import sys,os,json,base64,io,hashlib
from pathlib import Path
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TRANSFORMERS_OFFLINE"]="1"
os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
os.environ["DO_NOT_TRACK"]="1"
from PIL import Image
import numpy as np
def run():
    raw=sys.stdin.buffer.read(9_000_001)
    if len(raw)>9_000_000:raise ValueError("frame too large")
    req=json.loads(raw); mode=req["mode"]
    if req.get("authorized") is not True:raise PermissionError("permission")
    img=Image.open(io.BytesIO(base64.b64decode(req["image"],validate=True))).convert("RGB")
    if img.width*img.height>8_000_000:raise ValueError("frame too large")
    root=Path(req["root"]).resolve()
    rgb=np.asarray(img)
    if mode=="face":
        p=root/"models/face_landmarker.task"
        with p.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!="64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff":raise ValueError("Face model checksum")
        from face_expression import VisibleExpression
        v=VisibleExpression(str(p))
        try:return v.analyze(rgb,authorized=True)
        finally:v.close()
    if mode=="describe":
        manifest=json.loads(Path(__file__).with_name("VLM-MANIFEST.json").read_text())
        model=root/"models/smolvlm-256m"
        for name,digest in manifest["files"].items():
            p=model/name
            if p.is_symlink() or not p.is_file():raise ValueError("Missing pinned model file")
            with p.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=digest:raise ValueError("SmolVLM checksum")
        from smol_onnx import OnnxLocalVLM
        question=str(req["question"])[:400]
        if req.get("source")=="camera":
            question="Describe only visible objects and movements. Do not infer identity, emotions, intent, health, personality or private traits. "+question
        v=OnnxLocalVLM(root/"models/smolvlm-256m")
        return v.ask(rgb,question,authorized=True,max_new_tokens=32)
    raise ValueError("mode")
if __name__=="__main__":
    try: print(json.dumps(run(),ensure_ascii=False))
    except BaseException as exc:
        print(json.dumps({"status":"unavailable","reason":type(exc).__name__}))
        sys.exit(1)
