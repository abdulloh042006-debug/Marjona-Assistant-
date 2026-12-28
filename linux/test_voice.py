import json,subprocess,sys,unittest
from pathlib import Path
from unittest.mock import patch
import voicecore as v
from composer import is_composer

BR=v.Window("123",("firefox",),"Example — Mozilla Firefox")
CHAT=v.Window("777",("chatgpt",),"ChatGPT")
DOT=v.Window("123",("firefox",),"Marjona — Mozilla Firefox")
LOGIN=v.Window("123",("firefox",),"Google Account login — Firefox")
EDITOR=v.Window("321",("mousepad",),"Untitled 1 - Mousepad")
SECRET=v.Window("321",("mousepad",),"secrets.env - Mousepad")
TERMINAL=v.Window("999",("xfce4-terminal",),"Terminal")
COMPOSER=v.Window("123",("firefox",),"ChatGPT — Mozilla Firefox","a"*64,99)
class SessionTest(unittest.TestCase):
    def make(self,w=BR):
        self.events=[];self.time=0
        self.e=v.Executor(True,w)
        self.s=v.Session(self.e,lambda *x:self.events.append(x),lambda:self.time)
        self.s.feed("Yordamchi tingla")
    def say(self,*items):
        for item in items:self.s.feed(item)
    def test_all_aliases(self):
        for action,variants in v.PHRASES.items():
            for phrase in variants:self.assertEqual(v.intent("Yordamchi "+phrase),action)
    def test_no_prefix(self):
        self.make();self.say("brauzerni yop");self.assertEqual(self.e.commands,[])
    def test_sleep(self):
        self.make();self.say("Yordamchi uxla","Yordamchi brauzerni yop");self.assertEqual(self.e.commands,[]);self.assertEqual(self.s.mode,"sleep")
    def test_wake(self):
        self.make();self.assertEqual(self.s.mode,"ready")
    def test_close_needs_confirmation(self):
        self.make();self.say("Yordamchi brauzerni o‘chir");self.assertEqual(self.s.mode,"pending");self.assertEqual(self.e.commands,[])
        self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[["wmctrl","-ic","0x7b"]]);self.assertEqual(self.s.mode,"ready")
    def test_close_cancel(self):
        self.make();self.say("Yordamchi brauzerni yop","Yordamchi bekor qil","Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_close_expired(self):
        self.make();self.say("Yordamchi brauzerni yop");self.time=26;self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_close_focus_changed(self):
        self.make();self.say("Yordamchi brauzerni yop");self.e.mock_window=v.Window("124",BR.classes,BR.title)
        self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_close_title_changed(self):
        self.make();self.say("Yordamchi brauzerni yop");self.e.mock_window=DOT;self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_dot_protected(self):
        self.make(DOT);self.say("Yordamchi brauzerni yop","Yordamchi varaqni yop","Yordamchi oynani yop");self.assertEqual(self.e.commands,[]);self.assertEqual(self.s.mode,"ready")
    def test_terminal_protected(self):
        self.make(TERMINAL);self.say("Yordamchi oynani yop","Yordamchi brauzerni yop","Yordamchi suhbatni yop");self.assertEqual(self.e.commands,[])
    def test_chatgpt_requires_target(self):
        self.make(BR);self.say("Yordamchi suhbatni yop");self.assertEqual(self.s.mode,"ready")
        self.make(CHAT);self.say("Yordamchi suhbatni yop");self.assertEqual(self.e.commands,[]);self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[["wmctrl","-ic","0x309"]])
    def test_tab_close(self):
        self.make();self.say("Yordamchi varaqni yop");self.assertEqual(self.e.commands,[])
        self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands[0][-1],"ctrl+w")
    def test_browser_nav(self):
        self.make();self.say("Yordamchi yangi varaq och","Yordamchi orqaga o't","Yordamchi oldingi varaq")
        self.assertEqual([a[-1] for a in self.e.commands],["ctrl+t","alt+Left","ctrl+shift+Tab"])
    def test_browser_nav_wrong_app(self):
        self.make(TERMINAL);self.say("Yordamchi yangi varaq och");self.assertEqual(self.e.commands,[])
    def test_protected_can_new_tab(self):
        self.make(DOT);self.say("Yordamchi yangi varaq och");self.assertEqual(self.e.commands[0][-1],"ctrl+t")
    def test_dictation_review(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","salom dunyo","Yordamchi tamom")
        self.assertEqual(self.s.pending.text,"salom dunyo");self.assertEqual(self.e.commands,[])
        self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[["xdotool","type","--window","321","--clearmodifiers","--delay","8","--file","-"]]);self.assertFalse(self.s.buffer)
    def test_editor_existing_file_rejected(self):
        self.make(SECRET);self.say("Yordamchi matn yoz");self.assertEqual(self.s.mode,"ready")
    def test_browser_generic_rejected(self):
        self.make(BR);self.say("Yordamchi matn yoz");self.assertEqual(self.s.mode,"ready")
    def test_login_rejected(self):
        self.make(LOGIN);self.say("Yordamchi matn yoz");self.assertEqual(self.s.mode,"ready")
    def test_text_protected(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","parol 123456","Yordamchi tamom","Yordamchi tasdiqlayman")
        self.assertEqual(self.e.commands,[]);self.assertEqual(self.s.buffer,"")
    def test_dictation_no_embedded_actions(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","Yordamchi brauzerni yop","oddiy gap","Yordamchi tamom");self.assertEqual(self.s.pending.text,"oddiy gap");self.assertEqual(self.e.commands,[])
    def test_dictation_cancel(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","salom","Yordamchi bekor qil","Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[]);self.assertFalse(self.s.buffer)
    def test_dictation_target_changed(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","salom","Yordamchi tamom")
        self.e.mock_window=SECRET;self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_direct_composer_verified_only(self):
        self.make(COMPOSER);self.say("Yordamchi matn yoz","salom chat","Yordamchi tamom","Yordamchi tasdiqlayman")
        self.assertEqual(self.e.commands,[["AT-SPI","insert_text","123"]])
    def test_direct_composer_token_change(self):
        self.make(COMPOSER);self.say("Yordamchi matn yoz","salom","Yordamchi tamom")
        self.e.mock_window=v.Window("123",COMPOSER.classes,COMPOSER.title,"b"*64,99)
        self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_no_atspi_rejected(self):
        self.make(v.Window("123",("firefox",),"ChatGPT"));self.say("Yordamchi matn yoz");self.assertEqual(self.s.mode,"ready")
    def test_search_review(self):
        self.make();self.say("Yordamchi internetda qidir","Toshkent ob havo","Yordamchi tamom");self.assertEqual(self.e.commands,[])
        self.say("Yordamchi tasdiqlayman");self.assertEqual(self.e.commands[0],["firefox","--new-tab","https://www.google.com/search?q=Toshkent+ob+havo"])
    def test_site_allowlist(self):
        self.make();self.say("Yordamchi sayt och","youtube","Yordamchi tamom","Yordamchi tasdiqlayman");self.assertEqual(self.e.commands[0][-1],"https://www.youtube.com/")
    def test_unknown_site_rejected(self):
        self.make();self.say("Yordamchi sayt och","javascript alert","Yordamchi tamom","Yordamchi tasdiqlayman");self.assertEqual(self.e.commands,[])
    def test_no_control_characters(self):
        self.assertEqual(v.clean_text("  alpha\n\t beta\x00 "), "alpha beta")
    def test_low_confidence_confirm(self):
        self.make();self.say("Yordamchi brauzerni yop");self.s.feed("Yordamchi tasdiqlayman",.61,.99);self.assertEqual(self.e.commands,[])
    def test_safe_adaptive_confidence(self):
        self.make();self.s.feed("Yordamchi brauzerni och",.65,.9);self.assertEqual(self.e.commands,[["firefox"]])
    def test_low_mean_dictation(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz");self.s.feed("xato matn",.2,.3);self.assertFalse(self.s.buffer)
    def test_stop_clears_stage(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","salom","Yordamchi tamom","Yordamchi to‘xta","Yordamchi tasdiqlayman");self.assertEqual(self.s.mode,"stopped");self.assertEqual(self.e.commands,[]);self.assertIsNone(self.s.pending)
    def test_dictation_timeout(self):
        self.make(EDITOR);self.say("Yordamchi matn yoz","salom");self.time=46;self.s.tick();self.assertEqual(self.s.mode,"ready");self.assertFalse(self.s.buffer)
    def test_command_line_entry(self):
        out=subprocess.check_output([sys.executable,str(Path(__file__).with_name("marjona.py")),"--window","browser","--simulate","Yordamchi tingla","Yordamchi brauzerni yop","Yordamchi tasdiqlayman"],text=True)
        self.assertEqual(json.loads(out.splitlines()[-1]),{"simulated_argv":[],"mode":"pending"})
        # Check the planned argv independently, only after the UI approval path.
        e=v.Executor(True,BR)
        live=v.Session(e,live=True)
        live.start()
        live.feed("Yordamchi brauzerni yop")
        self.assertEqual(e.commands,[])
        live.approve(live.serial)
        self.assertEqual(e.commands,[["wmctrl","-ic","0x7b"]])
class ComposerTest(unittest.TestCase):
    def good(self,**kw):
        data=dict(role="entry",focused=True,editable=True,visible=True,name="Message ChatGPT",attrs={},accessible_id="",browser=True,doc_url="https://chatgpt.com/c/example");data.update(kw)
        return is_composer(**data)
    def test_correct(self):self.assertTrue(self.good())
    def test_password(self):self.assertFalse(self.good(role="password text"))
    def test_not_focused(self):self.assertFalse(self.good(focused=False))
    def test_wrong_domain(self):self.assertFalse(self.good(doc_url="https://chatgpt.com.example.net/"))
    def test_not_composer(self):self.assertFalse(self.good(name="Email"))
    def test_id(self):self.assertTrue(self.good(name="",attrs={"id":"prompt-textarea"}))
    def test_no_domain(self):self.assertFalse(self.good(doc_url=""))
if __name__=="__main__":unittest.main(verbosity=2)
