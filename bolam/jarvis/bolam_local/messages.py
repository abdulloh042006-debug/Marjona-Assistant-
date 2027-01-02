"""A narrow request contract for an explicitly provided account transport.

Only the desktop controller constructs requests. No live client, chat scraping,
clipboard, desktop clicks, bot fallback or contact discovery is registered.
"""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from dataclasses import dataclass, field
from typing import Protocol

from . import prefs

# Never include untrusted names, text, account identifiers or exceptions in UI logs.
DRAFT = "Qoralama. Xabar yuborilmadi."
CLARIFY = "Qaysi bitta kontaktga, qaysi hisobdan va aynan qanday matnni yuboray?"
RISK = "Bu xabar qo‘shimcha aniqlik talab qiladi. Uni ilovada ko‘rib chiqing."
DISABLED = "Bevosita yuborish o‘chiq. Xabar yuborilmadi."
UNAVAILABLE = "Tasdiqlangan xabar xizmati ulanmagan. Xabar yuborilmadi."
UNKNOWN = "Natija noaniq. Yuborish tarixini tekshiring. Qayta yubormadim."
REPLAY = "Bu so‘rov avval qabul qilingan. Takror yubormadim."
SENT = "Bitta xabar yuborildi. Kvitansiya tekshirildi."

_QUOTES = r'(?:"([^"«»“”]+)"|«([^"«»“”]+)»|“([^"«»“”]+)”)'
_SEND = re.compile(
    r'(?:(?:jarvis|marjona|bolam)[, ]+)?(?:iltimos[, ]+)?'
    r'(?:telegram(?:da|dan|dagi)?|tg)\s+'
    r'(?:"([^"«»“”]+)"|«([^"«»“”]+)»|“([^"«»“”]+)”|([\w .\x27‘’ʻʼ-]{1,64}?))\s*ga\s+'
    + _QUOTES + r'\s+(?:(?:deb|degan xabarni|xabarini)\s+)?(?:yubor|jonat|jo[‘’ʻʼ\x27]nat)(?:ing)?[.!]?',
    re.IGNORECASE,
)
_SENSITIVE = re.compile(
    r"(?<!\w)(?:parol|sir|maxfiy|password|otp|pin|token|kalit|karta|pul|qarz|tolov|"
    r"imzola|shartnoma|roziman|tasdiqlayman|otkazma|sotib|to[‘’'ʻʼ]lov|send money|"
    r"transfer|wire|pay|secret|account|bank|verification|passcode|cvv|approve)\w*"
    r"|(?:\d[\s-]*){4,}|://|www\.|[@/\\$€£]", re.IGNORECASE,
)


@dataclass(frozen=True)
class Message:
    name: str = field(repr=False)
    text: str = field(repr=False)


@dataclass(frozen=True)
class Address:
    account: str = field(repr=False)
    peer: str = field(repr=False)
    name: str = field(repr=False)


@dataclass(frozen=True)
class Receipt:
    request_id: str
    address: Address
    text: str = field(repr=False)
    message_id: str = field(repr=False)


class Transport(Protocol):
    """A reviewed integration must enforce its own account and chat permissions.

    A result is positive only for a correlated outgoing message. No approximate
    history match. Implementations must bound I/O and must not retry a send.
    """
    def resolve(self, name: str) -> tuple[Address, ...]: ...
    def allowed(self, address: Address) -> bool: ...
    def send_once(self, request_id: str, address: Address, text: str) -> Receipt | None: ...
    def receipt(self, request_id: str, address: Address) -> Receipt | None: ...


def parse(text):
    """Return a command, fixed status or None. Preserve the quoted body byte-for-byte."""
    if not re.search(r"\b(?:telegram\w*|tg)\b", text, re.IGNORECASE):
        return None
    match = _SEND.fullmatch(text)
    if not match:
        if re.search(r"\b(?:draft|qoralama\w*|yuborma\w*|jo[‘’'ʻʼ]?natma\w*)\b", text, re.I):
            return DRAFT
        if re.search(r"\b(?:yoz\w*|yubor\w*|jo[‘’'ʻʼ]?nat\w*|send)\b", text, re.I):
            return CLARIFY
        return None
    name = next(field for field in match.groups()[:4] if field is not None)
    body = next(field for field in match.groups()[4:] if field is not None)
    if (not text.isprintable() or len(name) > 64 or name != name.strip() or not name
            or not body.strip() or re.search(r"\b(?:va|hamma\w*|guruh\w*|kanal\w*|barcha\w*)\b", name, re.I)
            or not re.fullmatch(r"[\w .\x27‘’ʻʼ-]+", name)):
        return CLARIFY
    if len(body) > 280 or _SENSITIVE.search(body):
        return RISK
    return Message(name, body)


def _claim(home, request_id):
    """Persist only a one-way ID marker before I/O. A crash also consumes it."""
    if type(request_id) is not str or str(uuid.UUID(request_id)) != request_id:
        raise ValueError("Invalid event ID")
    key = hashlib.sha256(request_id.encode("ascii")).hexdigest()
    folder = prefs.bridge(home, create=True)
    directory = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        try:
            fd = os.open("send-" + key, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY,
                         0o600, dir_fd=directory)
        except FileExistsError:
            return False
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(directory)
    finally:
        os.close(directory)
    return True


def _matches(receipt, request_id, address, text):
    return (type(receipt) is Receipt and receipt.request_id == request_id and receipt.address == address
            and receipt.text == text and type(receipt.message_id) is str
            and bool(re.fullmatch(r"[\w-]{1,120}", receipt.message_id)))


def deliver(action, home, request_id, transport, permitted):
    if not prefs.direct(home):
        return DISABLED
    if transport is None:
        return UNAVAILABLE
    try:
        if not _claim(home, request_id):
            return REPLAY
        peers = transport.resolve(action.name)
        if type(peers) is not tuple or len(peers) != 1:
            return CLARIFY
        address, = peers
        if (type(address) is not Address or address.name != action.name
                or any(not isinstance(v, str) or not re.fullmatch(r"[\w.-]{1,100}", v)
                       for v in (address.account, address.peer))
                or transport.allowed(address) is not True):
            return CLARIFY
        if not prefs.direct(home) or permitted() is not True:
            return DISABLED
    except Exception:
        return UNAVAILABLE
    try:
        receipt = transport.send_once(request_id, address, action.text)
        if _matches(receipt, request_id, address, action.text):
            return SENT
    except Exception:
        pass
    try:
        if prefs.direct(home) and permitted() is True and transport.allowed(address) is True:
            receipt = transport.receipt(request_id, address)
            if _matches(receipt, request_id, address, action.text):
                return SENT
    except Exception:
        pass
    return UNKNOWN
