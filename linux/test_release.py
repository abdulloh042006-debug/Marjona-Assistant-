"""Live-session safety and compatibility tests. No system access."""
import array,json,math,unittest
from unittest.mock import patch
import marjona as m,voicecore as v
from composer import is_composer
EDITOR=v.Window("321",("mousepad",),"Untitled 1 - Mousepad",pid=123)
BROWSER=v.Window("81",("firefox",),"Example — Mozilla Firefox",pid=733)
class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.now=0;self.events=[]
        self.e=v.Executor(True,EDITOR)
        self.s=v.Session(self.e,lambda *x:self.events.append(x),lambda:self.now,live=True)
        self.s.start()
    def say(self,*texts):
        for text in texts:self.s.feed(text)
    def confirm(self):self.s.approve(self.s.serial)
    def test_one_button_ready(self):
        self.say("Yordamchi, kalkulyatorni och")
        self.assertEqual(self.e.commands,[["galculator"]])
    def test_optional_wake(self):
        self.say("Yordamchi tingla","Yordamchi hisoblagichni och")
        self.assertEqual(self.e.commands,[["galculator"]])
    def test_sleep_blocks(self):
        self.say("Yordamchi uxla","Yordamchi kalkulyatorni och")
        self.assertFalse(self.e.commands)
        self.say("Yordamchi tingla","Yordamchi kalkulyator och")
        self.assertEqual(self.e.commands,[["galculator"]])
    def test_cyrillic(self):
        self.assertEqual(v.intent("Ёрдамчи, ҳисоблагични оч"),"calculator")
    def test_polite(self):
        for t in ("menga iltimos kalkulyatorni ochib bering","iltimos hisoblagichni ochib ber","kalkulyatorni ochib bera olasizmi"):
            self.assertEqual(v.intent("yordamchi "+t),"calculator")
    def test_extended_polite(self):
        for text in ["Yordamchi, men uchun kalkulyatorni ochib bera olasizmi iltimos?",
                     "Marjona, iltimos men uchun hisoblagichni ochib bersangiz bo‘ladimi?",
                     "Yordamchi, hozir menga kalkulyatorni ochib berolasizmi?"]:
            self.assertEqual(v.intent(text),"calculator")
        self.assertIsNone(v.intent("Yordamchi, men uchun kalkulyatorni ochma"))
    def test_phonetic(self):
        self.assertEqual(v.accepted_intent("yordamchi kal kul ya tor och",.49,.91),"calculator")
        self.assertIsNone(v.accepted_intent("yordamchi kal kul ya tor",.99,.99))
    def test_non_finite(self):
        for n in (math.inf,math.nan,-.1,1.2):
            self.assertIsNone(v.accepted_intent("yordamchi hisoblagichni och",n))
    def test_negative_controls(self):
        for t in ("tasdiqlamayman","ochma","yopmang","terminalni och","fayllarni o‘chir","yozma","xabarni yubor","kalkulyatorni och; rm","[unk] kalkulyatorni och"):
            self.assertIsNone(v.intent("yordamchi "+t))
    def test_no_unprefixed(self):
        self.say("kalkulyatorni och","bugun havo yaxshi")
        self.assertFalse(self.e.commands)
    def test_same_order_2_steps(self):
        self.say("yordamchi hisoblagich va fayllarni och")
        self.assertFalse(self.e.commands);self.confirm()
        self.assertEqual(self.e.commands,[["galculator"],["thunar"]])
    def test_no_partial_invalid_plan(self):
        self.say("yordamchi hisoblagichni och va terminalni och")
        self.assertIsNone(self.s.pending);self.assertFalse(self.e.commands)
    def test_firefox_blank(self):
        self.say("yordamchi brauzer och keyin yangi varaq och")
        self.assertFalse(self.e.commands);self.confirm()
        self.assertEqual(self.e.commands,[["firefox","--new-tab","about:blank"]])
    def test_editor_plan_and_punctuation(self):
        self.say("Yordamchi muharrir och keyin matn yoz")
        self.assertFalse(self.e.commands);self.confirm()
        self.say("Salom xato","Yordamchi oxirgi so‘zni o‘chir","Yordamchi vergul","O‘zbekiston","Yordamchi nuqta","Yordamchi tamom")
        self.assertEqual(self.s.pending.text,"Salom, O‘zbekiston.")
        self.assertEqual(len(self.e.commands),1)
    def test_dictation_remains_text(self):
        self.say("yordamchi matn yoz","yordamchi fayllarni och")
        self.assertFalse(self.e.commands);self.assertEqual(self.s.mode,"dictation")
    def test_question(self):
        self.say("yordamchi matn yoz","Salom","yordamchi savol belgisi")
        self.assertEqual(self.s.buffer,"Salom?")
    def test_draft_clear(self):
        self.say("yordamchi matn yoz","bugun","yordamchi boshidan yoz")
        self.assertEqual(self.s.buffer,"")
    def test_dictation_length(self):
        self.say("yordamchi matn yoz","a"*401)
        self.assertFalse(self.s.buffer);self.assertFalse(self.e.commands)
    def test_stale_click(self):
        self.say("yordamchi oynani yop");n=self.s.serial
        self.s.manual_cancel();self.say("yordamchi oynani yop")
        self.s.approve(n);self.s.approve(True)
        self.assertFalse(self.e.commands)
    def test_live_speech_not_confirmation(self):
        self.say("yordamchi oynani yop","yordamchi tasdiqlamayman","yordamchi tasdiqlayman","yordamchi ha bajar")
        self.assertEqual(self.s.mode,"pending");self.assertFalse(self.e.commands)
    def test_timeout(self):
        self.say("yordamchi oynani yop");self.now=26;self.confirm()
        self.assertFalse(self.e.commands);self.assertEqual(self.s.mode,"ready")
    def test_stop_cancels(self):
        self.say("yordamchi oynani yop","yordamchi to‘xta")
        self.confirm();self.assertFalse(self.e.commands);self.assertEqual(self.s.mode,"stopped")
    def test_changed_pid(self):
        self.say("yordamchi oynani yop")
        self.e.mock_window=v.replace(EDITOR,pid=125);self.confirm()
        self.assertFalse(self.e.commands)
    def test_never_existing_named_file(self):
        self.e.mock_window=v.replace(EDITOR,title="draft.txt - Mousepad")
        self.say("yordamchi matn yoz")
        self.assertEqual(self.s.mode,"ready")
    def test_secret_filter(self):
        for t in ("parolim","login","sms kodi","maxfiy kalit","1 2 3 4 5 6"):
            self.assertTrue(v.sensitive(t))
    def test_search_only_with_button(self):
        self.say("yordamchi internetda qidir","Samarqand ob havo","yordamchi tamom","yordamchi ha bajar")
        self.assertFalse(self.e.commands);self.confirm()
        self.assertEqual(self.e.commands,[["firefox","--new-tab","https://www.google.com/search?q=Samarqand+ob+havo"]])
    def test_screenshot_region_only(self):
        self.say("yordamchi skrinshot ol")
        self.assertFalse(self.e.commands);self.confirm()
        self.assertEqual(self.e.commands,[["xfce4-screenshooter","-r","-c"]])
    def test_close_last_bound(self):
        self.s.remember("editor",EDITOR);self.e.mock_window=BROWSER
        self.say("Yordamchi uni yop");self.assertIsNone(self.s.pending)
    def test_repeat_20s(self):
        self.say("yordamchi tepaga","yordamchi yana")
        self.now=21;self.say("yordamchi yana")
        self.assertEqual(len(self.e.commands),2)
    def test_do_not_repeat_launch(self):
        self.say("yordamchi fayllarni och","yordamchi yana")
        self.assertEqual(len(self.e.commands),1)
    def test_repeat_wrong_target(self):
        self.e.mock_window=BROWSER;self.say("Yordamchi pastga sur")
        self.e.mock_window=EDITOR;self.say("Yordamchi yana")
        self.assertEqual(len(self.e.commands),1)
    def test_composer_origin(self):
        for url in ("https://chatgpt.com/login","https://chatgpt.com:444/","https://a@chatgpt.com/","http://chatgpt.com/","https://chatgpt.com/auth/"):
            self.assertFalse(is_composer("entry",True,True,True,"Message ChatGPT",{},"",True,url))
    def test_desktop_window_never_trusted(self):
        self.assertFalse(v.trusted_process(v.Window("8",("xfce4-terminal",),"A",pid=10)))
    def test_status_no_commands(self):
        self.say("Yordamchi soat necha","Yordamchi bugun qaysi kun","Yordamchi meni eshityapsanmi")
        self.assertFalse(self.e.commands);self.assertTrue(any("eshityapman" in x for k,x in self.events if k=="status"))
    def test_preview_omits_title(self):
        self.e.mock_window=v.replace(BROWSER,title="Private example — Mozilla Firefox")
        self.say("Yordamchi oynani yop")
        self.assertTrue(self.s.pending)
        self.assertNotIn("Private example",str(self.events))
    def test_meter_clipping(self):
        level,msg=m.Meter().update(array.array("h",[32767,-32768]*1000).tobytes())
        self.assertGreater(level,.95);self.assertIn("baland",msg)
    def test_meter_silence(self):
        meter=m.Meter()
        for _ in range(30):level,msg=meter.update(bytes(4000))
        self.assertEqual(level,0.);self.assertIn("past",msg)
    def test_meter_normal(self):
        level,msg=m.Meter().update(array.array("h",[3500,-3500]*1000).tobytes())
        self.assertTrue(0<level<1);self.assertEqual(msg,"Signal bor")
    def test_drop_flags(self):
        self.assertTrue(all(m.stream_error(x) for x in (b"overflow",b"DROPPED",b"XRun",b"Discontinuity")))
        self.assertFalse(m.stream_error(b""))
    def test_split_drop_flag(self):
        h=m.StreamHealth();h.check(b"Time 2.1 s Over")
        with self.assertRaises(RuntimeError):h.check(b"flow")
    def test_sampling_stall_and_delay(self):
        h=m.StreamHealth();h.sample(.25);h.sample(.18);h.sample(.77)
        self.assertEqual(h.summary(),{"blocks":3,"late":1})
        gate=m.CommandOnset()
        for _ in range(10):self.assertFalse(gate.feed(bytes(4000)))
        self.assertLessEqual(len(gate.tail),6400)
        first=gate.feed(array.array("h",[1200,-1000]*1000).tobytes())
        self.assertEqual(len(first),4000);self.assertTrue(gate.started)
        self.assertLessEqual(len(gate.remaining),6400)
        gate.reset();self.assertFalse(gate.started or gate.tail or gate.remaining)
        with self.assertRaises(RuntimeError):h.sample(4.1)
    def test_wake_feedback(self):
        self.s.feed("yordamchi tingla",.9,.93)
        self.assertIn(("status","Uyg‘otish buyrug‘i tanildi. Buyruq ayting."),self.events)
        self.assertIn(("score",93),self.events);self.assertFalse(self.e.commands)
    def test_untrusted_window_no_exec(self):
        self.e.mock_window=v.Window("3",("xfce4-terminal",),"Terminal",pid=12)
        for text in ("yordamchi uni yop","yordamchi oynani yop","yordamchi matn yoz","yordamchi pastga sur"):
            self.s.feed(text);self.assertIsNone(self.s.pending);self.assertFalse(self.e.commands)
    def test_start_does_not_spawn(self):
        import queue
        with patch("subprocess.Popen") as p:
            h=m.Listener(m.MODEL,queue.Queue());h.stop();p.assert_not_called()
    def test_grammar_negatives_counted_separately(self):
        class Model:
            def vosk_model_find_word(self,w):return 1
        grammar=v.grammar_for(Model())
        self.assertEqual({v.intent(x) for x in grammar if v.intent(x)},set(v.PHRASES))
        self.assertTrue(any("ochma" in x for x in grammar))
        self.assertIsNone(v.intent("yordamchi brauzerni ochma"))
    def rec(self,t,c=.96):return {"text":t,"result":[{"word":w,"conf":c} for w in t.split()]}
    def test_short_open_has_no_second_pass(self):
        r=self.rec("yordamchi kal kul ya tor och")
        self.assertEqual(m.command_review(r,lambda:self.fail("second pass")),(r,False))
    def test_uncertain_app_never_auto_launched(self):
        self.s.feed("yordamchi kal kul ya tor och",review=True)
        self.assertEqual(self.s.pending.action,"calculator");self.assertFalse(self.e.commands)
        self.say("yordamchi tasdiqlayman");self.assertFalse(self.e.commands)
        self.confirm();self.assertEqual(self.e.commands,[["galculator"]])
    def test_long_phrases_require_click(self):
        for item in ("hisoblagich ochib ber","muharrir ochib ber","brauzerni ochib ber","fayllarni ochib ber","suhbatni och"):
            self.say("yordamchi "+item);self.assertIsNotNone(self.s.pending)
            self.assertFalse(self.e.commands);self.s.manual_cancel()
    def test_ambiguous_compound_rejected(self):
        a=self.rec("yordamchi hisoblagich ochib ber",.71)
        self.assertEqual(m.command_review(a,lambda:{}),({},False))
        self.assertEqual(m.command_review(a,lambda:self.rec("yordamchi brauzerni och")),({},False))
    def test_recovered_plan_has_approval(self):
        a=self.rec("yordamchi muharrir ochib ber")
        b=self.rec("yordamchi muharrir och keyin matn yoz")
        r,review=m.command_review(a,lambda:b)
        self.assertTrue(review);self.s.feed(r["text"],review=review)
        self.assertEqual(self.s.pending.action,"editor+dictate");self.assertFalse(self.e.commands)
    def test_nothing_guessed_on_rejection(self):
        for item in ("hisoblagichni ochma","terminalni och","brauzerni yopma","parolni yoz","[unk]","fayllarni och va terminalni och"):
            r,review=m.command_review(self.rec("yordamchi "+item),lambda:self.fail("unexpected replay"))
            self.assertNotIn(m.command_key(r),v.LAUNCH_ACTIONS);self.assertFalse(review)
    def test_no_truncation_of_plan(self):
        a=self.rec("yordamchi muharrir och keyin matn yoz",.4)
        self.assertEqual(m.command_review(a,lambda:self.rec("yordamchi muharrir och")),({},False))
        mixed=self.rec("yordamchi hisoblagich och va fayllarni och va yana")
        self.assertEqual(m.command_review(mixed,lambda:self.rec("yordamchi hisoblagich och")),({},False))
    def test_review_grammar_keeps_rejection_choices(self):
        class Model:
            def vosk_model_find_word(self,w):return 1
        all_words=json.dumps(v.grammar_for(Model()))
        choices,lead=m.review_grammar(all_words,"yordamchi muharrir ochib ber")
        names=set(json.loads(choices))
        self.assertIn("[unk]",names);self.assertIn("yordamchi ochma",names)
        self.assertIn("yordamchi muharrir och keyin matn yoz",names)
        self.assertNotIn("marjon muharrir och",names);self.assertNotIn("yordamchi tasdiqlayman",names)
        self.assertEqual(lead,3200)
    def test_weak_complete_plan_always_staged(self):
        self.s.feed("yordamchi muharrir och keyin matn yoz",.51,.89)
        self.assertEqual(self.s.pending.action,"editor+dictate");self.assertFalse(self.e.commands)
        self.say("Yordamchi tasdiqlayman");self.assertFalse(self.e.commands)
    def test_no_second_pass_approval(self):
        r,review=m.command_review(self.rec("yordamchi hisoblagich"),lambda:self.rec("yordamchi tasdiqlayman"))
        self.assertFalse(review);self.assertIsNone(m.command_key(r))
    def test_disallow_recovered_repeat(self):
        r,_=m.command_review(self.rec("yordamchi ber"),lambda:self.rec("yordamchi yana"))
        self.assertIsNone(m.command_key(r))
    def test_too_long_no_replay(self):
        self.assertFalse(m.second_pass(None,None,bytes(16000*2*7+1)))
        self.assertFalse(m.second_pass(None,None,b""))
    def test_voice_confirmation_no_approval_badge(self):
        self.say("yordamchi tasdiqlayman");self.assertNotIn(("heard","Tasdiqlash"),self.events)
        self.assertFalse(self.e.commands)
    def test_no_recovered_launch_from_unrelated_words(self):
        r,_=m.command_review(self.rec("bugun havo yaxshi"),lambda:self.fail("unexpected replay"))
        self.assertFalse(r)
    def test_low_score_primary_needs_matches(self):
        weak=self.rec("yordamchi hisoblagich och",.45)
        r,review=m.command_review(weak,lambda:self.rec("yordamchi hisoblagichni och"))
        self.assertTrue(review);self.assertEqual(m.command_key(r),"calculator")
    def tone(self,n=15):return array.array("h",[1500,-1500]*160*n).tobytes()
    def test_natural_pause_one_turn(self):
        gate=m.CommandTurns()
        packets=gate.feed(bytes(32000)+self.tone()+bytes(640*31)+self.tone()+bytes(32000))
        self.assertEqual(len(packets),1)
        self.assertEqual(packets[0],bytes(9600)+self.tone()+bytes(640*31)+self.tone()+bytes(9600))
    def test_two_turns(self):
        gate=m.CommandTurns()
        self.assertEqual(gate.feed((self.tone()+bytes(32000))*2),[bytes(9600)+self.tone()+bytes(9600)]*2)
    def test_noise_budget(self):
        gate=m.CommandTurns()
        self.assertEqual(gate.feed(bytes(32000)+self.tone(410)+bytes(32000)),[None])
        self.assertFalse(gate.samples)
        self.assertEqual(len(gate.feed(self.tone()+bytes(32000))),1)
    def test_short_impulse_and_tail(self):
        gate=m.CommandTurns()
        self.assertEqual(gate.feed(self.tone(2)+bytes(64000)),[])
        self.assertFalse(gate.samples);self.assertLessEqual(len(gate.tail),gate.PREROLL)
    def test_transport_chunks_identical(self):
        audio=bytes(13728)+self.tone()+bytes(19840)+self.tone()+bytes(35200)
        packets=m.CommandTurns().feed(audio)
        for n in (319,640,4000,8192):
            gate=m.CommandTurns();seen=[]
            for i in range(0,len(audio),n):seen.extend(gate.feed(audio[i:i+n]))
            self.assertEqual(packets,seen)
    def test_no_verb_no_app_fallback(self):
        for sentence in ("yordamchi kal kul ya torni","yordamchi hisoblagich","yordamchi hisoblagichni ochma","yordamchi kal kul ya tor ochib","yordamchi hisoblagichni och va"):
            self.assertEqual(m.command_review(self.rec(sentence),lambda:self.fail("no replay for incomplete request")),({},False))
            self.s.feed(sentence,.49,.80,review=True)
            self.assertIsNone(self.s.pending);self.assertFalse(self.e.commands)
    def test_only_review_if_low(self):
        self.s.feed("Yordamchi hisoblagichni och",.50,.8,review=True)
        self.assertEqual(self.s.pending.action,"calculator")
        self.say("Yordamchi tasdiqlamayman","Yordamchi tasdiqlayman")
        self.assertFalse(self.e.commands);self.confirm();self.assertEqual(self.e.commands,[["galculator"]])
    def test_review_not_for_other_actions(self):
        for sentence in ("yordamchi oynani yop","yordamchi matn yoz","yordamchi internetda izla","hisoblagichni och","yordamchi terminalni och","yordamchi hisoblagichni ochma"):
            self.assertIsNone(v.review_only_launch(sentence,.47,.95))
        for score in (.3,1.01,float("nan")):self.assertIsNone(v.review_only_launch("yordamchi hisoblagichni och",score,.95))
    def test_unrecognized_retry_without_discarding_target(self):
        self.s.offer_dictation();self.assertFalse(self.e.commands);self.confirm()
        self.s.manual_finish()
        self.assertEqual(self.s.mode,"dictation");self.assertEqual(self.s.capture,("dictate",EDITOR))
        self.assertFalse(self.s.pending);self.assertEqual(len(self.e.commands),1)
    def test_dictation_retry_reject_old_approval(self):
        self.s.offer_dictation();self.confirm()
        self.say("birinchi","yordamchi tamom")
        old=self.s.serial;self.s.retry(True);self.assertIsNotNone(self.s.pending)
        self.s.retry(old);self.assertFalse(self.s.buffer);self.assertIsNone(self.s.pending)
        self.say("ikkinchi","yordamchi tamom")
        self.assertEqual(self.s.pending.text.casefold(),"ikkinchi")
        self.s.approve(old);self.assertEqual(len(self.e.commands),1)
        self.confirm();self.assertEqual(len(self.e.commands),2)
    def test_wrong_and_expired_retry(self):
        self.say("yordamchi oynani yop");self.s.retry(self.s.serial)
        self.assertEqual(self.s.pending.action,"close_window");self.s.manual_cancel()
        self.say("yordamchi matn yoz","bugun","yordamchi tamom")
        self.now=27;self.s.retry(self.s.serial)
        self.assertEqual(self.s.mode,"ready");self.assertFalse(self.e.commands)
    def test_newdraft_never_overrides_pending_review(self):
        self.say("yordamchi oynani yop")
        self.s.offer_dictation();self.assertEqual(self.s.pending.action,"close_window")
        self.s.manual_cancel();self.say("yordamchi uxla");self.s.offer_dictation()
        self.assertEqual(self.s.mode,"sleep");self.assertFalse(self.e.commands)
    def pipes(self):
        import os,queue,types
        events=queue.Queue();listener=m.Listener(None,events)
        def pair():
            r,w=os.pipe();file=os.fdopen(r,"rb",0)
            self.addCleanup(file.close);self.addCleanup(os.close,w)
            return file,w
        stdout,data=pair();stderr,flags=pair()
        listener.p=types.SimpleNamespace(stdout=stdout,stderr=stderr,poll=lambda:0)
        return listener,events,data,flags
    def test_async_reader(self):
        import os,queue,threading
        listener,events,data,flags=self.pipes();q=queue.Queue(2)
        t=threading.Thread(target=listener.pump,args=(q,),daemon=True);t.start()
        try:
            os.write(data,bytes(2500));os.write(data,bytes(1500))
            self.assertEqual(q.get(timeout=2)[1],bytes(4000))
            self.assertEqual(events.get(timeout=2),("stream",{"blocks":1,"late":0}))
            self.assertEqual(events.get(timeout=2)[0],"level")
            os.write(flags,b"overrun");t.join(2)
            self.assertTrue(listener.stopping.is_set());self.assertEqual(events.get(timeout=1)[0],"status")
        finally:listener.stop();t.join(1)
    def test_async_backpressure_stops(self):
        import os,queue
        listener,events,data,flags=self.pipes();q=queue.Queue(1)
        q.put("full");os.write(data,bytes(4000));listener.pump(q)
        self.assertTrue(listener.stopping.is_set());self.assertEqual(q.get(),"full")
        self.assertIn("navbati",events.get()[1])
    def test_tail_rejects_unheard_negation(self):
        r=self.rec("yordamchi hisoblagichni och")
        r["result"][-1]["end"]=1.51
        self.assertFalse(m.complete_audio(r,bytes(64000)))
        r["result"][-1]["end"]=1.71
        self.assertTrue(m.complete_audio(r,bytes(64000)))
        for bad in [float("nan"),-2,0,8,None]:
            r["result"][-1]["end"]=bad
            self.assertFalse(m.complete_audio(r,bytes(64000)))
    def test_missed_suffix_never_retried(self):
        r=self.rec("yordamchi tasdiqlayman")
        r["result"][-1]["end"]=1.4
        with patch.object(m,"final_words",return_value=r) as fn:
            self.assertEqual(m.decode_turn(None,None,bytes(64000)),({},False,r))
            self.assertEqual(fn.call_count,1)
    def test_local_status_is_not_a_desktop_action(self):
        for text in ("yordamchi meni eshityapsanmi","yordamchi bekor"):
            r=self.rec(text)
            r["result"][-1]["end"]=1.4
            with patch.object(m,"final_words",return_value=r):
                reply,review,_=m.decode_turn(None,None,bytes(64000))
            self.assertFalse(review);self.assertEqual(reply,r)
            self.say(reply["text"]);self.assertFalse(self.e.commands)
    def test_clipped_end_refuses_all_desktop_requests(self):
        for text in ("hisoblagichni och","muharrir och keyin matn yoz","brauzerni yop","ovozni oshir","internetda qidir","matn yoz"):
            r=self.rec("yordamchi "+text)
            r["result"][-1]["end"]=1.36
            with patch.object(m,"final_words",return_value=r):
                self.assertEqual(m.decode_turn(None,None,bytes(64000)),({},False,r))
class DryRunEntryTest(unittest.TestCase):
    def replay(self,*lines):
        import io,contextlib
        out=io.StringIO()
        with contextlib.redirect_stdout(out),patch.object(m.subprocess,"Popen",side_effect=AssertionError("external process")):
            m.simulate(lines,"editor")
        return json.loads(out.getvalue().splitlines()[-1])
    def test_one_utterance(self):
        info=self.replay("Yordamchi, kalkulyatorni och")
        self.assertEqual(info,{"simulated_argv":[["galculator"]],"mode":"ready"})
    def test_no_voice_approval(self):
        for phrase in ("Yordamchi, tasdiqlayman","Yordamchi, tasdiqlamayman"):
            info=self.replay("Yordamchi, muharrir och keyin matn yoz",phrase)
            self.assertEqual(info,{"simulated_argv":[],"mode":"pending"})
    def test_incomplete_or_negative(self):
        for phrase in ("Yordamchi kal kul ya tor","Yordamchi, kalkulyatorni ochma","Yordamchi, brauzerni ochma"):
            info=self.replay(phrase)
            self.assertEqual(info,{"simulated_argv":[],"mode":"ready"})

if __name__=="__main__":unittest.main(verbosity=2)
