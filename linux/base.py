#!/usr/bin/env python3
"""Local Uzbek voice controller. Mic off until explicitly started."""
import argparse, datetime, json, os, queue, re, shutil, subprocess, threading, unicodedata
from pathlib import Path
RATE=16000
MODEL=Path(__file__).resolve().parent/"runtime/model"
CONF=0.70
PREFIXES=("marjona","marjon","yordamchi")

def norm(text):
    text=unicodedata.normalize("NFKC",text).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", text.translate(str.maketrans("","","’‘ʻʼ'`´"))).split())

PHRASES={
"wake":("tingla","uygon","uyg'on"),"sleep":("uxla","dam ol","kut"),
"stop":("toxta","to'xta","mikrofonni ochir","mikrofonni o'chir"),
"firefox":("brauzerni och","firefoxni och","firefox och","brauzer och"),
"chatgpt":("suhbatni och","chat gpt ni och","chatgptni och","chatgpt och","chat ji pi ti ni och","chat gpt och"),
"files":("fayllarni och","fayl menejerini och","fayllar och"),
"calculator":("kalkulyatorni och","kalkulyator och","hisoblagichni och"),
"switch":("oynani almashtir","keyingi oynaga ot","keyingi oynaga o't"),
"up":("tepaga sur","yuqoriga sur","tepaga"),"down":("pastga sur","pastga ot","pastga"),
"louder":("ovozni kotar","ovozni oshir","ovozni baland qil"),"quieter":("ovozni past qil","ovozni pasaytir","ovozni kamaytir"),
"mute":("ovozni ochir","ovozni o'chir",),"unmute":("ovozni yoq",),
"shot":("skrinshot ol","skrin shot ol","ekranni rasmga ol","ekran rasmini ol"),
}
LOOKUP={norm(v):k for k,values in PHRASES.items() for v in values}
LABEL={"wake":"Faol","sleep":"Uyqu","stop":"Mikrofon o‘chdi","firefox":"Firefox",
"chatgpt":"ChatGPT","files":"Fayllar","calculator":"Kalkulyator","switch":"Keyingi oyna",
"up":"Tepaga","down":"Pastga","louder":"Ovoz +5%","quieter":"Ovoz −5%",
"mute":"Ovoz o‘chdi","unmute":"Ovoz yoqildi","shot":"Ekran rasmi"}
def decide(text,awake,confidence=1.0):
    if not CONF<=confidence<=1: return None,awake
    words=norm(text).split()
    if not words or words[0] not in PREFIXES:return None,awake
    action=LOOKUP.get(" ".join(words[1:]))
    if action=="wake":return action,True
    if action=="stop":return action,False
    if action=="sleep" and awake:return action,False
    return (action,awake) if awake else (None,awake)

class Executor:
    APPS={"firefox":["firefox"],"chatgpt":["chatgpt"],"files":["thunar"],"calculator":["galculator"]}
    KEYS={"switch":"alt+Tab","up":"Page_Up","down":"Page_Down"}
    def __init__(self,dry=False):self.dry=dry;self.commands=[]
    def cmd(self,argv,output=False,launch=False):
        self.commands.append(list(argv))
        if self.dry:return "Volume: 32768 / 50% / -18.00 dB" if output else ""
        if not shutil.which(argv[0]):raise RuntimeError(f"{argv[0]} topilmadi")
        if launch:
            subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            return ""
        res=subprocess.run(argv,check=True,timeout=8,capture_output=True,text=True)
        return res.stdout if output else ""
    def perform(self,a):
        if a in ("wake","sleep","stop"):return LABEL[a]
        if a in self.APPS:
            argv=self.APPS[a]
            if a=="chatgpt" and not self.dry and not shutil.which(argv[0]):argv=["firefox","https://chatgpt.com/"]
            self.cmd(argv,launch=True)
        elif a in self.KEYS:self.cmd(["xdotool","key","--clearmodifiers",self.KEYS[a]])
        elif a in ("louder","quieter"):
            out=self.cmd(["pactl","get-sink-volume","@DEFAULT_SINK@"],output=True)
            vals=[int(v) for v in re.findall(r"\b(\d+)%",out)]
            if not vals:raise RuntimeError("Ovoz darajasi aniqlanmadi")
            target=max(0,min(100,max(vals)+(5 if a=="louder" else -5)))
            self.cmd(["pactl","set-sink-volume","@DEFAULT_SINK@",f"{target}%"])
        elif a in ("mute","unmute"):self.cmd(["pactl","set-sink-mute","@DEFAULT_SINK@","1" if a=="mute" else "0"])
        elif a=="shot":
            folder=Path.home()/"Pictures/Marjona-Screenshots"
            if not self.dry:folder.mkdir(parents=True,exist_ok=True)
            dest=folder/("ekran-"+datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".png")
            self.cmd(["xfce4-screenshooter","-f","-s",str(dest)])
            return f"Ekran rasmi: {dest.name}"
        else:raise ValueError("Noma’lum buyruq")
        return LABEL[a]
