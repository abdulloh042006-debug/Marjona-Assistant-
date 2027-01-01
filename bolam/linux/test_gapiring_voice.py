import hashlib,json,pathlib,tempfile,unittest
from unittest.mock import patch
import gapiring_local as g
import voice_request as v
class Tests(unittest.TestCase):
 def setUp(self):
  v._last=-1e9;v._proc=None;v._dynamic=False
 def test_text(self):
  self.assertTrue(g.text_ok("Salom! Men Bolam. O'ynaymizmi?"))
  self.assertTrue(g.text_ok("Oʻzbekcha so‘z."))
  for t in ("", "x"*141,"https://abc", "x\ny","[laugh]",'🇺🇿',"123"):self.assertFalse(g.text_ok(t))
 def test_pin(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):g.verify(d)
 def test_ram(self):
  with patch("gapiring_local.available_kib",return_value=100):
   with self.assertRaises(RuntimeError):g.synth(".", "Salom!")
 def test_cache_tamper(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/"hello.wav").write_bytes(b"bad");(p/"manifest.json").write_text(json.dumps({"hello":"different"}))
   self.assertFalse(v.request("hello",p))
 def test_cache_allowlist(self):
  self.assertFalse(v.request("../etc/passwd"))
 def test_cache_request(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d); a=b"unit-test-cache";(p/"hello.wav").write_bytes(a);(p/"manifest.json").write_text(json.dumps({"hello":hashlib.sha256(a).hexdigest()}))
   with patch("voice_request.shutil.which",return_value="/usr/bin/paplay"),patch("voice_request.subprocess.Popen") as proc:
    self.assertTrue(v.request("hello",p))
    self.assertEqual(proc.call_args.args[0][0],"/usr/bin/paplay")
    self.assertFalse(proc.call_args.kwargs["shell"])
    self.assertFalse(v.request("hello",p))
 def test_dynamic_permission(self):
  self.assertFalse(v.request_text("Salom!", "/tmp/model","/usr/bin/python3"))
 def test_dynamic_ram(self):
  with patch("gapiring_local.available_kib",return_value=1):
   self.assertFalse(v.request_text("Salom!", "/tmp/model","/usr/bin/python3",explicitly_requested=True))
if __name__=="__main__":unittest.main()
