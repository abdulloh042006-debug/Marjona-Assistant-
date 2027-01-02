"""Synthetic cross-process producer and consumer test for a disposable install."""
import os
import subprocess
from pathlib import Path

from tests.test_ai_archive import desktop
from tests.test_bolam_inputs import native
from bolam_local import delivery, personality


def test_two_installed_entrypoints(native):
    n = native
    root = Path(os.environ["BOLAM_PET_ROOT"])
    assert root.is_relative_to("/lab") and n.home.is_relative_to("/tmp")
    assert Path(delivery.__file__).resolve().is_relative_to(Path.cwd() / "bolam_local")
    assert (root / "bolam_local/delivery.py").read_bytes() == Path(delivery.__file__).read_bytes()

    def consume(mode):
        subprocess.run(["/usr/bin/python3", "-IB", str(Path(__file__).with_name("verify-pet.py")),
                        str(root), mode], timeout=18, check=True,
                       env=dict(HOME=str(n.home), LANG="C.UTF-8", PATH="/usr/bin:/bin", BOLAM_PET_QA="1"))

    n.typed("Hazil rejimini yoq")
    assert delivery.claim(n.home)["mood"] == "playful"
    question = "Salom, bugun kayfiyatingiz qanday?"
    n.typed(question)
    n.voice(question)
    assert n.statuses[-2:] == ["SYS: " + personality.LINES["mood"][1]] * 2
    assert [r["state"] for r in delivery.receipts(n.home)[-2:]] == ["queued", "queued"]
    consume("pair")
    n.typed("Pet holati")
    assert n.statuses[-1].endswith("Pet xabarni chizdi. Ovoz so‘ralmadi.")
    consume("restart")
    n.voice("Pet ovozini sinab ko‘r")
    assert delivery.receipts(n.home)[-1]["voice"] == "pending"
    n.typed("Hazil qilma, oddiy rejimga qayt")
    assert delivery.receipts(n.home)[-2]["voice"] == "cancelled"
    consume("reset")
    if (root / "voices/manifest.json").is_file():
        consume("voice")
        n.voice("Pet ovozi holati")
        assert n.statuses[-1].endswith("Pleyer f1 ijrosini muvaffaqiyatli yakunladi.")
    consume("restart")
    assert not n.recorded.sent and not n.recorded.found
