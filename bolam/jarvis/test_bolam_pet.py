import ast
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bolam_pet as pet

class Tests(unittest.TestCase):
    def test_static_metadata(self):
        node = next(n for n in ast.parse(Path(pet.__file__).read_text()).body
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PLUGIN" for t in n.targets))
        meta = ast.literal_eval(node.value)
        self.assertEqual(meta["name"], "bolam_pet")
        self.assertEqual(set(meta["parameters"]["properties"]["intent"]["enum"]), set(pet.RESPONSES))

    def test_all_intents(self):
        with tempfile.TemporaryDirectory() as home:
            for intent, (mood, phrases) in pet.RESPONSES.items():
                event = pet.write_event(intent, home=home, now=1234, choose=lambda p:p[0])
                result = json.loads((Path(home)/".bolam-bridge/event.json").read_text(encoding="utf8"))
                self.assertEqual(result,event)
                self.assertEqual(result["mood"], mood)
                self.assertEqual(result["text"],phrases[0])
                self.assertEqual(result["created_at"],1234)
                self.assertEqual(result["version"],1)
                self.assertLessEqual(len(result["text"]),120)
            self.assertEqual(len(list((Path(home)/".bolam-bridge").iterdir())),1)

    def test_invalid_no_file(self):
        with tempfile.TemporaryDirectory() as home:
            with patch.object(pet.Path,"home", return_value=Path(home)):
                for invalid in ["../../delete", "rm -rf", None, [], {}]:
                    self.assertIn("tanlang",pet.run({"intent":invalid}))
            self.assertFalse((Path(home)/".bolam-bridge").exists())

    def test_run_real_entry(self):
        with tempfile.TemporaryDirectory() as home:
            with patch.object(pet.Path,"home",return_value=Path(home)):
                result = pet.run({"intent":"grumpy","path":"outside.json","text":"malicious"})
            self.assertIn("navbatga",result)
            event = json.loads((Path(home)/".bolam-bridge/event.json").read_text(encoding="utf8"))
            self.assertIn(event["text"],pet.RESPONSES["grumpy"][1])
            self.assertFalse((Path(home)/"outside.json").exists())

    def test_latest_event_unique(self):
        with tempfile.TemporaryDirectory() as home:
            a=pet.write_event("greet",home=home); b=pet.write_event("greet",home=home)
            self.assertNotEqual(a["id"],b["id"])
            self.assertEqual(json.loads((Path(home)/".bolam-bridge/event.json").read_text())["id"],b["id"])

    def test_symlink_folder_rejected(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as other:
            (Path(home)/".bolam-bridge").symlink_to(other,target_is_directory=True)
            with self.assertRaises(OSError): pet.write_event("greet",home=home)
            self.assertFalse((Path(other)/"event.json").exists())

if __name__=="__main__": unittest.main()
