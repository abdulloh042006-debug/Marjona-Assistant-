"""Finite-state Uzbek command, dictation and confirmation engine."""
from __future__ import annotations
from dataclasses import dataclass,replace
from pathlib import Path
import re, time, subprocess, shutil, unicodedata, urllib.parse, datetime, math, os
from base import PREFIXES, PHRASES as OLD, LABEL as OLD_LABEL, CONF, Executor as OldExecutor

from uzbek import Uzbek, merge, norm, prefixed, LABELS, PLANS, EDITS
PHRASES={**OLD,
    "editor":("matn muharriri","muharrir och","matn yozish"),
    "dictate":("matn yoz","matnni yoz","yozishni boshla","yozib ber","biron narsa yoz","biror narsa yoz","gapimni yoz","suhbatga yoz","chatga yoz"),
    "search":("internetda qidir","internetda izla","qidiruv","qidirishni boshla"),
    "site":("sayt och","saytni och","saytga o't","manzilni yoz"),
    "back":("orqaga o't","oldingi sahifa","orqaga qayt"),
    "forward":("oldinga o't","keyingi sahifa","oldinga yur"),
    "new_tab":("yangi varaq och","yangi sahifa och","yangi tab och"),
    "next_tab":("keyingi varaqqa o't","keyingi varaq","o'ngga o't"),
    "prev_tab":("oldingi varaqqa o't","oldingi varaq","chapga o't"),
    "close_tab":("varaqni yop","sahifani yop","tabni yop"),
    "close_window":("oynani yop","oynani o'chir"),
    "close_firefox":("brauzerni yop","brauzerni o'chir","firefoxni yop","firefoxni o'chir"),
    "close_chatgpt":("suhbatni yop","chatgptni yop","chat gpt ni yop","chat ji pi ti ni yop","suhbatni o'chir"),
    "confirm":("tasdiqlayman","tasdiqla","ha bajar","ha tasdiqlayman"),
    "cancel":("bekor qil","yo'q","bekor"),
    "finish":("tamom","bo'ldi","matn tamom","tugat"),
    "help":("yordam ber","buyruqlar","nimalar qila olasan"),
}
PHRASES=merge(PHRASES)
LANG=Uzbek(PHRASES)
intent=LANG.intent
accepted_intent=LANG.accept
grammar_for=LANG.grammar
LABEL={**OLD_LABEL,**LABELS,"editor":"Matn muharriri","dictate":"Matn yozish","search":"Internet qidiruvi",
       "site":"Sayt manzili","back":"Orqaga","forward":"Oldinga","new_tab":"Yangi varaq",
       "next_tab":"Keyingi varaq","prev_tab":"Oldingi varaq","close_tab":"Varaqni yopish",
       "close_window":"Oynani yopish","close_firefox":"Firefox oynasini yopish",
       "close_chatgpt":"ChatGPT oynasini yopish","help":"Yordam"}
CLOSES={"close_tab","close_window","close_firefox","close_chatgpt"}
NAV={"back":"alt+Left","forward":"alt+Right","new_tab":"ctrl+t","next_tab":"ctrl+Tab","prev_tab":"ctrl+shift+Tab"}
FREE={"dictate","search","site"}
LAUNCH_ACTIONS={"firefox","editor","files","calculator","chatgpt"}
# Only a short positive, complete phrase may launch an app without review.
# Lengthy or collapsed phrases are ambiguous with two-step utterances.
DIRECT_OPEN={
    "calculator":{"kalkulyatorni och","kalkulyator och","kalkulatorni och","hisoblagich och","hisoblagichni och",
                  "kal kul ya torni och","kal kul ya tor och"},
    "editor":{"muharrir och","muharrirni och","daftarni och","daftar och","matn muharririni och"},
    "files":{"fayllarni och","fayllar och","papkani och","papkalarni och","fayl menejerini och"},
    "firefox":{"brauzer och","brauzerni och","firefoxni och","firefox och"},
}
def direct_open(action,text):
    parts=norm(text).split(maxsplit=1)
    return len(parts)==2 and parts[0] in PREFIXES and parts[1] in DIRECT_OPEN.get(action,set())

def review_only_launch(text,confidence,average):
    """Never guess the missing application or verb. Only stage a known phrase."""
    if average is None or not math.isfinite(average) or not math.isfinite(confidence):return None
    if not (.45<=confidence<=1 and .75<=average<=1):return None
    action=intent(text)
    if action not in DIRECT_OPEN:return None
    if direct_open(action,text) or norm(text).endswith(" oching"):return action
    return None

MAX_TEXT=400
TIMEOUT=45
PENDING_TIMEOUT=25
SITES={"google":"https://www.google.com/","youtube":"https://www.youtube.com/","yutub":"https://www.youtube.com/",
       "github":"https://github.com/","git hab":"https://github.com/",
       "instagram":"https://www.instagram.com/","chat gpt":"https://chatgpt.com/","chat ji pi ti":"https://chatgpt.com/"}
# Never infer arbitrary executable names, URLs, shell commands, or password inputs.
SENSITIVE_TEXT=re.compile(r"(?i)\b(?:parol|password|passwordni|token|secret|api key|api kalit|pin kod|zaxira kodi|tasdiqlash kodi|maxfiy kalit)\b|\b\d{6,}\b")
PROTECTED=re.compile(r"(?i)(marjona|chatgpt|chat gpt|chat\.openai|accounts\.google|hisobni tiklash|sign.in|login|log.in|kirish|password|parol|bitwarden|keepass|1password|authenticat|verification|desktop commander|terminal|polkit|administrator)")
EDITOR_CLASSES={"mousepad","org.xfce.mousepad"}
BROWSER_CLASSES={"firefox","firefox-esr"}
CHATGPT_CLASSES={"chatgpt","chatgpt.desktop","com.openai.chatgpt"}
OTHER_CLOSE_CLASSES={"thunar","galculator","xfce4-calculator"}

def conf(result,mean=False):
    values=[float(w.get("conf",0)) for w in result.get("result",[])]
    if not values:return 0.
    return sum(values)/len(values) if mean else min(values)

def clean_text(s):
    s=unicodedata.normalize("NFKC",s)
    s="".join(c if c.isprintable() else " " for c in s)
    return " ".join(s.split())[:MAX_TEXT].strip()

@dataclass(frozen=True)
class Window:
    wid:str
    classes:tuple[str,...]
    title:str
    composer_token:str=""
    pid:int=0
    @property
    def kind(self):
        classes=set(self.classes)
        if classes&BROWSER_CLASSES:return "browser"
        if classes&CHATGPT_CLASSES:return "chatgpt"
        if classes&EDITOR_CLASSES:return "editor"
        if classes&OTHER_CLOSE_CLASSES:return "other"
        return "unsupported"
    @property
    def protected(self):return bool(PROTECTED.search(self.title))
    @property
    def blank_editor(self):
        return self.kind=="editor" and bool(re.fullmatch(r"(?i)(untitled|new document|nomlanmagan|безымянный)(?: \d+)?\s*[-—–]\s*mousepad",self.title)) and not self.protected
    def session_key(self):
        return self.wid,self.classes,self.title,self.composer_token,self.pid

@dataclass
class Pending:
    action:str
    target:Window|None
    text:str=""
    until:float=0.

def sensitive(text):
    s=norm(text)
    return bool(SENSITIVE_TEXT.search(text) or re.search(
       r"\b(?:parol\w*|password\w*|pin|token\w*|maxfiy\w*|sirli|kalit\w*|verification|pasport\w*|sms\s*kod\w*|otp|secret\w*|karta\s*raqam\w*|tasdiq\w*\s*kod\w*|login\w*)\b|(?:\d\s*){6,}",s))

def trusted_process(w):
    if w.pid<=0 or w.kind=="unsupported":return False
    try:exe=Path(os.readlink("/proc/"+str(w.pid)+"/exe")).resolve(strict=True)
    except (OSError,ValueError):return False
    allowed={"editor":{"mousepad"},"browser":{"firefox","firefox-bin","firefox-esr"},
             "chatgpt":{"chatgpt","codex-launcher","ChatGPT","codex","electron"},
             "other":{"thunar","Thunar","galculator","xfce4-calculator"}}
    if exe.name not in allowed.get(w.kind,()):return False
    if w.kind=="chatgpt" and not exe.is_relative_to("/usr/lib/chatgpt"):return False
    if w.kind=="other" and exe.name.casefold() not in w.classes:return False
    return any(exe.is_relative_to(p) for p in ("/usr/bin","/usr/lib","/opt/firefox"))

class Executor(OldExecutor):
    def __init__(self,dry=False,window=None,cancelled=lambda:False):
        super().__init__(dry)
        self.mock_window=window
        self.actions=[];self.launched=None;self.cancelled=cancelled
    def cmd(self,argv,output=False,launch=False):
        if self.dry:return super().cmd(argv,output,launch)
        if not shutil.which(argv[0],path="/usr/bin"):raise RuntimeError("Vosita mavjud emas")
        argv=[str(Path("/usr/bin")/argv[0]),*argv[1:]]
        if launch:
            subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);return ""
        return subprocess.run(argv,check=True,timeout=8,capture_output=True,text=True).stdout if output else self.run(argv)
    def run(self,argv,*,output=False,stdin=None):
        if self.dry:
            self.commands.append(list(argv))
            return ""
        if not shutil.which(argv[0],path="/usr/bin"):raise RuntimeError("Vosita mavjud emas")
        argv=[str(Path("/usr/bin")/argv[0]),*argv[1:]]
        cp=subprocess.run(argv,check=True,timeout=8,capture_output=True,text=True,input=stdin)
        return cp.stdout.strip() if output else ""
    def active(self):
        if self.dry:return self.mock_window
        wid=self.run(["xdotool","getactivewindow"],output=True)
        if not wid.isdecimal():raise RuntimeError("Faol oyna aniqlanmadi")
        raw=self.run(["xprop","-id",wid,"WM_CLASS","_NET_WM_WINDOW_TYPE"],output=True)
        classes=tuple(c.casefold() for c in re.findall(r'"([^"]+)"',raw))
        if not classes or "_NET_WM_WINDOW_TYPE_NORMAL" not in raw or "_DIALOG" in raw:
            raise RuntimeError("Dialog yoki noma’lum oynaga tegilmaydi.")
        pid=int(self.run(["xdotool","getwindowpid",wid],output=True))
        tmp=Window(wid,classes,"",pid=pid)
        if not trusted_process(tmp):raise RuntimeError("Ilova tasdiqlanmadi. Oyna o‘zgarmadi.")
        title=self.run(["xdotool","getwindowname",wid],output=True)
        if self.run(["xdotool","getactivewindow"],output=True)!=wid:
            raise RuntimeError("Faol oyna o‘zgardi.")
        return replace(tmp,title=title)
    def new_editor(self):
        if self.dry:
            self.cmd(["mousepad","--disable-server","--opening-mode=window"],launch=True)
            return self.target_for("dictate") if self.mock_window and self.mock_window.blank_editor else self._no_new_editor()
        proc=subprocess.Popen(["/usr/bin/mousepad","--disable-server","--opening-mode=window"],
                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        return self.wait_open(proc.pid,"editor",require_empty=True)
    def _no_new_editor(self):
        raise RuntimeError("Yangi bo‘sh hujjat tasdiqlanmadi. Matn yozilmadi.")
    def wait_open(self,pid,action,require_empty=False):
        end=time.monotonic()+(4.0 if require_empty else .75)
        while time.monotonic()<end:
            if self.cancelled():break
            time.sleep(.13)
            try:
                wid=self.run(["xdotool","getactivewindow"],output=True)
                if not wid.isdecimal() or self.run(["xdotool","getwindowpid",wid],output=True)!=str(pid):continue
                w=self.target_for("dictate") if require_empty else self.active()
                if w.pid!=pid or w.protected:continue
                if action=="editor" and w.kind=="editor" and (not require_empty or w.blank_editor):return w
                if action=="calculator" and "galculator" in w.classes:return w
                if action=="files" and "thunar" in w.classes:return w
                if action=="firefox" and w.kind=="browser":return w
            except (RuntimeError,subprocess.SubprocessError,ValueError,OSError):pass
        if require_empty:self._no_new_editor()
        return None
    def launch_app(self,action):
        self.launched=None
        argv=["mousepad","--disable-server","--opening-mode=window"] if action=="editor" else list(self.APPS[action])
        if self.dry:
            self.cmd(argv,launch=True)
            return LABEL[action]+" · sinov"
        if action=="chatgpt" and not Path("/usr/bin/chatgpt").is_file():argv=["firefox","https://chatgpt.com/"]
        binary=Path("/usr/bin")/argv[0]
        if not binary.is_file():raise RuntimeError("Ilova topilmadi.")
        proc=subprocess.Popen([str(binary),*argv[1:]],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        if action in ("editor","calculator","files","firefox"):
            self.launched=self.wait_open(proc.pid,action)
        if self.launched:return LABEL[action]+" ochildi."
        return LABEL[action]+" uchun ochish so‘rovi yuborildi. Oyna faol ekanini tekshiring."
    def composer_call(self,w,action,text=""):
        if self.dry:
            if not w.composer_token:raise RuntimeError("ChatGPT maydoni tasdiqlanmadi")
            if action=="probe":return {"token":w.composer_token}
            self.commands.append(["AT-SPI","insert_text",w.wid]);return {"ok":True}
        import json
        pid=w.pid or int(self.run(["xdotool","getwindowpid",w.wid],output=True))
        payload={"wid":w.wid,"pid":pid,"browser":w.kind=="browser","editor":w.kind=="editor","action":action,"token":w.composer_token,"text":text}
        try:
            out=self.run(["/usr/bin/python3","-B",str(Path(__file__).with_name("composer.py"))],output=True,stdin=json.dumps(payload,ensure_ascii=False))
            result=json.loads(out)
            if action=="probe" and re.fullmatch(r"[a-f0-9]{64}",result.get("token","")):return result|{"pid":pid}
            if action=="insert" and result.get("ok") is True:return result
        except Exception:pass
        raise RuntimeError("Yozish maydoni aniqlanmadi. Yangi bo‘sh Mousepad hujjatiga o‘ting.")
    def target_for(self,action):
        w=self.active()
        if not w:raise RuntimeError("Faol oyna aniqlanmadi")
        if action=="dictate":
            if w.blank_editor and not self.dry:
                info=self.composer_call(w,"probe");w=replace(w,composer_token=info["token"],pid=info.get("pid",w.pid))
            elif not w.blank_editor:
                if w.kind not in ("browser","chatgpt") or not re.search(r"(?i)(chatgpt|marjona|chat gpt)",w.title) or re.search(r"(?i)(login|sign.in|hisob|parol|kirish|verification)",w.title):
                    raise RuntimeError("Matn faqat yangi Mousepad yoki tasdiqlangan ChatGPT maydoniga yoziladi. Avval “Yordamchi muharrir och”.")
                info=self.composer_call(w,"probe");w=replace(w,composer_token=info["token"],pid=info.get("pid",w.pid))
        elif action in NAV or action=="close_tab":
            if w.kind!="browser":raise RuntimeError("Avval Firefox oynasini faol qiling.")
            if w.protected and (not self.dry or action not in ("new_tab","next_tab","prev_tab")):raise RuntimeError("Bu hisob/suhbat oynasi himoyalangan.")
        elif action=="close_firefox":
            if w.kind!="browser" or w.protected:raise RuntimeError("Faqat faol, himoyalanmagan Firefox oynasi yopiladi.")
        elif action=="close_chatgpt":
            if w.kind!="chatgpt" or re.search(r"(?i)(marjona|login|sign.in|hisob|parol|kirish|dot\b)",w.title):raise RuntimeError("Faqat faol ChatGPT dasturi; Dot va hisob sahifalari yopilmaydi.")
        elif action=="close_window":
            if w.kind not in ("browser","editor","other") or w.protected:raise RuntimeError("Bu oyna yopilmaydi; terminal va masofaviy aloqa himoyalangan.")
        elif action in ("up","down"):
            if w.kind not in ("browser","editor","other") or w.protected:raise RuntimeError("Bu oynaga klavish yuborilmaydi.")
        return w
    def verify(self,action,target):
        current=self.target_for(action)
        if not target or current.session_key()!=target.session_key():raise RuntimeError("Oyna o‘zgardi. Hech narsa bajarilmadi.")
        return current
    def execute(self,action,target=None,text=""):
        if self.cancelled():raise RuntimeError("Amal to‘xtatildi.")
        if action in ("time","date","check"):
            d=datetime.datetime.now()
            if action=="time":return "Hozir soat "+d.strftime("%H:%M")
            if action=="date":
                days=("dushanba","seshanba","chorshanba","payshanba","juma","shanba","yakshanba")
                return d.strftime("%d.%m.%Y")+" · "+days[d.weekday()]
            return "Ha, eshityapman. Buyruq aniqlandi."
        if action=="firefox+new_tab":
            self.cmd(["firefox","--new-tab","about:blank"],launch=True)
            return "Firefox uchun yangi bo‘sh varaq so‘raldi."
        if action in {"files+calculator","calculator+files"}:
            first,second=action.split("+")
            if not self.dry and not all((Path("/usr/bin")/self.APPS[x][0]).is_file() for x in (first,second)):
                raise RuntimeError("Ikkala ilova ham topilmadi.")
            self.launch_app(first)
            if self.cancelled():return "Birinchi qadamdan so‘ng to‘xtatildi."
            try:self.launch_app(second)
            except Exception:return LABEL[first]+" so‘raldi. Ikkinchi ilova ochilmadi."
            return LABEL[first]+" va "+LABEL[second]+" uchun ochish so‘rovi yuborildi."
        if action in self.APPS or action=="editor":return self.launch_app(action)
        if action=="shot":
            self.cmd(["xfce4-screenshooter","-r","-c"],launch=True)
            return "Hududni belgilang. Bekor qilish uchun Esc."
        if action in NAV:
            w=self.verify(action,target) if target else self.target_for(action)
            self.run(["xdotool","key","--window",w.wid,"--clearmodifiers",NAV[action]])
            return LABEL[action]+" so‘rovi yuborildi"
        if action in ("up","down"):
            w=self.verify(action,target) if target else self.target_for(action)
            self.run(["xdotool","key","--window",w.wid,"--clearmodifiers","Page_Up" if action=="up" else "Page_Down"])
            return LABEL[action]+" so‘rovi yuborildi"
        if action in CLOSES:
            w=self.verify(action,target)
            if self.cancelled():raise RuntimeError("Amal bekor qilindi.")
            if action=="close_tab":
                self.run(["xdotool","key","--window",w.wid,"--clearmodifiers","ctrl+w"])
            else:
                # Polite standard WM_DELETE_WINDOW; no process kill, no prompt bypass.
                self.run(["wmctrl","-ic",hex(int(w.wid))])
            return "Yopish so‘rovi yuborildi. Dastur ogohlantirsa, uni o‘zingiz tekshiring."
        if action=="dictate":
            w=self.verify(action,target)
            if self.cancelled():raise RuntimeError("Amal bekor qilindi.")
            value=clean_text(text)
            if not value or sensitive(value):raise RuntimeError("Maxfiy yoki bo‘sh matn rad etildi.")
            # stdin only: no clipboard, no argv/log text, no Enter, no control keys.
            # Targeted X11 key delivery may be ignored by the receiving window; user checks outcome.
            if w.composer_token:
                self.composer_call(w,"insert",value)
                return "Mousepad hujjatiga yozildi." if w.kind=="editor" else "ChatGPT qoralamasiga kiritildi. Xabar yuborilmadi."
            if not self.dry:raise RuntimeError("Yozish maydoni tasdiqlanmadi.")
            self.run(["xdotool","type","--window",w.wid,"--clearmodifiers","--delay","8","--file","-"],stdin=value)
            return "Matn yuborildi. Matn muharririda natijani tekshiring."
        if action in ("search","site"):
            value=clean_text(text)
            if not value or sensitive(value):raise RuntimeError("Maxfiy yoki bo‘sh matn rad etildi.")
            if action=="site":
                url=SITES.get(norm(value))
                if not url:raise RuntimeError("Sayt ro‘yxatda yo‘q. Internet qidiruvidan foydalaning.")
            else:
                url="https://www.google.com/search?"+urllib.parse.urlencode({"q":value})
            # Only user-reviewed search query, never external form submission/message.
            self.cmd(["firefox","--new-tab",url],launch=True)
            return "Firefox ochish so‘rovi yuborildi"
        if action=="help":return "«Yordamchi, kalkulyatorni och», «Yordamchi, muharrir och keyin matn yoz» yoki «Yordamchi, soat necha»."
        if action not in {"switch","louder","quieter","mute","unmute"}:raise ValueError("Noma’lum amal")
        return self.perform(action)

class Session:
    """Short-lived local conversation. Live audio cannot approve a pending request."""
    def __init__(self,executor,emit=lambda *_:None,now=time.monotonic,*,live=False):
        self.exe=executor;self.emit=emit;self.now=now
        self.mode="sleep";self.buffer="";self.capture=None;self.deadline=0.;self.pending=None
        self.live=live;self.serial=0;self.last=None
    def status(self,text):self.emit("status",text)
    def preview(self,text=""):self.emit("preview",text)
    def set_mode(self,m):
        self.mode=m
        self.emit("state",m)
        self.emit("mode",{
            "sleep":"Kutmoqda · mikrofon yoqilgan", "ready":"Tinglayapman",
            "dictation":"Diktovka", "pending":"Tasdiq kutilmoqda", "stopped":"Mikrofon o‘chiq"
        }[m])
    def start(self):
        self.reset("ready")
        self.status("«Yordamchi» deb boshlang. Keyin nima qilishimni ayting.")
    def reset(self,mode="ready"):
        self.buffer="";self.capture=None;self.deadline=0.;self.pending=None
        if mode in {"sleep","stopped"}:self.last=None
        self.emit("approval",None)
        self.preview("");self.set_mode(mode)
    def tick(self):
        if self.last and self.now()>=self.last[2]:self.last=None
        if self.mode=="dictation" and self.now()>=self.deadline:
            self.reset();self.status("Vaqt tugadi. Qoralama o‘chirildi.")
        elif self.mode=="pending" and self.pending and self.now()>=self.pending.until:
            self.reset();self.status("Tasdiq vaqti tugadi. Amal bekor qilindi.")
    def stage(self,action,target=None,text=""):
        self.serial+=1
        self.pending=Pending(action,target,text,self.now()+PENDING_TIMEOUT)
        self.buffer="";self.capture=None;self.last=None;self.set_mode("pending")
        if action in CLOSES:
            extra=" Boshqa varaqlar ham yopilishi mumkin." if target.kind=="browser" else ""
            self.preview(LABEL[action]+" · "+target.classes[-1][:40]+"\nSaqlanmagan ishni tekshiring."+extra)
        elif action=="dictate":
            self.preview(("ChatGPT qoralamasi" if target and target.kind!="editor" else "Yangi Mousepad hujjati")+" · yuborilmaydi\n"+text)
        elif action=="search":self.preview("Google orqali internetga chiqadi\n"+text)
        elif action=="site":self.preview("Firefox orqali ochiladi\n"+SITES[norm(text)])
        elif action=="shot":self.preview("Ekrandan hududni o‘zingiz belgilang. Rasm nusxalanadi.")
        elif action=="switch":self.preview("Faol oyna almashtiriladi.")
        elif action in LAUNCH_ACTIONS:self.preview(LABEL[action]+" ilovasini ochish\nShu ilovani ochaymi?")
        elif action in PLANS:self.preview("Ikki qadam\n"+LABEL[action])
        else:self.preview(LABEL[action])
        self.emit("retryable",action=="dictate")
        self.emit("approval",self.serial)
        msg="Matnni tekshiring. Xato bo‘lsa, «Qayta aytish»ni bosing." if action=="dictate" else "25 soniya ichida tekshirib, «Tasdiqlash»ni bosing."
        self.status(msg if self.live else "Simulyatsiya. Tasdiq kutilmoqda.")
    def remember(self,a,target):
        self.last=(a,target,self.now()+20)
    def begin(self,action,target=None):
        self.capture=(action,target);self.buffer="";self.deadline=self.now()+TIMEOUT;self.last=None
        self.set_mode("dictation");self.preview("")
        self.status("Gapiring. Maxfiy ma’lumot aytmang. Tugatish uchun «Yordamchi tamom».")
    def approve(self,serial):
        self.tick()
        if self.mode!="pending" or not self.pending or type(serial)!=int or serial!=self.serial:return
        p=self.pending
        # Keep the control panel non-activating until focus and field verification finish.
        self.pending=None;self.emit("approval",None)
        try:
            if self.exe.cancelled():self.reset();return
            if p.action=="editor+dictate":
                target=self.exe.new_editor()
                self.begin("dictate",target)
            else:
                msg=self.exe.execute(p.action,p.target,p.text)
                self.reset();self.status(msg)
        except Exception:
            self.reset()
            self.status("Davom etilmadi. Faol oyna, yangi hujjat yoki kerakli vosita tekshirilmadi.")
    def offer_dictation(self):
        self.tick()
        if self.mode=="ready":self.stage("editor+dictate")
    def retry(self,serial):
        self.tick()
        if self.mode!="pending" or type(serial)!=int or serial!=self.serial:return
        if not self.pending or self.pending.action!="dictate":return
        target=self.pending.target
        self.pending=None;self.emit("approval",None)
        self.begin("dictate",target)
    def manual_finish(self):
        self.tick()
        if self.mode!="dictation":return
        action,target=self.capture;buf=self.buffer
        if not buf:
            self.status("Matn tanilmadi. Yana ayting yoki «Bekor qilish»ni bosing.");return
        if sensitive(buf):
            self.reset();self.status("Maxfiy matn rad etildi.");return
        if action=="site" and norm(buf) not in SITES:
            self.reset();self.status("Sayt ro‘yxatda yo‘q. Manzil ochilmadi.");return
        self.stage(action,target,buf)
    def manual_cancel(self):
        if self.mode in ("dictation","pending"):
            self.reset();self.status("Bekor qilindi. Qoralama o‘chirildi.")
    def dictate(self,text,a,confidence,average):
        if a in ("cancel","sleep"):
            self.reset("sleep" if a=="sleep" else "ready");self.status("Qoralama bekor qilindi.");return
        if a=="finish":self.manual_finish();return
        if a in EDITS and self.capture[0]=="dictate":
            if a=="undo_word":self.buffer=" ".join(self.buffer.split()[:-1])
            elif a=="restart_text":self.buffer=""
            elif self.buffer:
                self.buffer=self.buffer.rstrip(".,? ")+{"period":".","comma":",","question":"?"}[a]
        else:
            if prefixed(text):
                self.status("Matn yozilyapti. «Yordamchi tamom» yoki «Yordamchi bekor qil».");return
            score=average if average is not None else confidence
            if not math.isfinite(score) or not .50<=score<=1 or "[unk]" in text:
                self.status("Gap aniq tanilmadi. Qaytadan ayting.");return
            raw=self.buffer+" "+text
            if sensitive(raw):
                self.reset();self.status("Maxfiy ma’lumotga o‘xshaydi. Qoralama tozalandi.");return
            if len(" ".join(raw.split()))>MAX_TEXT:
                self.status("400 belgi chegarasi. So‘nggi ibora qo‘shilmadi.");return
            self.buffer=clean_text(raw)
        self.preview(self.buffer)
        self.status(f"{len(self.buffer)}/{MAX_TEXT} belgi. «Yordamchi tamom» bilan yakunlang.")
        if len(self.buffer)>=MAX_TEXT:self.manual_finish()
    def feed(self,text,confidence=1.,average=None,*,review=False):
        self.tick()
        if self.mode=="stopped":return
        a=accepted_intent(text,confidence,average)
        if self.live and review and not a and self.mode=="ready":
            a=review_only_launch(text,confidence,average)
        if a=="stop":
            self.reset("stopped");self.status("Mikrofon o‘chirildi.");return
        if self.mode=="sleep":
            if a=="wake":
                self.start();self.status("Uyg‘otish buyrug‘i tanildi. Buyruq ayting.")
            else:self.status("Kutish rejimi. Faollashtirish uchun «Yordamchi tingla» deb ayting.")
            return
        if self.mode=="dictation":
            self.dictate(text,a,confidence,average);return
        if self.mode=="pending":
            if a in ("cancel","sleep"):
                self.reset("sleep" if a=="sleep" else "ready");self.status("Bekor qilindi.");return
            if a=="confirm" and not self.live and self.exe.dry:
                self.approve(self.serial)
            else:self.status("Ovoz bilan tasdiqlanmaydi. Tugmani bosing yoki «Yordamchi bekor qil» deng.")
            return
        if self.live and a=="confirm":
            self.emit("heard","Ovozli tasdiq qabul qilinmaydi")
            self.status("Faqat oynadagi «Tasdiqlash» tugmasi amalni tasdiqlaydi.");return
        if not a:
            if self.live or prefixed(text):
                self.emit("heard","Aniq tanilmadi")
                self.status("«Yordamchi» deb boshlang. Masalan, «Yordamchi, kalkulyatorni och».")
            return
        self.emit("heard",LABEL.get(a,"Buyruq"))
        if self.live and average is not None:self.emit("score",round(100*average))
        if a=="wake":
            self.start();self.status("Uyg‘otish buyrug‘i tanildi. Buyruq ayting.");return
        if a=="sleep":
            self.reset("sleep");self.status("Mikrofon yoqilgan. Qaytish uchun «Yordamchi tingla».");return
        if a in ("confirm","cancel","finish") or a in EDITS:
            self.status("Kutilayotgan amal yoki qoralama yo‘q.");return
        try:
            if self.live and a in LAUNCH_ACTIONS and (review or not direct_open(a,text)):
                self.stage(a);return
            if a in FREE:
                self.begin(a,self.exe.target_for(a) if a=="dictate" else None);return
            if a in CLOSES:self.stage(a,self.exe.target_for(a));return
            if a=="close_last":
                if not self.last or self.last[1] is None:
                    self.status("Avval ishlatilgan oyna aniqlanmadi.");return
                w=self.exe.verify("close_window",self.last[1])
                self.stage("close_window",w);return
            if a in PLANS or a in ("shot","switch"):
                self.stage(a);return
            repeat_target=None
            if a=="repeat":
                if not self.last or self.last[0] not in ("louder","quieter","up","down"):
                    self.status("Takrorlanadigan amal yo‘q. 20 soniya ichida ovoz yoki sahifa siljitishni takrorlash mumkin.");return
                a,target,_=self.last
                if target:repeat_target=self.exe.verify(a,target)
            target=repeat_target or (self.exe.target_for(a) if a in NAV or a in ("up","down") else None)
            self.last=None
            self.status(self.exe.execute(a,target))
            if a in ("louder","quieter","up","down") or a in NAV:self.remember(a,target)
            elif a in ("calculator","editor","files","firefox") and self.exe.launched:
                self.remember(a,self.exe.launched)
        except RuntimeError as err:self.status(str(err))
        except Exception:self.status("Amal bajarilmadi. Oyna yoki vositani tekshiring.")
