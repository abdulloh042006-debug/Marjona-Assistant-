"""Install the local eyes source into a pinned JARVIS checkout. Idempotent."""
from pathlib import Path
import sys,shutil
src=Path(__file__).resolve().parent
dest=Path(sys.argv[1]).resolve()
target=dest/'actions/vision_local';target.mkdir(parents=True,exist_ok=True)
for n in ('__init__.py','eyes_router.py','face_expression.py','optic_diff.py','worker.py','entry.py','LICENSE-OpticMCP.txt','VLM-MANIFEST.json','smol_onnx.py','LICENSE-SmolVLM-Apache-2.0.txt'):
    shutil.copy2(src/n,target/n)
skill=dest/'skills/jarvis-local-eyes';skill.mkdir(parents=True,exist_ok=True);shutil.copy2(src/'SKILL.md',skill/'SKILL.md')
def edit(p,fn):
    p=dest/p;s=p.read_text();new=fn(s)
    if new!=s:
        b=p.with_suffix(p.suffix+'.pre-local-eyes')
        if not b.exists():shutil.copy2(p,b)
        compile(new,str(p),'exec');p.write_text(new)
def main(s):
    if 'from actions.vision_local.entry import jarvis_route' in s:return s
    start=s.index('    def _tool_screen_process(self, args: dict) -> str:')
    end=s.index('    def _tool_close_camera',start)
    s=s[:start]+'''    def _tool_screen_process(self, args: dict) -> str:
        from actions.vision_local.entry import jarvis_route
        return jarvis_route(self,args)

'''+s[end:]
    st=s.index('        "name": "screen_process",');en=s.index('        "name": "close_camera",',st)
    segment=s[st:en]
    dstart=segment.index('        "description": (');dend=segment.index('        "parameters":',dstart)
    segment=segment[:dstart]+'''        "description": (
            "One explicit LOCAL screen or camera observation after user confirms at desk. "
            "Use auto or ocr for text, changes for two screen frames, describe for optional "
            "offline semantic SmolVLM, face for observable facial movement only (camera). "
            "Do not infer emotion, identity or intent; never send raw images to the model."
        ),
'''+segment[dend:]
    segment=segment.replace('                "text": {','                "mode": {"type": "STRING", "enum": ["auto", "ocr", "changes", "describe", "face"]},\n                "text": {',1)
    return s[:st]+segment+s[en:]
def policy(s):
    if 'One local camera frame' in s:return s
    anchor='        if _asks_to_start(name, action):'
    assert anchor in s
    return s.replace(anchor,'''        if name == "screen_process" and not external:
            source = str(args.get("angle") or "screen").lower()
            mode = str(args.get("mode") or "auto").lower()
            if source not in ("screen", "camera") or mode not in ("auto", "ocr", "changes", "describe", "face"):
                return Decision(DENY, "Unknown local vision mode.")
            if source == "camera" and mode == "changes" or source == "screen" and mode == "face":
                return Decision(DENY, "Mode incompatible with source.")
            return Decision(ASK,
                title=t("Allow one local visual observation?"),
                detail=("One local camera frame; camera closes after capture. " if source == "camera" else "One screen capture (two for change mode). ")
                + "Local analysis only, no raw image upload or storage. The existing assistant reads the redacted result. No lasting approval.",
                risk=Risk.HIGH,action="screen_process."+source)
'''+anchor,1)
edit(Path('main.py'),main);edit(Path('core/tool_policy.py'),policy)
shutil.copy2(src/'test_local_eyes.py',dest/'tests/test_local_eyes.py')
shutil.copy2(src/'test_local_eyes_gateway.py',dest/'tests/test_local_eyes_gateway.py')
# Optional owner consent defaults OFF on every installation; no local profile is written.
from subprocess import run
run([sys.executable,str(src/'install_standing_consent.py'),str(dest)],check=True)
run([sys.executable,str(src/"install_camera_alias.py"),str(dest)],check=True)
print("LOCAL_EYES_INSTALLED",dest)
