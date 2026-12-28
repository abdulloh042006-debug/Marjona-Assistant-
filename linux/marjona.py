#!/usr/bin/env python3
"""Marjona Voice v0.3: local Uzbek stateful X11 assistant."""
import argparse, fcntl, gc, json, os, queue, subprocess, threading, time, re
from pathlib import Path
from voicecore import *
RATE=16000
MODEL=Path(__file__).resolve().parent/"runtime/model"
VERSION="0.3.1"

def control_pass(model,pcm):
    """Re-decode only a wake-prefixed dictated phrase into control grammar.
    Buffered audio is ephemeral RAM (at most eight seconds); no disk.
    A control result may stage/cancel/stop, never confirm/execute an action.
    """
    from vosk import KaldiRecognizer
    choices=[x for x in grammar_for(model) if intent(x) in {"finish","cancel","stop","sleep",*EDITS}]+["[unk]"]
    rec=KaldiRecognizer(model,RATE,json.dumps(choices,ensure_ascii=False));rec.SetWords(True)
    results=[]
    for i in range(0,len(pcm),4000):
        if rec.AcceptWaveform(pcm[i:i+4000]):results.append(json.loads(rec.Result()))
    results.append(json.loads(rec.FinalResult()))
    good=[r for r in results if intent(r.get("text","")) in {"finish","cancel","stop","sleep",*EDITS} and conf(r)>=CONF]
    return good[-1] if len(good)==1 else None


class Meter:
    """Statistical feedback only. Samples never leave the decoding worker."""
    def __init__(self):
        self.silent=0.;self.clip=0.;self.hot=0.
    def update(self,block):
        import array,math
        pcm=array.array('h',block)
        if not pcm:return 0.,"Signal kutilmoqda"
        seconds=len(pcm)/RATE
        peak=max(map(abs,pcm))
        rms=math.sqrt(sum(v*v for v in pcm)/len(pcm))
        db=20*math.log10(max(rms,1)/32768)
        self.clip=2.0 if peak>=32760 else max(0.,self.clip-seconds)
        self.silent=self.silent+seconds if rms<55 else 0.
        self.hot=self.hot+seconds if rms>10000 else 0.
        if self.clip or self.hot>1.2:msg="Ovoz juda baland. Mikrofon darajasini pasaytiring."
        elif self.silent>=3:msg="Signal past. Gapirganda chiziq siljimasa, mikrofonni tekshiring."
        elif rms<130:msg="Sukut · gapiring"
        else:msg="Signal bor"
        return max(0.,min(1.,(db+60)/60)),msg

def demo(path):
    """Exercise the real model offline, never launch an app or start the input."""
    import wave
    from vosk import Model,KaldiRecognizer,SetLogLevel
    SetLogLevel(-1)
    model=Model(str(path))
    grammar=json.dumps(grammar_for(model),ensure_ascii=False)
    turns=CommandTurns();packets=[]
    with wave.open(str(Path(__file__).with_name("demo-uz.wav"))) as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth())!=(RATE,1,2):return False
        while chunk:=f.readframes(2000):packets.extend(turns.feed(chunk))
        packets.extend(turns.feed(bytes(32000)))
    if len(packets)!=1 or packets[0] is None:return False
    hit,review,_=decode_turn(model,grammar,packets[0])
    return not review and command_key(hit)=="calculator" and direct_open("calculator",hit.get("text",""))

def stream_error(message):
    return bool(re.search(rb"overflow|overrun|dropped|discontinuity|xrun|underrun",message,re.I))

class CommandOnset:
    """Only skip a quiet lead-in. Preserve a short pre-roll and all following speech.
    Per utterance in command mode only. No denoising threshold for dictation.
    """
    def __init__(self):self.reset()
    def reset(self):
        self.started=False;self.tail=b"";self.remaining=b""
    def feed(self,pcm):
        data=self.remaining+self.trim(pcm)
        if len(data)<4000:self.remaining=data;return b""
        self.remaining=data[4000:]
        return data[:4000]
    def trim(self,pcm):
        if self.started:return pcm
        import array
        samples=array.array("h",pcm)
        start=next((i for i,v in enumerate(samples) if abs(v)>=320),None)
        keep=RATE*2//5  # preserve 200 ms before onset, including soft first consonants
        if start is None:
            self.tail=(self.tail+pcm)[-keep:]
            return b""
        self.started=True
        s=self.tail+pcm
        onset=len(self.tail)+2*start
        self.tail=b""
        return bytes(max(0,keep-onset))+s[max(0,onset-keep):]

# The live path keeps its 300 ms lead-in. For a short unclear command only,
# one read-only second pass checks an alternative onset against the same model.
# Secondary app suggestions can only reach the visible approval screen.
ANCHORS={
    "calculator":("hisoblagich","kalkulyator","kal kul ya","hisob kitob"),
    "files":("fayllar","papka"),"editor":("muharrir","daftar"),
    "firefox":("brauzer","firefox")}
BLOCKED=r"\b(?:ochma\w*|yopma\w*|yozma\w*|yubor\w*|emas|kerak|yoqma\w*|qilma\w*|tasdiq\w*|terminal\w*|ochir\w*|parol\w*|maxfiy\w*)\b"
def command_key(r):
    return accepted_intent(r.get("text",""),conf(r),conf(r,True))
def command_review(r,second):
    """Return only a known single intent, an explicit plan, a review, or no action."""
    raw=r.get("text","");h=norm(raw);a=command_key(r)
    if a and (a not in ANCHORS or direct_open(a,raw)):return r,False
    if not a and review_only_launch(raw,conf(r),conf(r,True)):return r,True
    if not prefixed(raw) or "[unk]" in raw or re.search(BLOCKED,h):return {},False
    base=next((key for key,words in ANCHORS.items() if any(t in h for t in words)),None)
    if not base:
        # An alternate endpoint may stop audio or answer a local status question.
        if a or not any(k in h for k in ("eshit","soat","sana","bugun","bekor","toxta")):return r,False
        alt=second()
        return (alt,False) if command_key(alt) in {"stop","cancel","time","date","check"} else (r,False)
    # Never infer a missing verb from a repeated decoding of a fragment.
    if base=="calculator" and not set(h.split()) & {"och","ochib","oching","tushir"}:return {},False
    if h.endswith((" keyin"," va"," song"," ochib")):return {},False
    alt=second()
    b=command_key(alt)
    primary_plan=intent(raw)
    if primary_plan in PLANS or set(h.split()) & {"keyin","va","song"}:
        return (alt,True) if b in PLANS and b==primary_plan else ({},False)
    if b in PLANS and b.split("+")[0]==base and a in (base,None):return alt,True
    if b==base and a in (base,None):return (r if a else alt),True
    # Missing or contradictory evidence is never enough for an automatic launch.
    return {},False
def review_grammar(grammar,raw):
    words=norm(raw).split()
    if not words:return grammar,0
    anchor=next((key for key,parts in ANCHORS.items() if any(token in norm(raw) for token in parts)),None)
    if anchor not in {"editor","calculator"}:return grammar,0
    allowed=({"editor","editor+dictate","dictate"} if anchor=="editor" else
             {"calculator","files","files+calculator","calculator+files"})
    allowed.update({"stop","cancel",None})
    choices=[s for s in json.loads(grammar) if (s.startswith(words[0]+" ") or s=="[unk]") and intent(s) in allowed]
    if len(choices)<4 or "[unk]" not in choices:return grammar,0
    return json.dumps(choices,ensure_ascii=False),3200
def second_pass(model,grammar,pcm,raw=""):
    if not 6400<len(pcm)<=RATE*2*7:return {}
    from vosk import KaldiRecognizer
    choices,lead=review_grammar(grammar,raw)
    rec=KaldiRecognizer(model,RATE,choices);rec.SetWords(True)
    data=bytes(lead)+pcm[6400:]+bytes(RATE*2)
    results=[]
    for i in range(0,len(data)-3999,4000):
        if rec.AcceptWaveform(data[i:i+4000]):
            v=json.loads(rec.Result())
            if v.get("text"):results.append(v)
            rec.Reset()
    return results[0] if len(results)==1 else {}
class CommandTurns:
    """Short commands only. Keep 300 ms of pre-roll and wait through a natural pause.
    Frames and acoustic levels never leave the worker. Long noise does not form commands.
    """
    HOP=640                       # 20 ms of mono, signed 16-bit PCM
    CALIBRATE=15                  # 300 ms for the initial noise estimate
    PREROLL=9600                  # 300 ms
    SILENCE=43                    # 860 ms, > a normal pause after the wake word
    LIMIT=RATE*2*7                # at most seven seconds of speech
    def __init__(self):
        from collections import deque
        self.levels=deque(maxlen=125);self.reset()
    def reset(self):
        self.tail=b"";self.samples=bytearray();self.remainder=b""
        self.quiet=0;self.voiced=0;self.discard=False;self.start=0;self.last=0
        self.high=0.;self.quiet_sum=0.
    def feed(self,pcm):
        import array,math
        block=self.remainder+pcm;cut=len(block)//self.HOP*self.HOP
        self.remainder=block[cut:];out=[]
        for i in range(0,cut,self.HOP):
            part=block[i:i+self.HOP];values=array.array("h",part)
            rms=math.sqrt(sum(v*v for v in values)/len(values))
            # Use 15 preceding frames for calibration. Always update, including speech.
            calibrating=len(self.levels)==self.CALIBRATE
            floor=sorted(self.levels)[len(self.levels)//10] if len(self.levels)>=self.CALIBRATE else 0.
            self.levels.append(rms)
            gate=max(42.,min(16000.,floor*1.6))
            active=rms>=gate and max(map(abs,values))>=320
            if calibrating and self.samples and not active and self.high<gate and rms>=floor*.75:
                # Those first frames contain steady background only. Keep all pre-roll
                # for soft consonants; do not prepend a second of noise to the first request.
                self.tail=(bytes(self.samples)+part)[-self.PREROLL:]
                self.samples.clear();self.quiet=0;self.voiced=0;self.start=0;self.last=0
                self.high=0.;self.quiet_sum=0.
                continue
            if not self.samples and not self.discard:
                if not active:
                    self.tail=(self.tail+part)[-self.PREROLL:]
                    continue
                self.samples.extend(self.tail)
                self.start=len(self.samples)+next(j*2 for j,v in enumerate(values) if abs(v)>=320)
                self.tail=b""
            self.quiet=0 if active else self.quiet+1
            self.quiet_sum=0. if active else self.quiet_sum+rms
            if not self.discard:
                self.samples.extend(part)
                if active:
                    self.last=len(self.samples)-next(j*2 for j,v in enumerate(reversed(values)) if abs(v)>=160)
                    self.voiced+=1
                    self.high=max(self.high,rms)
                if self.last-self.start>self.LIMIT:
                    self.discard=True;self.samples.clear();out.append(None)
            if self.quiet>=self.SILENCE:
                if not self.discard and self.voiced>=5:
                    # Rising floor alone must not turn a flat tone or start-up hum into speech.
                    if self.high < 1.6*(self.quiet_sum/self.quiet):
                        if self.voiced>=self.SILENCE:out.append(None)
                    else:
                        data=bytes(max(0,self.PREROLL-self.start))+bytes(self.samples[max(0,self.start-self.PREROLL):self.last+self.PREROLL])
                        out.append(data)
                self.high=0.;self.quiet_sum=0.
                self.tail=bytes(self.samples[-self.PREROLL:])
                self.samples.clear();self.quiet=0;self.voiced=0;self.discard=False;self.start=0;self.last=0
        return out

def final_words(model,grammar,pcm):
    """One final result per utterance. Never dispatch an intermediate endpoint."""
    from vosk import KaldiRecognizer
    decoder=KaldiRecognizer(model,RATE,grammar);decoder.SetWords(True)
    decoder.AcceptWaveform(pcm)
    return json.loads(decoder.FinalResult())

def complete_audio(result,packet,silence=.30):
    """Reject a transcript that ignores a spoken suffix like -ma or -mayman.
    A missing word, invalid timings or >150 ms of leftover energy never authorize a command.
    """
    if not result.get("text"):return False
    try:end=float(result["result"][-1]["end"])
    except (KeyError,TypeError,ValueError,IndexError):return False
    duration=len(packet)/(RATE*2)
    return 0.<end<=duration+.03 and duration-silence-end<=.15

def decode_turn(model,grammar,packet):
    first=final_words(model,grammar,packet)
    if not complete_audio(first,packet):
        # A local status answer or cancellation cannot send keystrokes, open
        # a program, or confirm a request. A clipped action is still rejected.
        if command_key(first) in {"check","time","date","help","cancel","stop"}:return first,False,first
        return {},False,first
    raw=first.get("text","")
    def second():
        # The same local model sees a slightly shorter lead-in. App proposals
        # recovered on this path still require explicit UI approval.
        # A weak but complete app phrase must also end in an audible verb.
        # Give that request more padding only for review, never for automatic execution.
        weak=not command_key(first) and intent(raw) in ANCHORS
        other=(packet[3200:]+bytes(6400)) if weak else packet[6400:-2560]
        result=final_words(model,grammar,other)
        if not complete_audio(result,other,.50 if weak else .22):return {}
        return result
    selected,review=command_review(first,second) if raw else ({},False)
    return selected,review,first

class StreamHealth:
    """parec has a pipe instead of a Python callback. No persistent device log."""
    def __init__(self):
        self.tail=b"";self.blocks=0;self.late=0
    def check(self,data):
        part=self.tail+data
        self.tail=part[-15:]
        if stream_error(part):
            raise RuntimeError("Ovoz oqimida uzilish aniqlandi. Mikrofon o‘chirildi. Qayta yoqing.")
    def sample(self,elapsed):
        if self.blocks and elapsed>4:raise RuntimeError("Audio oqimi 4 soniyaga uzildi. Mikrofon o‘chirildi.")
        self.blocks+=1
        if elapsed>.65 and self.blocks>1:self.late+=1
    def summary(self):
        return {"blocks":self.blocks,"late":self.late}

class Listener:
    def __init__(self,path,events):
        self.path=path; self.events=events; self.control=queue.Queue()
        self.stopping=threading.Event();self.p=None;self.lock=threading.Lock()
    def stop(self):
        self.stopping.set()
        with self.lock:
            if self.p and self.p.poll() is None:self.p.terminate()
    def emit(self,kind,text):self.events.put((kind,text))
    def pump(self,fifo):
        """Timestamp real pipe arrivals independently of Vosk or GUI actions.
        No background input before the user's button. Never drop old audio quietly.
        """
        import select
        health=StreamHealth();meter=Meter()
        last_data=last_sample=time.monotonic();chunk=bytearray()
        inputs=[self.p.stdout,self.p.stderr]
        try:
            while not self.stopping.is_set():
                readable=select.select(inputs,[],[],.20)[0]
                if self.p.stderr in readable:
                    err=os.read(self.p.stderr.fileno(),4096)
                    if not err:inputs.remove(self.p.stderr)
                    health.check(err);del err
                if time.monotonic()-last_data>4 or time.monotonic()-last_sample>4:
                    raise RuntimeError("Audio oqimi kelmadi. Kirish moslamasini tekshiring.")
                if self.p.stdout not in readable:continue
                part=os.read(self.p.stdout.fileno(),4000-len(chunk))
                if not part:
                    if self.stopping.is_set():return
                    raise RuntimeError("Mikrofon ochilmadi yoki uzildi. Ovoz sozlamalarini tekshiring.")
                last_data=time.monotonic();chunk.extend(part)
                if len(chunk)<4000:continue
                block=bytes(chunk);chunk.clear()
                if self.stopping.is_set():return
                health.sample(last_data-last_sample);last_sample=last_data
                try:fifo.put_nowait((last_data,block))
                except queue.Full:raise RuntimeError("Audio navbati to‘ldi. Mikrofon o‘chirildi. Qayta yoqing.")
                if health.blocks==1 or health.blocks%8==0:self.emit("stream",health.summary())
                self.emit("level",meter.update(block))
        except Exception as exc:
            if not self.stopping.is_set():
                self.emit("status",str(exc) if type(exc) is RuntimeError else "Ovoz oqimini tekshiring.")
                self.stop()
    def run(self):
        session=None;lock_file=None;reader=None
        try:
            from vosk import Model,KaldiRecognizer,SetLogLevel
            if not (self.path/"am/final.mdl").is_file():raise RuntimeError("O‘zbekcha Vosk modeli topilmadi.")
            # Deliberately share the v0.2 lock. No simultaneous stream from the previous release.
            runtime=Path(os.environ.get("XDG_RUNTIME_DIR",str(Path.home()/".cache")))
            lock_file=(runtime/"marjona-voice-v02.lock").open("a")
            try:fcntl.flock(lock_file,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise RuntimeError("Boshqa Marjona tinglayapti. Avval o‘sha mikrofonni o‘chiring.")
            SetLogLevel(-1);model=Model(str(self.path))
            grammar=json.dumps(grammar_for(model),ensure_ascii=False)
            rec=None;mode=None;last_activity=time.monotonic();segment=bytearray();turns=CommandTurns()
            session=Session(Executor(cancelled=self.stopping.is_set),self.emit,live=True)
            def switch():
                nonlocal rec,mode,last_activity,segment
                desired=session.mode
                if desired!=mode:
                    rec=None;gc.collect()
                    if desired=="dictation":
                        rec=KaldiRecognizer(model,RATE);rec.SetWords(True)
                    mode=desired;last_activity=time.monotonic();segment.clear();turns.reset()
            switch()
            with self.lock:
                if self.stopping.is_set():return
                self.emit("state","opening");self.emit("mode","Mikrofon ulanmoqda…")
                self.p=subprocess.Popen(["/usr/bin/parec","--raw","--format=s16le","--rate=16000","--channels=1","--latency-msec=50","--verbose"],
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,bufsize=0)
            fifo=queue.Queue(maxsize=24);started=False;valid_after=0.
            reader=threading.Thread(target=self.pump,args=(fifo,),name="Marjona-input",daemon=True);reader.start()
            while not self.stopping.is_set() and session.mode!="stopped":
                while not self.stopping.is_set():
                    try:cmd=self.control.get_nowait()
                    except queue.Empty:break
                    if cmd=="finish" and mode=="dictation" and session.mode=="dictation":
                        # Flush a short last word before a fast press on Matn tayyor.
                        last=json.loads(rec.FinalResult()) if segment else {}
                        if last.get("text"):session.feed(last["text"],conf(last),conf(last,True))
                        segment.clear();rec=None;mode=None
                        if session.mode=="dictation":session.manual_finish()
                    elif cmd=="cancel":session.manual_cancel()
                    elif cmd=="new-dictation":session.offer_dictation()
                    elif isinstance(cmd,tuple) and cmd[0]=="retry":session.retry(cmd[1])
                    elif isinstance(cmd,tuple) and cmd[0]=="approve":session.approve(cmd[1])
                    valid_after=time.monotonic()
                    turns.reset()
                if self.stopping.is_set():break
                session.tick();switch()
                try:stamp,block=fifo.get(timeout=.12)
                except queue.Empty:continue
                if self.stopping.is_set():break
                if stamp<valid_after:continue
                if time.monotonic()-stamp>2.5:raise RuntimeError("Ovoz kechikdi. Xavfsizlik uchun tinglash to‘xtadi.")
                if not started:session.start();started=True;switch()
                if mode!="dictation":
                    for packet in turns.feed(block):
                        if self.stopping.is_set():break
                        if packet is None:
                            session.status("Gap juda uzun yoki shovqin baland. Jimlikdan so‘ng qisqaroq ayting.");continue
                        before=session.mode
                        if before=="ready":
                            r,review,first=decode_turn(model,grammar,packet)
                            del first
                        else:
                            r=final_words(model,grammar,packet);review=False
                            if not complete_audio(r,packet) and command_key(r) not in {"stop","cancel"}:r={}
                        del packet
                        session.tick()
                        if self.stopping.is_set() or before!=session.mode:continue
                        if time.monotonic()-stamp>2.5:raise RuntimeError("Buyruq kechikdi. Mikrofon o‘chirildi.")
                        if r.get("text"):
                            session.feed(r["text"],conf(r),conf(r,True),review=review)
                        elif before=="ready":
                            self.emit("heard","Aniq tanilmadi")
                            session.status("Buyruqni to‘liq ayting. Masalan, «Yordamchi, kalkulyatorni och».")
                    continue
                segment.extend(block)
                if len(segment)>RATE*2*8:del segment[:len(segment)-RATE*2*8]
                if rec.AcceptWaveform(block):
                    r=json.loads(rec.Result());plain=r.get("text","")
                    if prefixed(plain) and intent(plain) not in {"finish","cancel","stop","sleep",*EDITS}:
                        rec=None;gc.collect()
                        recovered=control_pass(model,bytes(segment))
                        if recovered:r=recovered
                        mode=None
                    segment.clear()
                    if r.get("text") and not self.stopping.is_set():
                        last_activity=time.monotonic()
                        session.feed(r["text"],conf(r),conf(r,True))
                else:
                    if json.loads(rec.PartialResult()).get("partial",""):last_activity=time.monotonic()
                    elif session.buffer and time.monotonic()-last_activity>4.5:session.manual_finish()
            session.reset("stopped")
        except Exception as exc:
            if not self.stopping.is_set():self.emit("status",str(exc) if type(exc) is RuntimeError else "Ishga tushmadi. Mikrofon, model yoki vositani tekshiring.")
        finally:
            self.stop()
            if reader and reader.ident is not None:reader.join(timeout=1.)
            if self.p:
                try:self.p.wait(timeout=2)
                except subprocess.TimeoutExpired:self.p.kill();self.p.wait()
                if self.p.stdout:self.p.stdout.close()
                if self.p.stderr:self.p.stderr.close()
            if lock_file:lock_file.close()
            self.emit("preview","");self.emit("approval",None);self.emit("stopped","Mikrofon o‘chiq")

def gui(path):
    # System Python and GLib. No per-user site packages are required.
    import sys
    try:import gi
    except ImportError:
        sys.path.append("/usr/lib/python3/dist-packages")
        import gi
    from panel import show
    import locale
    locale.setlocale(locale.LC_NUMERIC,"C")  # GTK can switch to a comma decimal locale. Vosk emits JSON.
    show(path,Listener,demo)

def simulate(lines,kind):
    w={"browser":Window("123",("firefox",),"Example — Mozilla Firefox"),
       "editor":Window("321",("mousepad",),"Untitled 1 - Mousepad"),
       "protected":Window("123",("firefox",),"Marjona — Mozilla Firefox"),
       "chatgpt":Window("555",("chatgpt",),"ChatGPT"),
       "terminal":Window("777",("xfce4-terminal",),"Terminal")}[kind]
    e=Executor(True,w)
    # Simulated input is user-supplied fixture; production does not log transcripts.
    s=Session(e,lambda kind,text: print(json.dumps({"event":kind,"value":text},ensure_ascii=False)),live=True)
    # Match the ready state after the visible GUI switch, without starting audio.
    s.start()
    for text in lines:s.feed(text)
    print(json.dumps({"simulated_argv":e.commands,"mode":s.mode},ensure_ascii=False))

def recognize_wav(path,wav,unrestricted=False):
    import wave
    from vosk import Model,KaldiRecognizer,SetLogLevel
    SetLogLevel(-1);model=Model(str(path))
    with wave.open(str(wav),"rb") as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())!=(1,2,RATE,"NONE"):
            raise ValueError("16 kHz mono PCM 16-bit WAV")
        if not unrestricted:
            grammar=json.dumps(grammar_for(model),ensure_ascii=False)
            turns=CommandTurns()
            def observe(block):
                for packet in turns.feed(block):
                    if packet is None:continue
                    r,review,first=decode_turn(model,grammar,packet)
                    raw=r.get("text","")
                    key=command_key(r)
                    if review and not key:key=review_only_launch(raw,conf(r),conf(r,True))
                    print(json.dumps({"text":first.get("text",""),"selected":raw,"confidence":conf(r),
                        "intent":key,"proposal_only":review,"dispatch":0},ensure_ascii=False))
            while block:=f.readframes(2000):observe(block)
            observe(bytes(32000));return
        rec=KaldiRecognizer(model,RATE)
        rec.SetWords(True)
        while block:=f.readframes(4000):
            if rec.AcceptWaveform(block):
                r=json.loads(rec.Result())
                if r.get("text"):print(json.dumps({"text":r["text"],"confidence":conf(r),"intent":accepted_intent(r["text"],conf(r),conf(r,True))},ensure_ascii=False))
        r=json.loads(rec.FinalResult())
        if r.get("text"):print(json.dumps({"text":r["text"],"confidence":conf(r),"intent":accepted_intent(r["text"],conf(r),conf(r,True))},ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--version",action="version",version=VERSION)
    p.add_argument("--model",type=Path,default=MODEL)
    p.add_argument("--window",choices=["browser","editor","protected","chatgpt","terminal"],default="editor")
    p.add_argument("--unrestricted",action="store_true")
    p.add_argument("--self-test",action="store_true",help="Offline synthetic test. No input or actions.")
    g=p.add_mutually_exclusive_group();g.add_argument("--simulate",nargs="+");g.add_argument("--list-commands",action="store_true");g.add_argument("--recognize-wav",type=Path)
    a=p.parse_args()
    if a.self_test:
        ok=demo(MODEL);print("PASS synthetic calculator · microphone off · actions 0" if ok else "FAIL synthetic command");raise SystemExit(0 if ok else 2)
    if a.simulate:simulate(a.simulate,a.window)
    elif a.list_commands:
        for k,v in PHRASES.items():
            if k!="confirm":print("Yordamchi "+v[0]+" → "+LABEL.get(k,k))
    elif a.recognize_wav:recognize_wav(a.model,a.recognize_wav,a.unrestricted)
    else:gui(a.model)
if __name__=="__main__":main()
