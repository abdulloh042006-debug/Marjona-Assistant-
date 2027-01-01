"""Exercise the real JARVIS dispatcher and confirmation gate with test-only frames."""
from types import SimpleNamespace
from PIL import Image,ImageDraw,ImageFont
from tests.test_tool_policy import settings,gate,jarvis
def test_actual_screen_gateway(jarvis,gate,monkeypatch):
    import plugins._screen_eyes as eyes
    calls=[]
    im=Image.new("RGB",(960,500),"white")
    ImageDraw.Draw(im).text((50,80),"Order: 54721",font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",56),fill="black")
    def fake():
        calls.append("capture");return SimpleNamespace(image=im)
    monkeypatch.setattr(eyes,"capture",fake)
    result=jarvis.call("screen_process",angle="screen",mode="ocr",text="Order number")
    assert "CONFIRMATION_PENDING" in result["result"]
    assert calls==[]
    reply=gate.press(True)
    assert calls==["capture"]
    assert "54721" in reply and "LOCAL_VISION_OBSERVATION" in reply
    assert "inline_data" not in reply
def test_actual_camera_gateway_decline_then_approve(jarvis,gate,monkeypatch):
    import io
    from actions import screen_processor
    from actions.vision_local import entry
    b=io.BytesIO();Image.new("RGB",(160,160)).save(b,format="PNG")
    calls=[]
    def fake():
        calls.append("camera");return b.getvalue(),"image/png"
    monkeypatch.setattr(screen_processor,"_capture_camera",fake)
    monkeypatch.setattr(entry,"_worker",lambda *a,**k:{"status":"no_face"})
    req=dict(angle="camera",mode="face",text="Visible face movements")
    assert "CONFIRMATION_PENDING" in jarvis.call("screen_process",**req)["result"]
    assert calls==[]
    gate.press(False)
    assert calls==[]
    assert "CONFIRMATION_PENDING" in jarvis.call("screen_process",**req)["result"]
    assert calls==[]
    result=gate.press(True)
    assert calls==["camera"] and "no_face" in result
    # A second camera request cannot inherit the first approval.
    assert "CONFIRMATION_PENDING" in jarvis.call("screen_process",**req)["result"]
    assert calls==["camera"]
    gate.press(False)
