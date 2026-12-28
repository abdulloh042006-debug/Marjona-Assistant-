"""Local Uzbek command parser. No partial substring match or free-form execution."""
from __future__ import annotations
import math, re, unicodedata
from base import norm as basic_norm, PREFIXES, CONF
_CYR = str.maketrans(dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшъьэюяўқғҳ",
    ["a","b","v","g","d","e","yo","j","z","i","y","k","l","m","n","o","p","r","s","t","u","f","x","ts","ch","sh","","","e","yu","ya","o","q","g","h"])))
def norm(t):
    return basic_norm(unicodedata.normalize("NFKC",t).casefold().translate(_CYR))

EXTRA={
 "wake":("salom","tinglashni boshla","men bilan gaplash"),
 "stop":("tinglashni to'xtat","mikrofonni to'xtat","to'xtang"),
 "sleep":("kutib tur","biroz dam ol"),
 "firefox":("brauzerni ochib ber","brauzerni oching","brauzerni ochib bering","firefox ochib ber","internetni och","internetni ochib ber","brauzer ochib ber","brauzerni ishga tushir"),
 "calculator":("hisoblagich och","hisoblagichni oching","hisoblagichni ochib ber","hisoblagichni ochib bering","hisoblagich ochib ber","hisob kitobni och","hisob kitob","hisoblash dasturini och","kalkulyatorni ochib ber","kalkulyatorni oching","kalkulyatorni ochib bering","kalkulatorni och","kalkulyatorni ishga tushir"),
 "chatgpt":("suhbatni ochib ber","chat gpt ni ochib ber","suhbatni oching"),
 "files":("fayllarni ochib ber","fayllarni oching","fayllarni ochib bering","papkani och","papkalarni och","fayllarimni och"),
 "editor":("daftarni och","daftar och","muharrirni och","matn muharririni och","muharrir ochib ber","muharrirni ochib ber","matn muharririni ochib ber"),
 "dictate":("gapimni yozib ber","yozishni boshlang","matn yozib ber","aytganimni yoz","matnni yozib ber","yozib ol","men aytaman sen yoz"),
 "search":("internetdan izla","internetdan qidir","internetdan qidirib ber","qidirib ber","qidiruvni boshla"),
 "site":("saytni ochib ber",),
 "back":("orqaga","oldingi sahifaga qayt"),
 "forward":("oldinga","keyingi sahifaga o't"),
 "new_tab":("yangi varaq ochib ber","yangi varaqni och","yangi sahifa ochib ber","yangi oyna och"),
 "prev_tab":("oldingi varaqni ko'rsat",),
 "next_tab":("keyingi varaqni ko'rsat",),
 "close_firefox":("brauzerni yopib ber","brauzerni yoping","brauzer yop"),
 "close_tab":("varaqni yopib ber",),
 "close_window":("oynani yopib ber",),
 "up":("yuqoriga","tepaga o't","bir oz tepaga","tepaga ko'tar"),
 "down":("pastga tush","bir oz pastga","pastga o't"),
 "louder":("ovozni biroz oshir","ovozni oshirib ber","balandroq qil","ovozni balandroq qil","ovozni ko'tarib ber","ovozni sal oshir"),
 "quieter":("ovozni biroz pasaytir","ovozni pasaytirib ber","pastroq qil","ovozni pastroq qil","ovozni sal past qil"),
 "mute":("ovozni o'chirib qo'y",),
 "unmute":("ovozni yoqib qo'y",),
 "help":("yordam","qanday buyruqlar bor","buyruqlarni ko'rsat"),
 "cancel":("bekor qilish","kerak emas","hech narsa qilma"),
 "finish":("yozishni to'xtat","yozish tamom","matn tayyor"),
 "time":("soat necha","soat necha bo'ldi","hozir soat necha","vaqtni ayt"),
 "date":("bugun qaysi kun","bugun qanday kun","bugungi sana","sanani ayt"),
 "check":("meni eshityapsanmi","eshityapsanmi","ovozimni eshityapsanmi","meni eshitdingmi"),
 "repeat":("yana","yana bir marta","takrorla","shuni qaytar","yana takrorla"),
 "undo_word":("oxirgi so'zni o'chir","oxirgi so'zni olib tashla","bir so'z qaytar"),
 "restart_text":("qaytadan yoz","boshidan yoz","matnni tozala"),
 "comma":("vergul","vergul qo'y"),
 "period":("nuqta","nuqta qo'y"),
 "question":("savol belgisi","savol belgisi qo'y"),
 "close_last":("uni yop","shu oynani yop","shuni yop"),
 "editor+dictate":("muharrir och keyin matn yoz","muharrir och va matn yoz","muharrirni ochib matn yozib ber","daftarni och va matn yoz","muharrir ochib matn yoz","daftar och keyin yozishni boshla","muharrir och so'ng gapimni yoz"),
 "firefox+new_tab":("brauzerni och keyin yangi varaq och","brauzerni och va yangi varaq och","brauzer och keyin yangi varaq och","brauzerda yangi varaq och","brauzerni ochib yangi varaq och","brauzerni och va yangi sahifa och"),
 "files+calculator":("fayllarni och keyin hisoblagichni och","fayllar va hisoblagichni och","fayllarni va kalkulyatorni och"),
 "calculator+files":("hisoblagichni och keyin fayllarni och","hisoblagich va fayllarni och","kalkulyator va fayllarni och"),
}
LABELS={"time":"Hozirgi vaqt","date":"Bugungi sana","check":"Ovoz sinovi","repeat":"Yana bir marta",
 "undo_word":"Oxirgi so‘zni olib tashlash","restart_text":"Boshidan yozish","comma":"Vergul","period":"Nuqta","question":"So‘roq belgisi","close_last":"Avvalgi oynani yopish",
 "editor+dictate":"Yangi Mousepad oynasi → diktovka", "firefox+new_tab":"Firefox → yangi bo‘sh varaq",
 "files+calculator":"Fayllar → hisoblagich","calculator+files":"Hisoblagich → fayllar",
 "finish":"Matn tayyor","cancel":"Bekor qilish","confirm":"Tasdiqlash"}
EDITS={"undo_word","restart_text","comma","period","question"}
PLANS={"editor+dictate","firefox+new_tab","files+calculator","calculator+files"}
POLITE={"calculator","firefox","files","editor","new_tab","dictate","time","date","check","help","search","louder","quieter",*PLANS}
RELAX={"wake","firefox","files","calculator","editor","time","date","check","help","cancel","stop"}
FILLERS=("iltimos men uchun ","men uchun iltimos ","menga hozir ","hozir menga ","men uchun ","menga bir ","iltimos bir ","hozir ","iltimos menga ","menga iltimos ","iltimos ","menga ","qani ","avval ","salom ")
REJECT=("ochma","ochmang","yopma","yopmang","yozma","qilma","kerak emas","yoqma","yuborma","yubor","ishlatma","tegma","emas","o'chirma","tasdiqlama","tasdiqlamayman","terminalni och","fayllarni o'chir","parolni yoz")
# Uzbek small Vosk model has no single "kalkulyatorni" token. Only whole,
# known-word phone approximations with an explicit open verb are permitted.
SOUNDS=("kal kul ya torni","kal kul ya tor")
SOUND_PHRASES=tuple(s+" "+end for s in SOUNDS for end in ("och","ochib ber"))
def merge(old):
    return {k:tuple(dict.fromkeys((*old.get(k,()),*EXTRA.get(k,())))) for k in dict.fromkeys([*old,*EXTRA])}

def prefixed(text):
    first=norm(text).split()[:1]
    return bool(first and first[0] in PREFIXES)

class Uzbek:
    def __init__(self,phrases):
        self.phrases=phrases
        self.lookup={norm(x):k for k,items in phrases.items() for x in items}
        self.lookup.update({x:"calculator" for x in SOUND_PHRASES})
    def intent(self,text):
        # Never strip shell, URL or OOV markers into an executable intent.
        if len(text)>180 or re.search(r"[^\w ’‘ʻʼ'‘\x60´.,!?-]",text):return None
        parts=norm(text).split()
        if not parts or parts[0] not in PREFIXES:return None
        tail=" ".join(parts[1:])
        if parts[:2]==["marjon","a"]:tail=" ".join(parts[2:])
        if tail in self.lookup:return self.lookup[tail]
        for pre in FILLERS:
            if tail.startswith(pre):
                tail=tail[len(pre):]
                break
        for post in (" bera olasizmi iltimos"," bera olasanmi iltimos"," bersangiz boladimi"," berolasizmi"," bersangiz"," iltimos"," mumkinmi"," bera olasanmi"," bera olasizmi"," rahmat"):
            if tail.endswith(post):
                tail=tail[:-len(post)]
                if tail.endswith(" ochib"):tail+=" ber"
                break
        key=self.lookup.get(tail)
        return key if key in POLITE else None
    def accept(self,text,confidence=1.,average=None):
        if not math.isfinite(confidence) or not 0<=confidence<=1:return None
        if average is not None and (not math.isfinite(average) or not 0<=average<=1):return None
        key=self.intent(text)
        if confidence>=CONF:return key
        # A complete plan may only stage a visible review. No step runs on speech.
        if key in PLANS and confidence>=.50 and average is not None and average>=.83:return key
        if key=="calculator" and "kal kul ya tor" in text and confidence>=.48 and average is not None and average>=.82:return key
        if key in RELAX and confidence>=.60 and average is not None and average>=.85:return key
        return None
    def grammar(self,model):
        from functools import lru_cache
        @lru_cache(maxsize=1200)
        def known(w):return model.vosk_model_find_word(w)>=0
        g=set();covered=set()
        for prefix in PREFIXES:
            if not known(prefix):continue
            for key,variants in self.phrases.items():
                for raw in variants:
                    raw=raw.replace("’","'").replace("ʻ","'")
                    if all(known(w) for w in raw.split()):
                        g.add(prefix+" "+raw);covered.add(key)
            for raw in (*SOUND_PHRASES,"iltimos hisoblagichni ochib ber","menga hisoblagichni ochib bering","iltimos brauzerni oching","iltimos fayllarni ochib ber","iltimos muharrir ochib matn yoz"):
                if all(known(w) for w in raw.split()):g.add(prefix+" "+raw)
            # Give the recognizer explicit negative alternatives, never counted as commands.
            for neg in (*REJECT,"brauzerni ochma","hisoblagichni ochma","brauzerni yopma","hisoblagichni och va terminalni och"):
                if all(known(w) for w in neg.split()):g.add(prefix+" "+neg)
        if set(self.phrases)-covered:
            raise RuntimeError("Modelda ibora yetishmaydi: "+", ".join(sorted(set(self.phrases)-covered)))
        return sorted(g)+["[unk]"]
