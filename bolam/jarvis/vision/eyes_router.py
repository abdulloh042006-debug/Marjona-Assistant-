"""Local, on-demand helpers. RGB input is supplied by an authorized JARVIS route."""
from __future__ import annotations
import io, subprocess, time, os, shutil
from pathlib import Path
from PIL import Image
import numpy as np

def _image(rgb,authorized):
    if not authorized:raise PermissionError("Explicit capture permission required")
    a=np.asarray(rgb)
    if a.ndim!=3 or a.shape[2]!=3 or a.dtype!=np.uint8:raise ValueError("uint8 RGB expected")
    return Image.fromarray(a)

def ocr(rgb,*,authorized=False,language="eng"):
    image=_image(rgb,authorized)
    if language not in ("eng","uzb","eng+uzb","rus"):raise ValueError("Configured local OCR language required")
    payload=io.BytesIO();image.save(payload,format="PNG")
    base=Path(os.environ.get("JARVIS_VISION_ROOT",str(Path.home()/".local/share/jarvis-vision-eyes")))
    local=base/"ocr/usr/bin/tesseract"
    env=os.environ.copy()
    if local.is_file():
        executable=str(local)
        env["LD_LIBRARY_PATH"]=str(base/"ocr/usr/lib/x86_64-linux-gnu")+(":"+env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
        env["TESSDATA_PREFIX"]=str(base/"ocr/usr/share/tesseract-ocr/5/tessdata")
    else:executable=shutil.which("tesseract")
    if not executable:raise FileNotFoundError("Local Tesseract OCR not installed")
    env["OMP_THREAD_LIMIT"]="2"
    result=subprocess.run([executable,"stdin","stdout","-l",language,"--psm","11"],
        input=payload.getvalue(),capture_output=True,timeout=15,check=True,env=env)
    return result.stdout.decode("utf-8",errors="replace").strip()

def compare(rgb1,rgb2,*,authorized=False):
    a=np.asarray(_image(rgb1,authorized));b=np.asarray(_image(rgb2,authorized))
    if a.shape!=b.shape: return {"identical":False,"resize_changed":True}
    delta=np.abs(a.astype(np.int16)-b.astype(np.int16))
    changed=np.any(delta!=0,axis=2)
    yy,xx=np.where(changed)
    return {"identical":not bool(changed.any()),"changed_pixels":int(changed.sum()),
        "changed_fraction":round(float(changed.mean()),6),
        "mse":float(np.mean(delta.astype(np.float64)**2)),
        "bbox":None if not xx.size else [int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)]}

class LocalVLM:
    """Load once only when explicitly invoked; no network or remote code."""
    def __init__(self, model_dir):
        self.model_dir=Path(model_dir)
        self.processor=None;self.model=None

    def ask(self,rgb,question,*,authorized=False,max_new_tokens=32):
        image=_image(rgb,authorized)
        image.thumbnail((960,960),Image.Resampling.LANCZOS)
        if not 1<=max_new_tokens<=64:raise ValueError("Bounded answer")
        if not self.model_dir.is_dir():raise FileNotFoundError("Local pinned SmolVLM directory required")
        import torch
        from transformers import AutoProcessor,AutoModelForImageTextToText
        if self.model is None:
            torch.set_num_threads(2)
            self.processor=AutoProcessor.from_pretrained(self.model_dir,local_files_only=True,trust_remote_code=False)
            self.model=AutoModelForImageTextToText.from_pretrained(self.model_dir,local_files_only=True,trust_remote_code=False,dtype=torch.float32).eval()
        msg=[{"role":"user","content":[{"type":"image"},{"type":"text","text":question}]}]
        prompt=self.processor.apply_chat_template(msg,add_generation_prompt=True,tokenize=False)
        inputs=self.processor(text=prompt,images=[image],return_tensors="pt")
        start=time.perf_counter()
        with torch.inference_mode(): ids=self.model.generate(**inputs,max_new_tokens=max_new_tokens,do_sample=False)
        return {"answer":self.processor.batch_decode(ids[:,inputs["input_ids"].shape[-1]:],skip_special_tokens=True)[0].strip(),"seconds":round(time.perf_counter()-start,2),"warning":"Model may misread or miscount; verify important results."}
