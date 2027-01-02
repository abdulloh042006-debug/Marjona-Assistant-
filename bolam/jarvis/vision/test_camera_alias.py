"""Generic Camera labels go through the local vision approval gate, not an OS URI."""
from tests.test_tool_policy import settings,gate,jarvis
from actions.vision_local import entry,consent
from actions import open_app as action
from types import SimpleNamespace
from PIL import Image
import asyncio,io
from unittest.mock import patch
def test_camera_alias_actual_dispatch(jarvis,gate,monkeypatch,tmp_path):
    from actions import screen_processor
    c=tmp_path/'consent.json';monkeypatch.setattr(consent,'consent_path',lambda:c)
    consent.set_consent({'camera'})
    b=io.BytesIO();Image.new("RGB",(160,160)).save(b,format="PNG")
    calls=[];previews=[]
    monkeypatch.setattr(screen_processor,'_capture_camera',lambda:(calls.append(1) or b.getvalue(),'image/png'))
    monkeypatch.setattr(entry,'_worker',lambda *a,**k:{"status":"no_face"})
    jarvis.ui.show_camera_frame=previews.append
    for value in ('Camera','Kamera','Camera:','webcam'):
        request=SimpleNamespace(id="1",name="open_app",args={"app_name":value})
        result=asyncio.run(jarvis.live._execute_tool(request))
        assert result.name=="open_app"
        assert "frame_captured" in result.response["result"]
    assert calls==[1,1,1,1] and len(previews)==4 and gate.shown==[]
    consent.set_consent(())
    r=jarvis.call("open_app",app_name="Camera")
    assert "CONFIRMATION_PENDING" in r["result"] and len(calls)==4
    gate.press(False)
def test_generic_camera_cannot_open_uri(monkeypatch):
    monkeypatch.setattr(action,"_launch_and_verify",lambda *a:(_ for _ in ()).throw(AssertionError("OS launch")))
    r=action.open_app({"app_name":"Camera"})
    assert "screen_process" in r
def test_linux_no_xdg_for_bare_unknown(monkeypatch):
    from subprocess import CompletedProcess
    commands=[]
    monkeypatch.setattr(action.shutil,"which",lambda n:None)
    monkeypatch.setattr(action,"_desktop_search",lambda n:False)
    def fake(cmd,**kw):commands.append(cmd);return CompletedProcess(cmd,1)
    monkeypatch.setattr(action.subprocess,"run",fake)
    assert not action._launch_linux("DefinitelyNotAnInstalledApp")
    assert not any(c[0]=="xdg-open" for c in commands)
def test_alias_exact_not_other_application():
    for v in ("camera"," Camera: ","kamera","webcam","Камера"):assert entry.camera_alias(v)
    for v in ("Cheese","OBS Studio","Camera Roll","/home/user/camera.jpg","https://camera.example"):assert not entry.camera_alias(v)
