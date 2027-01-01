"""Optional JARVIS pipeline provider. Does not alter Gemini Live/Aoede settings."""
from __future__ import annotations
import asyncio, os, pathlib, subprocess, sys
from .base import Field
# The worker is a separate process which releases memory after each short utterance.
from .gapiring_local import text_ok, available_kib, PIN
class GapiringTTS:
    caps={"audio_out":True}
    def __init__(self,cfg):
        self.root=pathlib.Path(cfg.get("model_dir") or "")
        self.python=pathlib.Path(cfg.get("python_path") or "")
        self.last_voice="f1"
        self.lock=asyncio.Lock()
    async def speak(self,text,voice="",language=""):
        if voice not in ("","f1") or language not in ("","uz","uz-UZ"):raise ValueError("Gapiring f1 Uzbek only")
        if not text_ok(text):raise ValueError("Gapiring: expected Uzbek Latin text, max 140 chars")
        if not ready_config(self.root,self.python):raise RuntimeError("Gapiring Large setup or RAM not ready")
        async with self.lock:
            env={**os.environ,"ORT_DISABLE_TELEMETRY":"1","HF_HUB_OFFLINE":"1"}
            # No downloads or credentials are requested by the worker.
            p=await asyncio.create_subprocess_exec(str(self.python),str(pathlib.Path(__file__).with_name("gapiring_local.py")),str(self.root),stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,env=env)
            try:
                pcm,_=await asyncio.wait_for(p.communicate(text.encode("utf-8")),timeout=45)
                if p.returncode or not pcm or len(pcm)>960_000 or len(pcm)%2:
                    raise RuntimeError("Gapiring synthesis failed")
                for pos in range(0,len(pcm),9600):yield pcm[pos:pos+9600]
            finally:
                if p.returncode is None:p.kill();await p.wait()
def ready_config(root,python):
    try:
        return root.is_absolute() and python.is_absolute() and python.is_file() and all((root/n).is_file() for n in PIN) and available_kib()>=1_572_864
    except OSError:return False
def ready(cfg):return ready_config(pathlib.Path(cfg.get("model_dir") or ""),pathlib.Path(cfg.get("python_path") or ""))
def available():return True
PROVIDER={
"id":"gapiring_large","kind":"tts","label":"Gapiring Large v2 f1 (Uzbek)",
"hint":"Offline, female Uzbek, optional; separate local runtime required",
"requires":(),"catalog":({"id":"gapiring_large","label":"Gapiring Large v2 f1","note":"Offline Uzbek; preinstalled INT8 model","local":True,"values":{"voice":"f1"}},),
"needs":(Field("model_dir","Pinned Gapiring model directory",kind="path"),Field("python_path","Python environment executable",kind="path")),
"caps":{"audio_out":True},"factory":GapiringTTS}
