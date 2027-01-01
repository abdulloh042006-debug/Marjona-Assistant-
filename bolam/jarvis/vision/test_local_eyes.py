import unittest,os,json,io
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
import numpy as np
from pathlib import Path
from actions.vision_local import entry,eyes_router,optic_diff
def image(amount="125000"):
    im=Image.new("RGB",(1200,600),"white")
    d=ImageDraw.Draw(im);font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",48)
    for i,t in enumerate(("System status: ONLINE","Order: 54721","Balance: "+amount+" UZS")):d.text((70,70+i*130),t,font=font,fill="black")
    return im
class TestEyes(unittest.TestCase):
    def test_consent_off(self):
        def no():raise AssertionError("capture called")
        self.assertEqual(entry.analyze(no)["status"],"not_authorized")
    def test_ocr(self):
        a=np.asarray(image());r=eyes_router.ocr(a,authorized=True,language="eng+uzb")
        self.assertIn("125000",r)
        self.assertIn("54721",r)
    def test_exact_and_optic(self):
        a=np.asarray(image());b=np.asarray(image("135000"))
        self.assertTrue(eyes_router.compare(a,a,authorized=True)["identical"])
        self.assertFalse(eyes_router.compare(a,b,authorized=True)["identical"])
        self.assertGreater(optic_diff.motion(a,b,authorized=True)["mse"],0)
        self.assertFalse(optic_diff.motion(a,a,authorized=True)["motion_detected"])
    def test_mode_change(self):
        a,b=image(),image("135000")
        nextframe=iter((a,b))
        r=entry.analyze(lambda:next(nextframe),authorized=True,mode="changes")
        self.assertIn("125000",r["ocr"]);self.assertIn("135000",r["ocr_after"])
        self.assertGreater(r["exact_change"]["changed_pixels"],0)
    def test_redact(self):
        self.assertNotIn("hunter2",entry.redact("password: hunter2\nOrder 54721"))
        self.assertNotIn("me@example.com",entry.redact("me@example.com"))
    def test_camera(self):
        with patch.object(entry,"_worker",return_value={"status":"no_face"}) as w:
            r=entry.analyze(lambda:Image.new("RGB",(200,200)),authorized=True,source="camera")
            self.assertEqual(r["face"]["status"],"no_face");self.assertEqual(w.call_args.args[0],"face")
    def test_no_camera_diff(self):
        self.assertEqual(entry.analyze(lambda:None,authorized=True,source="camera",mode="changes")["status"],"invalid_request")
    def test_vlm_gate(self):
        with patch.object(entry,"available_kib",return_value=20):
            r=entry._worker("describe",np.asarray(image()),"What?", "screen")
            self.assertEqual(r["status"],"unavailable")
    def test_live_route_no_image_upload(self):
        from types import SimpleNamespace
        with patch("plugins._screen_eyes.capture",return_value=SimpleNamespace(image=image())), patch("memory.config_manager.get_computer_permissions",return_value={"observe_screen":True}):
            result=entry.jarvis_route(SimpleNamespace(ui=SimpleNamespace(auth_locked=False)),{"angle":"screen","mode":"ocr"})
            self.assertIn("125000",result);self.assertNotIn("inline_data",result)
    def test_policy_asks_once(self):
        from core.tool_policy import evaluate,ASK,DENY
        from core.confirm import Risk
        with patch("core.tool_policy._settings",return_value=({"mode":"agent"},{"observe_screen":True})):
            for angle,mode in (("camera","face"),("screen","ocr"),("screen","describe")):
                d=evaluate("screen_process",{"angle":angle,"mode":mode})
                self.assertEqual(d.outcome,ASK);self.assertEqual(d.risk,Risk.HIGH);self.assertIsNone(d.trust)
            self.assertEqual(evaluate("screen_process",{"angle":"camera","mode":"changes"}).outcome,DENY)
        with patch("core.tool_policy._settings",return_value=({"mode":"agent"},{"observe_screen":False})):
            self.assertEqual(evaluate("screen_process",{"angle":"camera"}).outcome,DENY)
    def test_face_blank(self):
        r=entry._worker("face",np.zeros((256,256,3),dtype=np.uint8),"","camera")
        self.assertEqual(r["status"],"no_face",r)
if __name__=="__main__":unittest.main()
