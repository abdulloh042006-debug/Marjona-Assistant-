"""Exercise real Adventure.tick and Cairo drawing offscreen, in a temporary HOME.

The optional cache test uses ALSA's null sink only. Never open an audio device.
"""
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

root, mode = Path(sys.argv[1]), sys.argv[2]
if (root.resolve() != root or not root.is_relative_to("/lab")
        or not Path.home().is_relative_to("/tmp") or os.getenv("BOLAM_PET_QA") != "1"
        or Path("/dev/snd").exists() or os.environ.get("DISPLAY")):
    raise SystemExit("Use the private test namespace")
sys.path.insert(0, str(root))
import cairo
import pet
import pet_consumer as bridge
from bolam_local import delivery, personality

home = Path.home()
obj = object.__new__(pet.Adventure)
enhanced = hasattr(obj, "voice_test")
obj.delivery = bridge.Consumer(root, enhanced=enhanced)
obj.mood = pet.Mood()
obj.win = SimpleNamespace(queue_draw=Mock(), get_window=lambda: None)
obj.screen = SimpleNamespace(is_composited=lambda: True)
obj.drag, obj.hidden, obj.phase = None, False, "ground"
obj.bridge_enabled = True
obj.state, obj.frame, obj.action_until, obj.t0 = "idle", 0, 0, time.monotonic()
obj.text, obj.text_until = "", 0
obj.size, obj.canvasw, obj.spriteh, obj.bh, obj.ox = 126, 232, 136, 48, 53
# Stop before unrelated window movement, pointer handling or ambient behavior.
obj.advance_behavior = lambda *_: setattr(obj, "hidden", True)


def tick():
    obj.delivery.next_poll = 0
    obj.hidden = False
    assert obj.tick()
    obj.hidden = False


def paint(expected):
    tick()
    assert obj.text == expected and obj.win.queue_draw.called
    assert obj.delivery.pending and obj.delivery.voice.worker is None
    item, _ = obj.delivery.pending
    assert next(r for r in delivery.receipts(home) if r["id"] == item["id"])["state"] == "claimed"
    obj.cached = {}
    obj.atlas = {obj.state: [pet.extra_atlas()[obj.state][0]]}
    obj.prep()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 232, 200)
    obj.draw(obj.win, cairo.Context(surface))
    surface.flush()
    assert any(bytes(surface.get_data()[:surface.get_stride()*40]))
    receipt = next(r for r in delivery.receipts(home) if r["id"] == item["id"])
    assert receipt["state"] == "displayed"
    return receipt


if mode == "pair":
    assert obj.mood.mode == "playful"
    for _ in range(2):
        assert paint(personality.LINES["mood"][1])["voice"] == "off"
    assert obj.delivery.voice.worker is None
    print("Two distinct Qt events painted by Adventure.draw, audio off")
elif mode == "restart":
    tick()
    assert obj.delivery.pending is None and not obj.win.queue_draw.called
    assert obj.delivery.voice.worker is None
    print("Fresh consumer process, zero replay")
elif mode == "reset":
    assert obj.mood.mode == "friendly"
    assert paint(personality.LINES["normal"][0])["voice"] == "off"
    assert obj.delivery.voice.worker is None
    print("Compound reset, pending voice cancelled")
elif mode == "voice":
    assert enhanced and not Path("/dev/snd").exists()
    assert all(bridge.pcm(root / "voices", name) for name in
               ("hello", "cheer", "play", "grumpy", "focus", "return"))
    player = ["/usr/bin/aplay", "-D", "null", "-q", "-t", "raw", "-f", "S16_LE", "-r", "24000", "-c", "1"]
    with patch.object(bridge, "player", return_value=player):
        obj.voice_test()
        paint(personality.LINES["voice"][0])
        obj.delivery.voice.worker.join(8)
        assert not obj.delivery.voice.worker.is_alive()
    assert delivery.receipts(home)[-1]["voice"] == "played"
    print("6/6 f1 files verified. Explicit menu -> worker -> ALSA null exit 0, no speaker")
else:
    raise SystemExit("Unexpected test")
