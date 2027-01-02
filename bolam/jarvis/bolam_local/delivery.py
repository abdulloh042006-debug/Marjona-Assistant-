"""Owner-local, bounded FIFO and at-most-once bubble/audio receipts.

We commit a claim before touching the UI. A killed consumer may lose that one
bubble, but cannot replay it or the sound. A claim is not a display receipt.
"""
from __future__ import annotations

import os
import sqlite3
import stat
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import personality, prefs

LIMIT, HISTORY, TTL = 16, 128, 30
FILE = "delivery.sqlite3"


@contextmanager
def _open(home):
    folder = prefs.bridge(home, create=True)
    path = folder / FILE
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                or st.st_mode & 0o077 or st.st_size > 1024 * 1024):
            raise OSError("Unsafe pet journal")
    finally:
        os.close(fd)
    db = None
    try:
        db = sqlite3.connect(path, timeout=.08, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA max_page_count=256")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS events(
            id TEXT PRIMARY KEY, created REAL NOT NULL, mood TEXT NOT NULL,
            phrase TEXT NOT NULL, state TEXT NOT NULL, voice TEXT NOT NULL)""")
        yield db
        db.commit()
    except sqlite3.Error:
        raise OSError("Pet journal unavailable") from None
    finally:
        if db is not None:
            db.close()


def _expire(db, now):
    db.execute("""UPDATE events SET
        state=CASE WHEN state='displayed' THEN state ELSE 'expired' END,
        voice=CASE WHEN voice IN ('pending','playing') THEN 'cancelled' ELSE voice END
        WHERE (created<? OR created>?) AND
            (state IN ('queued','claimed') OR voice IN ('pending','playing'))""", (now-TTL, now+2))


def set_tone(home, mode):
    # Serialize changing the preference with claims, new events and audio start.
    with _open(home) as db:
        _reset(db, home, mode)


def _reset(db, home, mode):
    db.execute("""UPDATE events SET
        state=CASE WHEN state IN ('queued','claimed') THEN 'cancelled' ELSE state END,
        voice=CASE WHEN voice IN ('pending','playing') THEN 'cancelled' ELSE voice END
        WHERE state IN ('queued','claimed') OR voice IN ('pending','playing')""")
    prefs.save(home, "tone.json", {"tone": mode})


def reply(home, name, key):
    with _open(home) as db:
        if key is not None and db.execute("SELECT 1 FROM events WHERE id=?", (key,)).fetchone():
            return "So‘rov avval qabul qilingan."
        if name in ("playful", "grumpy", "normal"):
            _reset(db, home, "friendly" if name == "normal" else name)
        mood, phrase = personality.line(name, home)
        item = event(mood, phrase, key=key)
        try:
            _insert(db, home, item, name == "voice", item["created_at"])
        except OSError:
            if name != "normal":
                raise
            # A full history must never prevent the safety reset itself.
            return "Oddiy rejimga qaytdim. Pet navbati to‘la."
        return phrase


def event(mood, phrase, *, now=None, key=None):
    return dict(version=1, created_at=time.time() if now is None else now,
                id=str(uuid.uuid4()) if key is None else key, mood=mood, text=phrase)


def _event(row):
    return event(row["mood"], row["phrase"], now=row["created"], key=row["id"])


def _insert(db, home, item, explicit, now):
    if not personality.valid(item, home, now) or str(uuid.UUID(item["id"])) != item["id"]:
        raise ValueError("Expected a recent fixed pet reply")
    if explicit and (item["mood"] != "friendly" or item["text"] != personality.LINES["voice"][0]):
        raise ValueError("Expected an explicit local voice test")
    if db.execute("SELECT 1 FROM events WHERE id=?", (item["id"],)).fetchone():
        return False
    _expire(db, now)
    if db.execute("SELECT count(*) FROM events WHERE state IN ('queued','claimed')").fetchone()[0] >= LIMIT:
        raise OSError("Pet queue full")
    # Keep every still-replayable ID. Refuse overload instead of silently
    # dropping an active event or allowing an old ID to be reused within TTL.
    if db.execute("SELECT count(*) FROM events").fetchone()[0] >= HISTORY:
        found = db.execute("DELETE FROM events WHERE rowid=(SELECT min(rowid) FROM events WHERE created<?)",
                           (now-TTL,))
        if not found.rowcount:
            raise OSError("Pet receipt limit reached")
    db.execute("INSERT INTO events VALUES(?,?,?,?,'queued',?)",
               (item["id"], item["created_at"], item["mood"], item["text"],
                "pending" if explicit is True else "off"))
    return True


def put(home, item, *, explicit=False, now=None):
    with _open(home) as db:
        return _insert(db, home, item, explicit, time.time() if now is None else now)


def claim(home, *, now=None):
    now = time.time() if now is None else now
    home = Path(home)
    with _open(home) as db:
        _expire(db, now)
        # Support old fixed-message writers. Their file is data only, can
        # never request audio, and is subject to the same persistent ID check.
        path = prefs.bridge(home) / "event.json"
        old = personality.read_event(path, now=now)
        if old:
            try:
                changed = path.with_name("tone.json").lstat().st_mtime
            except FileNotFoundError:
                changed = 0
            if old["created_at"] >= changed:
                try:
                    _insert(db, home, old, False, now)
                except (ValueError, OSError):
                    pass
        for row in db.execute("SELECT * FROM events WHERE state='queued' ORDER BY rowid LIMIT ?", (LIMIT,)):
            item = _event(row)
            if not personality.valid(item, home, now):
                db.execute("UPDATE events SET state='rejected',voice='off' WHERE id=?", (row["id"],))
                continue
            db.execute("UPDATE events SET state='claimed' WHERE id=?", (row["id"],))
            return item
    return None


def receipts(home, *, now=None):
    """Return only operational metadata, never the text or private vocabulary."""
    with _open(home) as db:
        _expire(db, time.time() if now is None else now)
        return [dict(row) for row in db.execute(
            "SELECT id,state,voice FROM events ORDER BY rowid LIMIT ?", (HISTORY,))]


def displayed(home, item):
    """Called after a successful paint, not from say() or queue_draw()."""
    with _open(home) as db:
        now = time.time()
        _expire(db, now)
        row = db.execute("SELECT * FROM events WHERE id=? AND state='claimed'", (item["id"],)).fetchone()
        if not row or _event(row) != item or not personality.valid(item, home, now):
            return False
        db.execute("UPDATE events SET state='displayed' WHERE id=?", (item["id"],))
        return row["voice"] == "pending" and item["text"] == personality.LINES["voice"][0]


def audio(home, key, before, after):
    """Compare and set so a reset always wins over a late player result."""
    if (before, after) not in {("pending", "playing"), ("pending", "failed"),
                               ("playing", "played"), ("playing", "failed"), ("playing", "playing")}:
        raise ValueError("Unexpected playback transition")
    with _open(home) as db:
        _expire(db, time.time())
        return bool(db.execute("""UPDATE events SET voice=? WHERE id=? AND state='displayed'
                         AND mood='friendly' AND phrase=? AND voice=?""",
                         (after, key, personality.LINES["voice"][0], before)).rowcount)


if __name__ == "__main__":
    import json
    print(json.dumps(receipts(Path.home()), indent=2))
