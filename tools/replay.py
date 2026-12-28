#!/usr/bin/env python3
"""Linux helper for the Windows grammar and gate regression. No audio devices.
Accept base64-encoded synthetic blocks on stdin. Never execute a command.
"""
from pathlib import Path
import base64, hashlib, importlib.util, json, sys
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("vosk_binding",root/"build/vosk.py")
vosk=importlib.util.module_from_spec(spec)
spec.loader.exec_module(vosk)
lib=root/"build/runtime/libvosk.so"
assert hashlib.sha256(lib.read_bytes()).hexdigest()=="85c4654de3acdeb99abab86eeb2a6e603927d37089597c0fcc33d8638dc2ccaf"
vosk.SetLogLevel(-1)
model=vosk.Model(str(root/"build/runtime/model"))
grammar=json.dumps(json.loads((root/"windows/commands.json").read_text())["grammar"],ensure_ascii=False)
output=[]
for encoded in json.load(sys.stdin):
    data=base64.b64decode(encoded,validate=True)
    if len(data)>256000:raise ValueError("oversized fixture")
    r=vosk.KaldiRecognizer(model,16000,grammar)
    r.SetWords(True)
    r.AcceptWaveform(data)
    output.append(json.loads(r.FinalResult()))
json.dump(output,sys.stdout,ensure_ascii=False)
