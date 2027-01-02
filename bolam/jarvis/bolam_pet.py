"""Optional JARVIS v2.0.4 user plugin for the Bolam companion.
No network, subprocess, credentials, microphone, or arbitrary path input.
"""
import random
import time
import uuid
from pathlib import Path

PLUGIN = {
    "name": "bolam_pet",
    "description": "Use only on an explicit request to greet, cheer, calm or play with the Bolam desktop pet. Sends a short predefined Uzbek bubble, never executes commands, changes settings or sends arbitrary text.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "intent": {"type": "STRING", "enum": ["greet", "cheer", "play", "grumpy", "calm", "focus"], "description": "The requested safe pet reaction"}
        },
        "required": ["intent"]
    },
    "isolation": "process"
}

# Small deterministic intent catalogue (not a trained LLM).
RESPONSES = {
    "greet": ("friendly", ("Salom! Bolam shu yerda.", "Qalaysan, do'stim?")),
    "cheer": ("friendly", ("Zo'r ish! Barakalla!", "Bugun ham uddalaymiz!")),
    "play": ("playful", ("Qani, o'ynaymizmi?", "Meni ushlay olasanmi?")),
    "grumpy": ("grumpy", ("Voy, yana nima bo'ldi?", "Xo'p, xo'p, shoshmaymiz!")),
    "calm": ("friendly", ("Mayli, birga tinchlanamiz.", "Hammasi joyida bo'ladi.")),
    "focus": ("playful", ("Diqqat! Ish boshlandi.", "Birinchi ish, keyin dam!"))
}

def write_event(intent, *, home=None, now=None, choose=None):
    if intent not in RESPONSES:
        raise ValueError("Unknown intent")
    mood, phrases = RESPONSES[intent]
    home = Path.home() if home is None else Path(home)
    from bolam_local import delivery
    event = {"version": 1, "id": str(uuid.uuid4()),
             "created_at": time.time() if now is None else now,
             "mood": mood, "text": (choose or random.choice)(phrases)}
    delivery.put(home, event, now=now)
    return event

def run(parameters: dict, player=None, session_memory=None) -> str:
    if not isinstance(parameters, dict):
        return "Bolam reaksiya turini tushunmadi."
    intent = parameters.get("intent")
    if not isinstance(intent, str) or intent not in RESPONSES:
        return "Bolam uchun greet, cheer, play, grumpy, calm yoki focus turini tanlang."
    try:
        write_event(intent)
    except (OSError, ValueError):
        return "Bolam bilan mahalliy bog'lanish ishlamadi."
    return "Bolam uchun reaksiya navbatga qo'yildi. Pet ishga tushgan va ko'prik yoqilgan bo'lsa ko'rinadi."
