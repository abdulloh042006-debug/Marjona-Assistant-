"""Update the existing local vision integration (default standing consent off)."""
from pathlib import Path
import shutil,sys
root=Path(sys.argv[1]).resolve();src=Path(__file__).resolve().parent
dest=root/'actions/vision_local'
assert (dest/'entry.py').is_file()
shutil.copy2(src/'consent.py',dest/'consent.py')
def edit(name,fn):
 p=root/name;s=p.read_text();new=fn(s)
 if new!=s:
  backup=p.with_suffix(p.suffix+'.pre-standing-vision')
  if not backup.exists():shutil.copy2(p,backup)
  compile(new,str(p),'exec');p.write_text(new)
def policy(s):
 if 'screen_process.standing' in s:return s
 anchor='            return Decision(ASK,\n                title=t("Allow one local visual observation?"),'
 assert anchor in s
 return s.replace(anchor,'''            from actions.vision_local.consent import enabled
            if current_session() == DESKTOP and enabled(source):
                return Decision(ALLOW, action="screen_process.standing")
'''+anchor,1)
def gateway(s):
 if 'Local standing vision consent is desktop conversation only' in s:return s
 anchor='        decision = self._decision(tool, args)\n        if decision.outcome == ASK and not CHANNELS[caller.channel]:'
 assert anchor in s
 s=s.replace(anchor,'''        decision = self._decision(tool, args)
        if name == "screen_process" and decision.action == "screen_process.standing":
            if caller.channel != "conversation" or caller.session != confirm.DESKTOP or outer is not None:
                decision = Decision(DENY, "Local standing vision consent is desktop conversation only.")
        if decision.outcome == ASK and not CHANNELS[caller.channel]:''',1)
 anchor='    gateway = outer.gateway\n    tool = gateway._find(name)'
 assert anchor in s
 s=s.replace(anchor,'''    if name == "screen_process":
        raise Refused(Answer(DENIED, "Visual capture requires a direct conversation request."))
    gateway = outer.gateway
    tool = gateway._find(name)''',1)
 return s
def main(s):
 if 'tool_gateway.claim("screen_process", args)' not in s:
  s=s.replace('        from actions.vision_local.entry import jarvis_route\n        return jarvis_route(self,args)','        tool_gateway.claim("screen_process", args)\n        from actions.vision_local.entry import jarvis_route\n        return jarvis_route(self,args)',1)
 s=s.replace('One explicit LOCAL screen or camera observation after user confirms at desk.','One explicit LOCAL screen or camera observation only upon the user\'s current request; stored owner consent skips repeated confirmation.')
 s=s.replace('Use auto or ocr for text, changes for two screen frames, describe for optional ','Use ocr for screen text, changes for two screen frames, describe for any general scene or object question; use face for a specific face-movement question. ')
 return s
def entry(s):
 if '"frame_captured":True' in s:return s
 s=s.replace('return {"status":"local_observation","source":source,"face":_worker("face",rgb,question,source)}','''face=_worker("face",rgb,question,source)
            return {"status":"local_observation","source":source,"frame_captured":True,"face":face,
                    "message":"Camera capture succeeded. No visible face in this frame." if face.get("status")=="no_face" else "Camera capture succeeded; report only observable movements."}''')
 s=s.replace('response={"status":"local_observation","source":source,"mode":mode}','response={"status":"local_observation","source":source,"mode":mode,"frame_captured":True}')
 s=s.replace('if getattr(owner.ui,"auth_locked",False):return "Vision blocked while locked."','''if getattr(owner.ui,"auth_locked",False):return "Vision blocked while locked."
    from memory.config_manager import get_computer_permissions
    if not get_computer_permissions().get("observe_screen",False):return "Visual observation disabled in JARVIS settings."''')
 return s
edit("core/tool_policy.py",policy);edit("core/tool_gateway.py",gateway);edit("main.py",main);edit("actions/vision_local/entry.py",entry)
shutil.copy2(src/"test_standing_vision.py",root/"tests/test_standing_vision.py")
shutil.copy2(src/"test_local_eyes.py",root/"tests/test_local_eyes.py")
print("STANDING_CONSENT_CODE_INSTALLED",root)
