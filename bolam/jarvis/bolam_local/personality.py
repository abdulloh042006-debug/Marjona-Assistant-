"""Shared local tone policy. Only fixed, reviewed text can leave this module."""
from __future__ import annotations

import math
import re
import time
import unicodedata
import uuid
from pathlib import Path

from . import prefs

# Each row holds a friendly reaction and its explicit playful alternative.
# Both use the existing pet bridge, without triggering audio.
LINES = {
    "mood": ("Kayfiyatim yaxshi, rahmat! Sizniki-chi?", "Kayfiyatim zo‘r! Choyga ham tayyorman."),
    "greet": ("Salom! Sizni ko‘rib xursandman.", "Salom! Bugun nima qiziqchilik qilamiz?"),
    "cheer": ("Bir qadamdan boshlaymiz. Siz uddalaysiz!", "Bir qadam sizdan, bir qarsak mendan!"),
    "play": ("Keling, birga o‘ynaymiz!", "Qani, meni ushlay olasizmi?"),
    "calm": ("Bir oz dam olamiz. Men shu yerdaman.", "Biroz tin olaylik. Choy ham sovib qolmasin!"),
    "focus": ("Bitta ishni tanlaymiz. Nimadan boshlaymiz?", "Ishga kirishamiz! Tanaffusni ham unutmaymiz."),
    "thanks": ("Arzimaydi! Yana yordam kerakmi?", "Marhamat! Bitta tabassum kifoya."),
    "normal": ("Oddiy rejimga qaytdim.", "Oddiy rejimga qaytdim."),
    "playful": ("Hazil rejimi yoqildi.", "Hazil rejimi yoqildi. Choyni siz damlaysiz!"),
    "voice": ("Gapiring f1 ovoz sinovi.", "Gapiring f1 ovoz sinovi."),
    "grumpy": ("Injiq rejim yoqildi.", "Injiq rejim yoqildi. Choyim sovib qolmasin!"),
    "kind": ("Keling, muloyim gaplashamiz.", "Hazil mayli, bir-birimizni asraylik."),
}

GRUMPY = {
    "mood": "Choyim sovib qoldi, lekin sizni ko‘rib xursandman!",
    "greet": "Salom! Bugun biroz injiqman.",
    "focus": "Xo‘p, avval ish, keyin choy!",
}

# Exact legacy v1 messages remain valid. Do not accept arbitrary text from disk.
LEGACY = {
    "friendly": {"Salom! Bolam shu yerda.", "Qalaysan, do'stim?", "Zo'r ish! Barakalla!",
                 "Bugun ham uddalaymiz!", "Mayli, birga tinchlanamiz.", "Hammasi joyida bo'ladi."},
    "playful": {"Qani, o'ynaymizmi?", "Meni ushlay olasanmi?", "Diqqat! Ish boshlandi.",
                "Birinchi ish, keyin dam!"},
    "grumpy": {"Voy, yana nima bo'ldi?", "Xo'p, xo'p, shoshmaymiz!"},
}


def normalized(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"['‘’ʻʼ\x60]", "", text)
    return " ".join(re.findall(r"[^\W_]+", text))


def intent(text):
    if len(text) > 240 or not text.isprintable():
        return None
    key = normalized(text)
    key = re.sub(r"^(?:jarvis|jarvisjon|marjona|bolam)\s+", "", key)
    greeting = re.match(r"^(salom|assalomu alaykum|assalom|xayrli (?:tong|kun|kech))\b", key)
    if greeting:
        key = key[greeting.end():].strip()
        if not key:
            return "greet"
    key = re.sub(r"^(?:jarvis|marjona|bolam|iltimos)\s+", "", key)
    if not key and greeting:
        return "greet"
    for pattern, name in (
        (r"(?:bugun )?(?:sizning )?kayfiyati(?:ngiz|ng)(?: bugun)? (?:qanday|qanaqa|yaxshimi|qal[a]?y)", "mood"),
        (r"(?:bugun )?(?:qalaysiz|qandaysiz|yaxshimisiz|ishlaringiz qanday|ahvolingiz qanday)", "mood"),
        (r"(?:meni |kayfiyatimni )?(?:ruhlantir|k[ou]tar|xursand qil)(?:ing)?", "cheer"),
        (r"(?:birga |qani )?(?:oynaylik|oynaymizmi|oyna|hazil qil)", "play"),
        (r"(?:meni )?(?:tinchlantir|tinchlantiring|biroz dam olaylik|dam olaylik)", "calm"),
        (r"(?:ishga kirishamiz|ishni boshlaymiz|diqqatni jamlaylik|ishlaylik)", "focus"),
        (r"(?:katta )?rahmat(?: sizga)?", "thanks"),
        (r"(?:(?:shox|hazil|hazilkash|dagal hazil) rejim(?:iga|ga) ot|(?:shox|hazil|hazilkash|dagal hazil) rejim(?:i)?ni yoq|shox bol)", "playful"),
        (r"(?:injiq|jahldor) (?:rejimga ot|rejim(?:i)?ni yoq)", "grumpy"),
        (r"hazil qilma (?:oddiy|odatiy|normal) rejimga qayt", "normal"),
        (r"(?:injiq|jahldor) rejim(?:i)?ni ochir", "normal"),
        (r"(?:pet|gapiring f1) ovozini (?:sina|sinab kor)", "voice"),
        (r"(?:(?:odatdagi|oddiy|odatiy|normal) (?:rejim|holat)(?:ga|iga) (?:qayt|ot)|(?:shox|hazil|hazilkash|dagal hazil) rejim(?:i)?ni ochir|hazilni toxtat)", "normal"),
    ):
        if re.fullmatch(pattern, key):
            return name
    return None


def _terms(home):
    """Read the private local vocabulary only after explicit opt-in.

    Use it as a negative filter, never as text, instructions or a prompt.
    """
    try:
        folder = Path(home) / "Downloads"
        if folder.is_symlink():
            return frozenset()
        data = prefs.read_json(folder / "dirty.json", 32768)
        if not isinstance(data, dict) or len(data) != 1:
            return frozenset()
        items, = data.values()
        if isinstance(items, list) and 0 < len(items) <= 1024:
            return frozenset(normalized(item) for item in items
                             if isinstance(item, str) and 2 <= len(item) <= 64 and item.isprintable())
    except (OSError, ValueError, RecursionError):
        pass
    return frozenset()


def line(name, home, text=""):
    mode = prefs.tone(home)
    if name == "voice":
        return "friendly", LINES[name][0]
    phrase = LINES[name][int(mode != "friendly")]
    if mode == "grumpy":
        phrase = GRUMPY.get(name, phrase)
    if mode != "friendly":
        blocked = _terms(home)
        words = " " + normalized(text + " " + phrase) + " "
        if any(token and f" {token} " in words for token in blocked):
            return "friendly", LINES["kind"][0]
    return mode, phrase


def answer(name, home, *, request_id=None):
    from . import delivery
    return delivery.reply(home, name, request_id)


def valid(event, home, now):
    """Allow only reviewed text, rechecking the current mode on consumption."""
    try:
        if not isinstance(event, dict) or set(event) != {"version", "created_at", "id", "mood", "text"}:
            return False
        timestamp = event["created_at"]
        if type(timestamp) not in (float, int) or not math.isfinite(timestamp):
            return False
        if not -2 <= now - timestamp <= 30 or uuid.UUID(event["id"]).version != 4:
            return False
        tag, phrase = event["mood"], event["text"]
        if type(event["version"]) is not int or event["version"] != 1 or tag not in LEGACY:
            return False
        if phrase in LEGACY[tag] or (tag == "friendly" and phrase in (LINES["kind"][0], LINES["voice"][0])):
            return True
        mode = prefs.tone(home)
        if tag != mode:
            return False
        return any(phrase == (GRUMPY.get(name, pair[1]) if mode == "grumpy" else pair[int(mode == "playful")])
                   for name, pair in LINES.items() if name != "voice")
    except (TypeError, KeyError, ValueError, AttributeError, RecursionError, OverflowError):
        return False


def read_event(path, last="", now=None):
    try:
        path = Path(path)
        if not path.parent.is_symlink():
            event = prefs.read_json(path, 4096)
            if valid(event, path.parent.parent, time.time() if now is None else now) and event["id"] != last:
                return event
    except (OSError, ValueError, RecursionError):
        pass
    return None
